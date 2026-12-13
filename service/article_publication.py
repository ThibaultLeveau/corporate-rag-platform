"""Replay a submission without aliasing the document's newer versions."""

from dataclasses import dataclass
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.orm import Session

from service import articles, library
from service import schemas as s
from service.article_structure import ArticleStructure
from service.errors import Problem
from service.visibility import Visibility


@dataclass(frozen=True)
class Publication:
    document: s.Document
    version: int


def replay(
    db: Session, rights: Visibility, key: UUID | None, draft: UUID, revision: int
) -> Publication | None:
    if key is None:
        return None
    # Keep only an unusable key after deletion. An unrelated draft must
    # never acquire that key, even if a delayed request arrives after purge.
    receipt = db.execute(
        text("""SELECT r.document_id,r.version,v.submitted_draft,v.submitted_revision
        FROM article_publications r
        LEFT JOIN documents d ON (d.org_id,d.id)=(r.org_id,r.document_id) AND d.article
        LEFT JOIN versions v ON (v.org_id,v.document_id,v.number)=(r.org_id,r.document_id,r.version)
          AND v.number>=d.first_visible AND v.submitted_audience=d.audience
        WHERE r.org_id=:org AND r.user_id=:user AND r.request_id=:key"""),
        {"org": rights.org, "user": rights.user, "key": key},
    ).one_or_none()
    if receipt is None:
        return None
    if receipt.submitted_draft is None:
        raise Problem()
    current = library.document(db, rights, receipt.document_id)
    if not current.editable:
        raise Problem()
    if receipt.submitted_draft != draft or receipt.submitted_revision != revision:
        raise Problem("conflict", 409)
    return Publication(current, receipt.version)


def submit(
    db: Session,
    rights: Visibility,
    key: UUID | None,
    draft: articles.ArticleDraft,
    raw: bytes,
    blocks: ArticleStructure,
) -> Publication:
    # Another caller can complete the operation while this caller is parsing.
    existing = replay(db, rights, key, draft.id, draft.revision)
    if existing:
        return existing
    document = articles.submit(db, rights, draft, raw, blocks)
    version = document.latest.number
    if key:
        db.execute(
            text("""WITH marked AS (
            UPDATE versions v SET submitted_draft=:draft,submitted_revision=:revision,submitted_audience=d.audience
            FROM documents d WHERE d.org_id=:org AND d.id=:doc AND d.article
              AND (v.org_id,v.document_id,v.number)=(d.org_id,d.id,:number)
            RETURNING v.org_id,v.document_id,v.number
          )
          INSERT INTO article_publications(org_id,user_id,request_id,document_id,version)
            SELECT org_id,:user,:key,document_id,number FROM marked
          RETURNING request_id"""),
            {
                "org": rights.org,
                "user": rights.user,
                "key": key,
                "doc": document.id,
                "number": version,
                "draft": draft.id,
                "revision": draft.revision,
            },
        ).scalar_one()
    return Publication(document, version)
