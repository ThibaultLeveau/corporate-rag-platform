"""An article stores an opaque reference only. Resolve it as the current reader."""

from uuid import UUID

from sqlalchemy import text
from sqlalchemy.orm import Session

from service import article_templates, library
from service import schemas as s
from service.errors import Problem
from service.visibility import VISIBLE, Visibility


class ArticleReference(s.Payload):
    reference: UUID
    markdown: str


class LinkedPassages(s.Payload):
    items: list[s.Passage]
    total: int


def reference(db: Session, rights: Visibility, document: UUID) -> ArticleReference:
    article_templates.require_contributor(rights)
    token = db.scalar(
        text(
            "SELECT d.link_ref FROM documents d WHERE d.id=:doc AND d.published IS NOT NULL AND "
            + VISIBLE
        ),
        {**rights.filter(db, s.Scope()), "doc": document},
    )
    if token is None:
        raise Problem()
    return ArticleReference(reference=token, markdown=f"[↗](internal/{token})")


def resolve(
    db: Session, rights: Visibility, ref: UUID, offset: int, limit: int
) -> LinkedPassages:
    # Filter both count and page against the current publication. No cached
    # title or audience is looked up from the referring article.
    source = library.ACTIVE + " AND d.link_ref=:ref"
    params = {
        **rights.filter(db, s.Scope()),
        "ref": ref,
        "offset": offset,
        "limit": limit,
    }
    rows = db.execute(
        text(
            "SELECT "
            + library.PASSAGE
            + source
            + " ORDER BY p.position LIMIT :limit OFFSET :offset"
        ),
        params,
    ).mappings()
    items = [s.Passage.model_validate(row) for row in rows]
    # Recheck the deadline even on an empty page beyond the last passage.
    total = db.scalar(text("SELECT count(*)" + source), params)
    if not total or (not items and offset < total):
        raise Problem()
    return LinkedPassages(items=items, total=total)
