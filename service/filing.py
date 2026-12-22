"""Transactional moves, bulk tags and archive state changes."""

from dataclasses import dataclass
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.orm import Session

from service import (
    article_assets,
    directory,
    embeddings,
    folders,
    library,
    move_receipts,
    quotas,
)
from service import schemas as s
from service.errors import Problem
from service.visibility import AUDIENCE, CURRENT, Visibility


@dataclass
class Batch:
    nodes: list[s.Folder]
    files: list[s.Document]
    depth: int

    def params(self, rights: Visibility) -> dict[str, object]:
        return {
            "org": rights.org,
            "folders": [n.id for n in self.nodes],
            "docs": [d.id for d in self.files],
        }


def collect(
    db: Session, rights: Visibility, source: s.ResourceBatch, *, archived: bool = False
) -> Batch:
    params = {
        **rights.filter(db, s.Scope()),
        "root": source.folder_id,
        "docs": source.document_ids,
        "archived": archived,
    }
    nodes = []
    depth = 0
    if source.folder_id:
        folders.folder(db, rights, source.folder_id, archived=archived)
        rows = db.execute(
            text(
                """WITH RECURSIVE tree(id,depth) AS (
           SELECT id,1 FROM folders WHERE org_id=:org AND id=:root
           UNION ALL SELECT f.id,t.depth+1 FROM folders f JOIN tree t ON t.id=f.parent_id
           WHERE f.org_id=:org AND t.depth<=12)
           SELECT """
                + folders.FIELDS
                + """,t.depth,d.archive_root FROM folders d JOIN tree t ON t.id=d.id
           WHERE """
                + AUDIENCE
                + " ORDER BY d.id LIMIT 1001"
            ),
            params,
        ).mappings()
        for row in rows:
            if row["archive_root"] != (source.folder_id if archived else None):
                raise Problem("nested_archive", 409)
            depth = max(depth, row["depth"])
            nodes.append(
                s.Folder.model_validate({k: row[k] for k in s.Folder.model_fields})
            )
        if len(nodes) > 1000 or depth > folders.MAX_DEPTH:
            raise Problem("batch_limit", 409)
        condition = "d.folder_id=ANY(CAST(:folders AS uuid[]))"
        params["folders"] = [n.id for n in nodes]
    else:
        condition = "d.id=ANY(CAST(:docs AS uuid[])) AND d.archive_root IS NULL AND d.archived=:archived"
    rows_files = (
        db.execute(
            text(
                "SELECT "
                + library.FIELDS
                + """,d.archive_root, """
                + CURRENT
                + """ AS live FROM documents d JOIN versions v ON
            (v.org_id,v.document_id,v.number)=(d.org_id,d.id,d.latest)
            WHERE """
                + AUDIENCE
                + " AND "
                + condition
                + " ORDER BY d.id LIMIT 1001"
            ),
            params,
        )
        .mappings()
        .all()
    )
    if not source.folder_id and len(rows_files) != len(source.document_ids):
        raise Problem()
    if len(rows_files) > 1000:
        raise Problem("batch_limit", 409)
    files = []
    for row in rows_files:
        if not row["live"] or row["servicenow"]:
            # Never transfer a subset of a folder, or disclose expired titles.
            raise Problem()
        item = library.as_document(
            {k: row[k] for k in s.Document.model_fields if k != "editable"}, rights
        )
        if not item.editable:
            raise Problem() if archived else Problem("forbidden", 403)
        if item.archived != archived or row["archive_root"] != (
            source.folder_id if archived else None
        ):
            raise Problem("nested_archive", 409)
        files.append(item)
    return Batch(nodes, files, depth)


def edit_tags(db: Session, rights: Visibility, data: s.TagEdit) -> None:
    batch = collect(db, rights, s.ResourceBatch(document_ids=data.document_ids))
    for doc in batch.files:
        tags = sorted((set(doc.tags) - set(data.remove)) | set(data.add))
        if len(tags) > 20:
            raise Problem("tag_limit", 422)
        db.execute(
            text(
                "UPDATE documents SET tags=:tags, updated=now() WHERE org_id=:org AND id=:id"
            ),
            {"org": rights.org, "id": doc.id, "tags": tags},
        )


def ensure_idle(db: Session, rights: Visibility, batch: Batch) -> None:
    if any(
        d.latest.state in ("pending", "indexing", "review") for d in batch.files
    ) or db.scalar(
        text("SELECT 1 FROM embedding_jobs WHERE org_id=:org AND state<>'failed'"),
        {"org": rights.org},
    ):
        raise Problem("index_busy", 409)


def transfer(
    db: Session, rights: Visibility, move: s.Move, key: UUID | None = None
) -> s.MoveImpact:
    target = move.destination
    batch = collect(db, rights, move.source)
    path = folders.destination(db, rights, target, target.folder_id)
    selection = move_receipts.digest(
        repr(([n.id for n in batch.nodes], [(d.id, d.published) for d in batch.files]))
    )
    if isinstance(move, s.ConfirmMove) and key:
        prior = move_receipts.remembered(db, rights, move, key, selection)
        if prior:
            if any(
                (x.branch_id, x.team_id) != (target.branch_id, target.team_id)
                for x in [*batch.nodes, *batch.files]
            ):
                raise Problem()
            return prior
    if any(n.id == move.source.folder_id for n in path):
        raise Problem("cycle", 409)
    if batch.depth + len(path) > folders.MAX_DEPTH:
        raise Problem("folder_depth", 409)
    ensure_idle(db, rights, batch)
    tree = directory.scopes(
        directory.nodes(db, rights.org, "branches"),
        directory.nodes(db, rights.org, "teams"),
    )
    active = [m for m in directory.members(db, rights.org) if m.active]
    access = {m.id: directory.readable(m, tree) | set(m.teams) for m in active}

    def readers(audience: s.Scope) -> set[UUID]:
        key = audience.branch_id or audience.team_id
        return {
            member for member, allowed in access.items() if not key or key in allowed
        }

    new = readers(target)
    gained: set[UUID] = set()
    lost: set[UUID] = set()
    source_audiences = {(n.branch_id, n.team_id) for n in [*batch.nodes, *batch.files]}
    changes = False
    changes_by_scope = []
    for branch, team in sorted(source_audiences, key=str):
        before = readers(s.Scope(branch_id=branch, team_id=team))
        gained.update(new - before)
        lost.update(before - new)
        changes_by_scope.append((branch, team, sorted(before)))
        changes |= (branch, team) != (target.branch_id, target.team_id)
    if move.intent is not None and (move.intent == "transfer") != changes:
        raise Problem("preview_required", 409)
    # A failed replacement could accidentally reveal a previous upload on retry.
    if changes and any(d.published != d.latest.number for d in batch.files):
        raise Problem("unpublished_move", 409)
    assets = db.execute(
        text("""SELECT d.id,v.attachment_hash,count(a.id),count(a.id) FILTER(WHERE a.downloadable)
        FROM documents d JOIN versions v ON (d.org_id,d.id,d.published)=(v.org_id,v.document_id,v.number)
        LEFT JOIN article_attachments a ON (a.org_id,a.document_id,a.version)=(v.org_id,v.document_id,v.number)
        WHERE d.article AND d.org_id=:org AND d.id=ANY(CAST(:docs AS uuid[]))
        GROUP BY d.id,v.attachment_hash ORDER BY d.id"""),
        batch.params(rights),
    ).all()
    for doc in batch.files:
        if doc.article and doc.published:
            article_assets.verify(db, rights.org, doc.id, doc.published)
    affected = [
        d.id
        for d in batch.files
        if (d.branch_id, d.team_id) != (target.branch_id, target.team_id)
    ]
    notes = (
        db.execute(
            text("""SELECT document_id,number,note_revision FROM versions
          WHERE org_id=:org AND document_id=ANY(CAST(:affected AS uuid[])) AND change_note IS NOT NULL
          ORDER BY document_id,number"""),
            {"org": rights.org, "affected": affected},
        )
        .tuples()
        .all()
    )
    # Content may appear identical after a policy edit, a round trip or
    # a rename. Bind the actual revisions as well as the visible impact.
    revisions = (
        db.execute(
            text("""SELECT d.id,d.policy_revision,d.updated,coalesce(v.outgoing_links,0) AS outgoing_links
        FROM documents d LEFT JOIN versions v ON (v.org_id,v.document_id,v.number)=(d.org_id,d.id,d.published)
        WHERE d.org_id=:org AND d.id=ANY(CAST(:docs AS uuid[])) ORDER BY d.id FOR SHARE OF d"""),
            batch.params(rights),
        )
        .tuples()
        .all()
    )
    folder_versions = (
        db.execute(
            text("""SELECT id,move_revision FROM folders WHERE org_id=:org
      AND id=ANY(CAST(:ids AS uuid[])) ORDER BY id FOR SHARE"""),
            {"org": rights.org, "ids": [n.id for n in [*batch.nodes, *path]]},
        )
        .tuples()
        .all()
    )
    signature = move_receipts.digest(
        repr(
            (
                rights.org,
                rights.user,
                move.source,
                move.intent,
                target,
                [tuple(r) for r in revisions],
                [tuple(f) for f in folder_versions],
                batch,
                path,
                changes_by_scope,
                [tuple(a) for a in assets],
                [tuple(n) for n in notes],
                sorted(new),
            )
        )
    )
    proof, expires = move_receipts.authorize(
        db,
        rights,
        signature,
        move.confirmation if isinstance(move, s.ConfirmMove) else None,
    )
    result = s.MoveImpact(
        expires=expires,
        outgoing_links=sum(r[3] for r in revisions),
        removed_notes=len(notes),
        documents=len(batch.files),
        attachments=sum(a[2] for a in assets),
        originals=sum(a[3] for a in assets),
        folders=len(batch.nodes),
        gained=len(gained),
        lost=len(lost),
        changes_audience=changes,
        confirmation=proof,
    )
    if isinstance(move, s.ConfirmMove):
        params = {
            **batch.params(rights),
            "root": move.source.folder_id,
            "target": target.folder_id,
            "team": target.team_id,
            "branch": target.branch_id,
        }
        if batch.nodes:
            db.execute(
                text("""UPDATE folders SET team_id=:team,branch_id=:branch,
               parent_id=CASE WHEN id=:root THEN :target ELSE parent_id END
               WHERE org_id=:org AND id=ANY(CAST(:folders AS uuid[]))"""),
                params,
            )
        moved = db.scalars(
            text(
                """UPDATE documents d SET team_id=:team,branch_id=:branch,
            first_visible=CASE WHEN (team_id,branch_id) IS DISTINCT FROM (:team,:branch)
                               THEN published ELSE first_visible END,
            folder_id=CASE WHEN CAST(:root AS uuid) IS NULL THEN :target ELSE folder_id END,
            updated=now() WHERE org_id=:org AND id=ANY(CAST(:docs AS uuid[])) AND """
                + CURRENT
                + " RETURNING id"
            ),
            params,
        ).all()
        if len(moved) != len(batch.files):
            raise Problem()
        if key:
            move_receipts.remember(
                db, rights, move, key, selection, source_audiences, result
            )
    return result


def archive(db: Session, rights: Visibility, change: s.ArchiveChange) -> Batch:
    batch = collect(db, rights, change, archived=not change.archived)
    ensure_idle(db, rights, batch)
    params = {
        **batch.params(rights),
        "root": change.folder_id if change.archived else None,
    }
    if batch.nodes:
        db.execute(
            text("""UPDATE folders SET archive_root=:root
              WHERE org_id=:org AND id=ANY(CAST(:folders AS uuid[]))"""),
            params,
        )
    if change.archived:
        db.execute(
            text("""UPDATE documents SET archived=true,archive_root=:root,
           archived_version=published,published=NULL,updated=now()
           WHERE org_id=:org AND id=ANY(CAST(:docs AS uuid[]))"""),
            params,
        )
        return batch
    versions = db.execute(
        text("""SELECT d.id,d.article,d.latest,v.number,v.profile,v.format,v.size,v.storage,v.sha256
        FROM documents d JOIN versions v ON (d.org_id,d.id,d.archived_version)=(v.org_id,v.document_id,v.number)
        WHERE d.org_id=:org AND d.id=ANY(CAST(:docs AS uuid[]))"""),
        params,
    ).all()
    for v in versions:
        if v.article:
            article_assets.verify(db, rights.org, v.id, v.number)
    profile = embeddings.configured(db, rights.org).fingerprint() if versions else None
    stale = [v for v in versions if v.profile != profile]
    if stale and not change.reindex:
        raise Problem("archive_reindex", 409)
    db.execute(
        text("""UPDATE documents SET archived=false,archive_root=NULL,
        published=CASE WHEN id=ANY(CAST(:stale AS uuid[])) THEN NULL ELSE archived_version END,
        archived_version=NULL,updated=now()
        WHERE org_id=:org AND id=ANY(CAST(:docs AS uuid[]))"""),
        {**params, "stale": [v.id for v in stale]},
    )
    if stale:
        quotas.reserve(db, rights.org, [v.size for v in stale])
        # Keep large folder restores bounded. The worker verifies and copies
        # one source at a time into its normal ingestion lease.
        db.execute(
            text("""INSERT INTO versions(org_id,document_id,number,author,format,size,sha256,restored_from,article_layout,preview_only)
            SELECT d.org_id,d.id,d.latest+1,:user,v.format,v.size,v.sha256,v.number,v.article_layout,v.preview_only
            FROM documents d JOIN versions v ON (d.org_id,d.id)=(v.org_id,v.document_id)
            WHERE d.org_id=:org AND d.id=:doc AND v.number=:version AND v.state='ready'"""),
            [
                {
                    "org": rights.org,
                    "user": rights.user,
                    "doc": v.id,
                    "version": v.number,
                }
                for v in stale
            ],
        )
        for v in stale:
            if v.article:
                article_assets.duplicate(
                    db, rights.org, doc=v.id, version=v.number, to_version=v.latest + 1
                )
        db.execute(
            text("""UPDATE documents SET latest=latest+1
             WHERE org_id=:org AND id=ANY(CAST(:stale AS uuid[]))"""),
            {"org": rights.org, "stale": [v.id for v in stale]},
        )
    return batch
