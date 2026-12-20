"""Install a dedicated demo with the service's publication and access rules."""

import argparse
import getpass
import sys
import time
from dataclasses import dataclass
from uuid import UUID, uuid4

from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from demo.corpus import BRANCHES, NAME, TEAMS, Source, sources
from service import catalogue, directory, filing, imports, library
from service import schemas as s
from service.db import engine
from service.errors import Problem
from service.visibility import Visibility


@dataclass
class Report:
    removed: int = 0
    created: int = 0
    retried: int = 0
    ready: int = 0


def lock_owner(db: Session, org: UUID, email: str) -> tuple[str, s.Member]:
    name = db.scalar(
        text("SELECT name FROM organizations WHERE id=:org FOR UPDATE"), {"org": org}
    )
    people = directory.members(db, org)
    if (
        not name
        or len(people) != 1
        or not people[0].active
        or people[0].role != "owner"
        or people[0].email.casefold() != email.strip().casefold()
        or db.scalar(
            text("SELECT 1 FROM invitations WHERE org_id=:org AND expires>now()"),
            {"org": org},
        )
    ):
        raise Problem("dedicated_owner_required")
    return name, people[0]


def clear_initial(
    db: Session, rights: Visibility, owner: s.Member, replace: bool
) -> int:
    """Never use replacement on replay or silently cascade private work."""
    org = rights.org
    params = {"org": org}
    if db.scalar(
        text("""
        SELECT EXISTS(SELECT FROM folders WHERE org_id=:org AND NOT root)
        OR EXISTS(SELECT FROM article_drafts WHERE org_id=:org)
        OR EXISTS(SELECT FROM import_batches WHERE org_id=:org AND source<>'direct')
        OR EXISTS(SELECT FROM search_checks WHERE org_id=:org)
        OR EXISTS(SELECT FROM conversation_documents WHERE org_id=:org)
        OR EXISTS(SELECT FROM conversations WHERE org_id=:org AND
          (branch_id IS NOT NULL OR team_id IS NOT NULL OR folder_id IS NOT NULL))
        OR EXISTS(SELECT FROM documents WHERE org_id=:org AND
          (archived OR article OR 'boucle-2026'=ANY(tags)))
        OR EXISTS(SELECT FROM versions WHERE org_id=:org AND state<>'ready')
    """),
        params,
    ):
        raise Problem("protected_content")
    ids = list(db.scalars(text("SELECT id FROM documents WHERE org_id=:org"), params))
    if not replace and (
        ids or directory.nodes(db, org, "teams") or directory.nodes(db, org, "branches")
    ):
        raise Problem("replacement_required")
    for doc in ids:
        library.document(db, rights, doc, edit=True)
    for batch in db.scalars(
        text("SELECT id FROM import_batches WHERE org_id=:org"), params
    ):
        imports.forget(db, rights, batch)
    db.execute(text("DELETE FROM documents WHERE org_id=:org"), params)
    directory.update_member(
        db,
        org,
        owner.id,
        s.MemberState(
            role="owner",
            active=True,
            teams=[],
            grants=s.Grants(common=owner.grants.common),
        ),
        owner.id,
        "owner",
    )
    db.execute(text("DELETE FROM teams WHERE org_id=:org"), params)
    db.execute(text("DELETE FROM branches WHERE org_id=:org"), params)
    db.execute(
        text("UPDATE organizations SET name=:name WHERE id=:org"),
        {**params, "name": NAME},
    )
    return len(ids)


def structure(
    db: Session, org: UUID, owner: s.Member, create: bool
) -> dict[str, s.Scope]:
    scopes = {"BLO": s.Scope()}
    for kind in ("branches", "teams"):
        existing = directory.nodes(db, org, kind)
        for code in BRANCHES if kind == "branches" else TEAMS:
            if kind == "branches":
                node = s.Node(name=BRANCHES[code], parent_id=None)
            else:
                branch, name = TEAMS[code]
                node = s.Node(name=name, parent_id=scopes[branch].branch_id)
            if create:
                item = directory.create_node(db, org, kind, node)
            else:
                matches = [
                    n
                    for n in existing
                    if n.name == node.name and n.parent_id == node.parent_id
                ]
                if len(matches) != 1:
                    raise Problem("structure_changed")
                item = matches[0]
            scopes[code] = (
                s.Scope(branch_id=item.id)
                if kind == "branches"
                else s.Scope(team_id=item.id)
            )
    if create:
        teams = [a.team_id for a in scopes.values() if a.team_id]
        branches = [a.branch_id for a in scopes.values() if a.branch_id]
        directory.update_member(
            db,
            org,
            owner.id,
            s.MemberState(
                role="owner",
                active=True,
                teams=teams,
                grants=s.Grants(
                    common=owner.grants.common, branches=branches, teams=teams
                ),
            ),
            owner.id,
            "owner",
        )
    return scopes


def publish(
    db: Session, rights: Visibility, source: Source, scope: s.Scope, report: Report
) -> None:
    if not rights.can_edit(scope):
        raise Problem("grant_missing")
    rows = db.execute(
        text("""
        SELECT d.id, encode(v.sha256,'hex') AS digest FROM documents d
        JOIN versions v ON (v.org_id,v.document_id,v.number)=(d.org_id,d.id,d.latest)
        WHERE d.org_id=:org AND (d.title LIKE :prefix OR encode(v.sha256,'hex')=:digest)
    """),
        {
            "org": rights.org,
            "digest": source.digest,
            "prefix": source.title.split()[0] + " · %",
        },
    ).all()
    if not rows:
        doc = imports.direct(db, rights, source.publication(scope))
        catalogue.declare(
            db, rights, doc.id, catalogue.DocumentLanguage(language="fr", revision=1)
        )
        filing.edit_tags(db, rights, s.TagEdit(document_ids=[doc.id], add=source.tags))
        report.created += 1
        return
    if len(rows) != 1 or rows[0].digest != source.digest:
        raise Problem("edition_conflict")
    doc = library.document(db, rights, rows[0].id, edit=True)
    if (
        doc.title != source.title
        or doc.team_id != scope.team_id
        or doc.branch_id != scope.branch_id
        or doc.latest.format != "md"
        or "boucle-2026" not in doc.tags
    ):
        raise Problem("edition_conflict")
    if doc.latest.state == "failed":
        library.retry(db, rights, doc.id, expected_latest=doc.latest.number)
        report.retried += 1
    elif doc.latest.state == "ready" and doc.published == doc.latest.number:
        report.ready += 1
    elif doc.latest.state not in ("pending", "indexing"):
        raise Problem("check_version")


def install(
    db: Session, org: UUID, email: str, corpus: list[Source], *, replace: bool = False
) -> Report:
    name, owner = lock_owner(db, org, email)
    report = Report()
    create = name != NAME or not (
        directory.nodes(db, org, "branches")
        or db.scalar(text("SELECT 1 FROM documents WHERE org_id=:org"), {"org": org})
    )
    library.check_index(db, org)
    if create:
        previous = Visibility(org, owner.id, directory.access(db, org, owner.id))
        report.removed = clear_initial(db, previous, owner, replace)
    scopes = structure(db, org, owner, create)
    rights = Visibility(org, owner.id, directory.access(db, org, owner.id))
    for source in corpus:
        publish(db, rights, source, scopes[source.code], report)
    return report


def wait_for_publication(
    org: UUID, email: str, corpus: list[Source], run: UUID, ready: int
) -> None:
    deadline = time.monotonic() + 1200
    while ready < len(corpus):
        if time.monotonic() >= deadline:
            raise Problem("index_timeout")
        time.sleep(5)
        with Session(engine) as db:
            lock_owner(db, org, email)
            count, published, issues = db.execute(
                text("""
                SELECT count(DISTINCT d.title),
                   count(*) FILTER(WHERE v.state='ready' AND d.published=d.latest),
                   count(*) FILTER(WHERE v.state IN ('failed','review'))
                FROM documents d JOIN versions v
                ON (v.org_id,v.document_id,v.number)=(d.org_id,d.id,d.latest)
                WHERE d.org_id=:org AND d.title=ANY(:titles) AND 'boucle-2026'=ANY(d.tags)
            """),
                {"org": org, "titles": [source.title for source in corpus]},
            ).one()
            if issues or count != len(corpus):
                raise Problem("check_version")
            if published != ready:
                print(f"request={run} ready={published}/{len(corpus)}", flush=True)
            ready = published


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--org", type=UUID, required=True)
    parser.add_argument(
        "--original",
        action="store_true",
        help="Replay the original editions for version-bound evaluations",
    )
    parser.add_argument(
        "--replace-initial",
        action="store_true",
        help="Replace the initial documents and tree of a dedicated organization",
    )
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Commit the transaction (otherwise roll back)",
    )
    args = parser.parse_args()
    email = (
        getpass.getpass("Owner email: ") if sys.stdin.isatty() else sys.stdin.readline()
    )
    run = uuid4()
    print(
        f"request={run} org={args.org} apply={args.apply} replace={args.replace_initial}",
        flush=True,
    )
    try:
        corpus = sources(original=args.original)
        with Session(engine) as db, db.begin():
            report = install(db, args.org, email, corpus, replace=args.replace_initial)
            if not args.apply:
                db.rollback()
        print(f"request={run} {report} total={len(corpus)}")
        if not args.apply:
            print("Preview rolled back")
            return
        wait_for_publication(args.org, email, corpus, run, report.ready)
    except (Problem, SQLAlchemyError, OSError, ValueError) as exc:
        reason = exc.code if isinstance(exc, Problem) else type(exc).__name__
        raise SystemExit(f"request={run} stopped={reason}") from None


if __name__ == "__main__":
    main()
