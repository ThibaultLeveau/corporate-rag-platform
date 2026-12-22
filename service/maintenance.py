"""Contributor-only maintenance metadata. Stewardship never grants access."""

from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import AwareDatetime, BeforeValidator, Field, StrictBool
from sqlalchemy import text
from sqlalchemy.orm import Session

from service import directory, embeddings, library, versioning
from service import schemas as s
from service.errors import Problem
from service.visibility import AUDIENCE, CURRENT, EDITABLE, Visibility

type View = Literal["all", "mine", "due", "expired", "unassigned"]
type Revision = Annotated[int, Field(ge=1, le=2147483647, strict=True)]


class Contributor(s.Payload):
    id: UUID
    name: str


class Candidates(s.Payload):
    items: list[Contributor]
    total: int


class PolicyRevision(s.Payload):
    revision: Revision


def timestamp(value: object) -> object:
    if value is not None and (not isinstance(value, str) or "T" not in value):
        raise ValueError("An ISO 8601 timestamp with timezone is required")
    return value


type Deadline = Annotated[AwareDatetime | None, BeforeValidator(timestamp)]


class Schedule(PolicyRevision):
    steward_id: UUID | None
    review_at: Deadline
    expires_at: Deadline
    renew: StrictBool = False


class ConfirmReview(PolicyRevision):
    expected_version: Revision
    review_at: Deadline


class Policy(s.Destination, s.Title, PolicyRevision):
    published_preview_only: bool = Field(
        default_factory=bool, exclude_if=lambda value: not value
    )
    id: UUID
    article: bool
    archived: bool
    latest: int
    published: int | None
    steward: Contributor | None
    reassignment_needed: bool
    can_confirm: bool
    review_at: datetime | None
    expires_at: datetime | None
    reviewed_by: Contributor | None
    reviewed_at: datetime | None
    reviewed_version: int | None
    expired: bool
    due: bool


class PolicyPage(s.Payload):
    items: list[Policy]
    total: int


# Use the exact same branch ancestry, membership and publication rules as
# document uploads. A withdrawn assignment must not reveal a former name.
type People = dict[UUID, Contributor]
type Roster = dict[tuple[UUID | None, UUID | None], People]


def contributors(db: Session, org: UUID) -> Roster:
    tree = directory.scopes(
        directory.nodes(db, org, "branches"), directory.nodes(db, org, "teams")
    )
    result: Roster = {}
    for member in directory.members(db, org):
        grants = directory.publication_grants(member, directory.readable(member, tree))
        person = Contributor(id=member.id, name=member.name)
        if grants.common:
            result.setdefault((None, None), {})[person.id] = person
        for team in grants.teams:
            result.setdefault((None, team), {})[person.id] = person
        for branch in grants.branches:
            result.setdefault((branch, None), {})[person.id] = person
    return result


MANAGEABLE = (
    " FROM documents d WHERE "
    + AUDIENCE
    + " AND "
    + EDITABLE
    + " AND d.sn_connection IS NULL"
)
SOURCE = MANAGEABLE + " AND (NOT d.archived OR NOT " + CURRENT + ")"


def latest(db: Session, rights: Visibility, doc: UUID) -> int:
    # Renewing an archived item removes it from the maintenance queue. A
    # retry can acknowledge the write without returning hidden policy data.
    number = db.scalar(
        text("SELECT d.latest" + MANAGEABLE + " AND d.id=:doc"),
        {**rights.filter(db, s.Scope()), "doc": doc},
    )
    if not isinstance(number, int):
        raise Problem()
    return number


FIELDS = (
    """d.id,d.title,d.branch_id,d.team_id,d.folder_id,d.article,d.archived,d.latest,d.published,
 coalesce((SELECT pub.preview_only FROM versions pub
       WHERE (pub.org_id,pub.document_id,pub.number)=(d.org_id,d.id,d.published)),false) AS published_preview_only,
 d.policy_revision AS revision,d.steward,d.review_at,d.expires_at,d.reviewed_by,d.reviewed_version,d.reviewed_at,
 coalesce(NOT d.archived AND d.review_at<=clock_timestamp(),false) AS due, NOT """
    + CURRENT
    + " AS expired"
)


def describe(row: dict[str, object], roster: Roster, user: UUID) -> Policy:
    scope = s.Scope.model_validate({key: row[key] for key in ("team_id", "branch_id")})
    people = roster.get((scope.branch_id, scope.team_id), {})
    steward, reviewer = row["steward"], row["reviewed_by"]
    row["steward"] = people.get(steward) if isinstance(steward, UUID) else None
    row["reviewed_by"] = people.get(reviewer) if isinstance(reviewer, UUID) else None
    row["reassignment_needed"] = steward is not None and row["steward"] is None
    row["due"] = row["due"] and not row["expired"]
    row["can_confirm"] = bool(
        row["published"]
        and not row["expired"]
        and not row["reassignment_needed"]
        and (steward is None or steward == user)
    )
    return Policy.model_validate(row)


def listing(
    db: Session, rights: Visibility, view: View, title: str, offset: int, limit: int
) -> PolicyPage:
    clause = {
        "all": "true",
        "mine": "d.steward=:user",
        "due": "NOT d.archived AND d.review_at<=clock_timestamp() AND " + CURRENT,
        "expired": "NOT " + CURRENT,
        "unassigned": "d.steward IS NULL",
    }[view]
    params = {
        **rights.filter(db, s.Scope()),
        "title": title,
        "offset": offset,
        "limit": limit,
    }
    source = SOURCE + " AND strpos(lower(d.title),lower(:title))>0 AND " + clause
    order = " ORDER BY expired DESC,due DESC,least(d.review_at,d.expires_at) NULLS LAST,d.title,d.id"
    total = db.scalar(text("SELECT count(*)" + source), params)
    rows = (
        db.execute(
            text("SELECT " + FIELDS + source + order + " LIMIT :limit OFFSET :offset"),
            params,
        )
        .mappings()
        .all()
    )
    roster = contributors(db, rights.org) if rows else {}
    return PolicyPage(
        total=total, items=[describe(dict(r), roster, rights.user) for r in rows]
    )


def details(
    db: Session, rights: Visibility, doc: UUID, revision: int | None = None
) -> tuple[Policy, People]:
    row = (
        db.execute(
            text("SELECT " + FIELDS + SOURCE + " AND d.id=:doc"),
            {**rights.filter(db, s.Scope()), "doc": doc},
        )
        .mappings()
        .one_or_none()
    )
    if not row:
        raise Problem()
    if revision is not None and row["revision"] != revision:
        raise Problem("policy_conflict", 409)
    roster = contributors(db, rights.org)
    policy = describe(dict(row), roster, rights.user)
    return policy, roster.get((policy.branch_id, policy.team_id), {})


def candidates(
    db: Session, rights: Visibility, doc: UUID, name: str, offset: int, limit: int
) -> Candidates:
    _, people = details(db, rights, doc)
    matching = sorted(
        (p for p in people.values() if name.casefold() in p.name.casefold()),
        key=lambda p: (p.name.casefold(), p.id),
    )
    return Candidates(items=matching[offset : offset + limit], total=len(matching))


def schedule(db: Session, rights: Visibility, doc: UUID, data: Schedule) -> s.Done:
    before, people = details(db, rights, doc, data.revision)
    if before.expired != data.renew:
        raise Problem("policy_conflict", 409)
    if data.steward_id and data.steward_id not in people:
        raise Problem()
    if data.expires_at and data.review_at and data.review_at >= data.expires_at:
        raise Problem("invalid_deadline", 422)
    params = {"org": rights.org, "doc": doc, **data.model_dump()}
    if data.expires_at and db.scalar(
        text("SELECT :expires_at<=clock_timestamp()"), params
    ):
        raise Problem("invalid_deadline", 422)
    stale = False
    if data.renew and before.published is not None:
        library.check_index(db, rights.org)
        profile = embeddings.configured(db, rights.org).fingerprint()
        stored = db.scalar(
            text(
                "SELECT profile FROM versions WHERE org_id=:org AND document_id=:doc AND number=:number"
            ),
            {**params, "number": before.published},
        )
        stale = stored != profile
    if not db.scalar(
        text(
            """UPDATE documents d SET steward=:steward_id,review_at=:review_at,expires_at=:expires_at
       WHERE d.org_id=:org AND d.id=:doc AND d.policy_revision=:revision
         AND :renew=(NOT """
            + CURRENT
            + """) AND (CAST(:expires_at AS timestamptz) IS NULL OR :expires_at>clock_timestamp())
       RETURNING id"""
        ),
        params,
    ):
        raise Problem("policy_conflict", 409)
    if stale and before.published is not None:
        # Never mix vector spaces, never overwrite a later upload or draft.
        # When there is already a newer edition it must complete or be retried.
        db.execute(
            text("UPDATE documents SET published=NULL WHERE org_id=:org AND id=:doc"),
            params,
        )
        if before.latest == before.published:
            versioning.restore(db, rights, doc, before.published, before.latest)
    return s.Done()


def expire(db: Session, rights: Visibility, doc: UUID, revision: int) -> Policy:
    before, _ = details(db, rights, doc, revision)
    if before.expired:
        raise Problem("policy_conflict", 409)
    if not db.scalar(
        text(
            """UPDATE documents d SET expires_at=clock_timestamp(),
       review_at=CASE WHEN review_at<statement_timestamp() THEN review_at END
       WHERE d.org_id=:org AND d.id=:doc AND d.policy_revision=:revision AND """
            + CURRENT
            + " RETURNING id"
        ),
        {"org": rights.org, "doc": doc, "revision": revision},
    ):
        raise Problem("policy_conflict", 409)
    return details(db, rights, doc)[0]


def confirm(db: Session, rights: Visibility, doc: UUID, data: ConfirmReview) -> Policy:
    before, _ = details(db, rights, doc, data.revision)
    if before.expired or before.published != data.expected_version:
        raise Problem("policy_conflict", 409)
    if not before.can_confirm:
        raise Problem("steward_required", 403)
    params = {"org": rights.org, "doc": doc, "user": rights.user, **data.model_dump()}
    if data.review_at and (
        (before.expires_at and data.review_at >= before.expires_at)
        or db.scalar(text("SELECT :review_at<=clock_timestamp()"), params)
    ):
        raise Problem("invalid_deadline", 422)
    if not db.scalar(
        text(
            """UPDATE documents d SET review_at=:review_at,reviewed_version=:expected_version,
         reviewed_by=:user,reviewed_at=clock_timestamp()
       WHERE d.org_id=:org AND d.id=:doc AND d.policy_revision=:revision AND d.published=:expected_version
       AND """
            + CURRENT
            + " RETURNING id"
        ),
        params,
    ):
        raise Problem("policy_conflict", 409)
    return details(db, rights, doc)[0]


def allow_expired_removal(
    db: Session, rights: Visibility, doc: UUID, revision: int
) -> None:
    before, _ = details(db, rights, doc, revision)
    if not before.expired:
        raise Problem("policy_conflict", 409)
