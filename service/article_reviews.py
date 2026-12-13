"""An author shares one revision with one peer, never a draft capability."""

from datetime import datetime
from typing import Literal
from uuid import UUID, uuid4

from pydantic import Field, field_validator
from sqlalchemy import text
from sqlalchemy.orm import Session

from service import (
    article_assets,
    article_structure,
    articles,
    edition,
    maintenance,
    quotas,
)
from service import schemas as s
from service.errors import Problem
from service.segments import clean
from service.visibility import Visibility

type View = Literal["received", "sent"]


class ReviewRequest(articles.DraftRevision):
    reviewer_id: UUID


class ReviewSummary(articles.DraftRevision, s.Title):
    id: UUID
    draft_id: UUID
    author: maintenance.Contributor
    reviewer: maintenance.Contributor
    created: datetime


class ReviewInbox(s.Payload):
    items: list[ReviewSummary]
    total: int


class CommentBody(s.Payload):
    block_id: UUID | None = None
    text: str = Field(min_length=1, max_length=1600)

    @field_validator("text")
    @classmethod
    def validate_text(cls, value: str) -> str:
        body = clean(value).strip()
        if not body or len(body) > 1600:
            raise ValueError("invalid")
        return body


class NewComment(articles.DraftRevision, CommentBody):
    pass


class ReviewComment(CommentBody):
    position: int
    created: datetime
    by_author: bool


class ReviewThread(ReviewSummary, article_assets.Attachments):
    markdown: str
    structure: article_structure.ArticleStructure | None
    total: int
    comments: list[ReviewComment]


def revoke(db: Session, org: UUID, user: UUID | None = None) -> None:
    """A later grant must not silently restore a withdrawn review."""
    rows = db.execute(
        text("""SELECT r.id,r.author_id,r.reviewer_id,d.branch_id,d.team_id
        FROM article_reviews r JOIN article_drafts d ON (d.org_id,d.id)=(r.org_id,r.draft_id)
        WHERE r.org_id=:org AND (CAST(:user AS uuid) IS NULL OR :user IN (r.author_id,r.reviewer_id))"""),
        {"org": org, "user": user},
    ).all()
    if not rows:
        return
    roster = maintenance.contributors(db, org)
    stale = []
    for row in rows:
        people = roster.get((row.branch_id, row.team_id), {})
        if row.author_id not in people or row.reviewer_id not in people:
            stale.append(row.id)
    if stale:
        db.execute(
            text(
                "DELETE FROM article_reviews WHERE org_id=:org AND id=ANY(CAST(:ids AS uuid[]))"
            ),
            {"org": org, "ids": stale},
        )


def candidates(
    db: Session,
    rights: Visibility,
    ident: UUID,
    revision: int,
    name: str,
    offset: int,
    limit: int,
) -> maintenance.Candidates:
    draft = articles.read(db, rights, ident, revision)
    if draft.outdated:
        raise Problem("draft_outdated", 409)
    people = maintenance.contributors(db, rights.org).get(
        (draft.branch_id, draft.team_id), {}
    )
    active = set(
        db.scalars(
            text(
                "SELECT reviewer_id FROM article_reviews WHERE org_id=:org AND draft_id=:draft"
            ),
            {"org": rights.org, "draft": ident},
        )
    )
    matching = sorted(
        (
            p
            for p in people.values()
            if p.id != rights.user
            and p.id not in active
            and name.casefold() in p.name.casefold()
        ),
        key=lambda p: (p.name.casefold(), p.id),
    )
    return maintenance.Candidates(
        items=matching[offset : offset + limit], total=len(matching)
    )


SOURCE = (
    articles.DRAFT_SOURCE
    + """
    JOIN article_reviews r ON (r.org_id,r.author_id,r.draft_id,r.revision) =
        (d.org_id,d.user_id,d.id,d.revision)
    WHERE d.base_version IS NOT DISTINCT FROM a.latest AND
    """
    + articles.ELIGIBLE
)

SUMMARY = """SELECT r.id,r.draft_id,r.author_id,r.reviewer_id,r.revision,r.created,
    d.branch_id,d.team_id,coalesce(a.title,d.title) AS title """


def summaries(
    db: Session, rights: Visibility, view: View | None = None, ident: UUID | None = None
) -> list[ReviewSummary]:
    # Only lightweight metadata. Check the second participant before counting,
    # paging or selecting any private text, including after a tree move.
    if ident:
        clause = " AND r.id=:id AND :user IN (r.author_id,r.reviewer_id)"
    elif view == "received":
        clause = " AND r.reviewer_id=:user"
    elif view == "sent":
        clause = " AND r.author_id=:user"
    else:
        raise Problem()
    rows = db.execute(
        text(SUMMARY + SOURCE + clause + " ORDER BY r.created DESC,r.id"),
        {**rights.filter(db, s.Scope()), "id": ident},
    ).all()
    if not rows:
        return []
    roster = maintenance.contributors(db, rights.org)
    result = []
    for row in rows:
        people = roster.get((row.branch_id, row.team_id), {})
        author = people.get(row.author_id)
        reviewer = people.get(row.reviewer_id)
        if author and reviewer:
            result.append(
                ReviewSummary(
                    id=row.id,
                    draft_id=row.draft_id,
                    revision=row.revision,
                    author=author,
                    reviewer=reviewer,
                    title=row.title,
                    created=row.created,
                )
            )
    return result


def listing(
    db: Session, rights: Visibility, view: View, offset: int, limit: int
) -> ReviewInbox:
    items = summaries(db, rights, view)
    return ReviewInbox(items=items[offset : offset + limit], total=len(items))


def current(db: Session, rights: Visibility, ident: UUID) -> ReviewSummary:
    items = summaries(db, rights, ident=ident)
    if not items:
        raise Problem()
    return items[0]


def replay(
    db: Session, rights: Visibility, draft_id: UUID, data: ReviewRequest, key: UUID
) -> ReviewSummary | None:
    row = db.execute(
        text("""SELECT review_id FROM review_actions
        WHERE org_id=:org AND user_id=:user AND request_id=:key AND action='review'"""),
        {"org": rights.org, "user": rights.user, "key": key},
    ).one_or_none()
    if row is None:
        return None
    if row.review_id is None:
        raise Problem()
    review = current(db, rights, row.review_id)
    if (review.draft_id, review.revision, review.reviewer.id) != (
        draft_id,
        data.revision,
        data.reviewer_id,
    ):
        raise Problem("discussion_conflict", 409)
    return review


def eligible(
    db: Session, rights: Visibility, ident: UUID, data: ReviewRequest
) -> articles.ArticleDraft:
    draft = articles.read(db, rights, ident, data.revision)
    if (
        data.reviewer_id == rights.user
        or data.reviewer_id
        not in maintenance.contributors(db, rights.org).get(
            (draft.branch_id, draft.team_id), {}
        )
    ):
        raise Problem()
    return draft


def invite(
    db: Session,
    rights: Visibility,
    snapshot: articles.ArticleDraft,
    data: ReviewRequest,
    key: UUID,
) -> ReviewSummary:
    previous = replay(db, rights, snapshot.id, data, key)
    if previous:
        return previous
    draft = eligible(db, rights, snapshot.id, data)
    if draft != snapshot or draft.outdated:
        raise Problem("draft_outdated", 409)
    ident = uuid4()
    params = {
        "org": rights.org,
        "user": rights.user,
        "reviewer": data.reviewer_id,
        "draft": snapshot.id,
        "revision": data.revision,
        "id": ident,
        "key": key,
    }
    active = set(
        db.scalars(
            text(
                "SELECT reviewer_id FROM article_reviews WHERE org_id=:org AND draft_id=:draft"
            ),
            params,
        )
    )
    if data.reviewer_id in active:
        raise Problem("discussion_conflict", 409)
    if len(active) >= 20:
        raise Problem("review_limit", 409)
    db.execute(
        text("""INSERT INTO article_reviews(org_id,id,author_id,reviewer_id,draft_id,revision)
        VALUES(:org,:id,:user,:reviewer,:draft,:revision)"""),
        params,
    )
    db.execute(
        text("""INSERT INTO review_actions(org_id,user_id,action,request_id,review_id)
        VALUES(:org,:user,'review',:key,:id)"""),
        params,
    )
    return current(db, rights, ident)


def close(db: Session, rights: Visibility, ident: UUID, revision: int) -> s.Done:
    review = current(db, rights, ident)
    if review.author.id != rights.user:
        raise Problem()
    if revision != review.revision:
        raise Problem("draft_conflict", 409)
    db.execute(
        text(
            "DELETE FROM article_reviews WHERE org_id=:org AND id=:id AND author_id=:user"
        ),
        {"org": rights.org, "id": ident, "user": rights.user},
    )
    return s.Done()


def content(
    db: Session, rights: Visibility, ident: UUID
) -> tuple[str, article_structure.ArticleStructure | None]:
    current(db, rights, ident)
    row = db.execute(
        text(
            "SELECT d.markdown,d.article_layout"
            + SOURCE
            + " AND r.id=:id AND :user IN (r.author_id,r.reviewer_id)"
        ),
        {**rights.filter(db, s.Scope()), "id": ident},
    ).one_or_none()
    if not row:
        raise Problem()
    return row.markdown, article_structure.load(row.article_layout, row.markdown)


COMMENTS = """SELECT position,by_author,created,block_id,body AS text FROM article_comments
    WHERE org_id=:org AND review_id=:id"""


def thread(
    db: Session, rights: Visibility, ident: UUID, offset: int, limit: int
) -> ReviewThread:
    markdown, structure = content(db, rights, ident)
    params = {"org": rights.org, "id": ident, "offset": offset, "limit": limit}
    rows = db.execute(
        text(COMMENTS + " ORDER BY position LIMIT :limit OFFSET :offset"), params
    ).mappings()
    total = db.scalar(
        text(
            "SELECT count(*) FROM article_comments WHERE org_id=:org AND review_id=:id"
        ),
        params,
    )
    review = current(db, rights, ident)
    return ReviewThread(
        **review.model_dump(),
        attachments=article_assets.draft_files(db, rights.org, review.draft_id, None),
        markdown=markdown,
        structure=structure,
        comments=[ReviewComment.model_validate(row) for row in rows],
        total=total,
    )


def image(db: Session, rights: Visibility, ident: UUID, digest: str) -> bytes:
    markdown, _ = content(db, rights, ident)
    if not any(match[2] == digest for match in edition.REFERENCE.finditer(markdown)):
        raise Problem()
    review = current(db, rights, ident)
    raw = articles.image_bytes(db, rights, review.draft_id, digest)
    current(db, rights, ident)
    return raw


def comment(
    db: Session, rights: Visibility, ident: UUID, data: NewComment, key: UUID
) -> ReviewComment:
    review = current(db, rights, ident)
    if review.revision != data.revision:
        raise Problem("draft_conflict", 409)
    if data.block_id:
        _, structure = content(db, rights, ident)
        if not structure or not any(
            block.id == data.block_id for block in structure.blocks
        ):
            raise Problem("invalid", 422)
    params = {
        "org": rights.org,
        "user": rights.user,
        "id": ident,
        "key": key,
        "author": review.author.id == rights.user,
        "body": data.text,
        "block": data.block_id,
    }
    receipt = db.execute(
        text("""SELECT review_id,position FROM review_actions
        WHERE org_id=:org AND user_id=:user AND action='comment' AND request_id=:key"""),
        params,
    ).one_or_none()
    if receipt is not None:
        if receipt.review_id is None:
            raise Problem()
        if receipt.review_id != ident:
            raise Problem("discussion_conflict", 409)
        position = receipt.position
    else:
        position = db.execute(
            text(
                "SELECT count(*)+1 FROM article_comments WHERE org_id=:org AND review_id=:id"
            ),
            params,
        ).scalar_one()
        if position > 100:
            raise Problem("review_limit", 409)
        quotas.reserve(db, rights.org, [len(data.text.encode())])
        db.execute(
            text("""INSERT INTO article_comments(org_id,review_id,position,by_author,block_id,body)
            VALUES(:org,:id,:position,:author,:block,:body)"""),
            {**params, "position": position},
        )
        db.execute(
            text("""INSERT INTO review_actions(org_id,user_id,action,request_id,review_id,position)
            VALUES(:org,:user,'comment',:key,:id,:position)"""),
            {**params, "position": position},
        )
    row = (
        db.execute(
            text(COMMENTS + " AND position=:position"), {**params, "position": position}
        )
        .mappings()
        .one()
    )
    result = ReviewComment.model_validate(row)
    if (result.text, result.block_id, result.by_author) != (
        data.text,
        data.block_id,
        params["author"],
    ):
        raise Problem("discussion_conflict", 409)
    current(db, rights, ident)
    return result
