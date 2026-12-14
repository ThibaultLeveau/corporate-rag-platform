"""Frozen article appendices. Only pass a draft or version after checking access."""

import hashlib
import json
from typing import Literal
from uuid import UUID

from pydantic import Field
from sqlalchemy import text
from sqlalchemy.orm import Session

from service import formats, quotas
from service import schemas as s
from service.errors import Problem


class Attachment(s.Payload):
    id: UUID
    filename: str
    size: int
    downloadable: bool
    state: Literal["waiting", "pending", "checking", "failed", "review", "ready"]
    error: str | None


class Attachments(s.Payload):
    attachments: list[Attachment] = Field(
        default_factory=list, max_length=12, exclude_if=lambda items: not items
    )


FIELDS = "id,filename,size,downloadable,state,error"
COPIED = "id,filename,name_key,size,digest,downloadable,state,created,content,preview,checksum"
VERSION = "org_id=:org AND document_id=:doc AND version=:version"


def draft_files(
    db: Session, org: UUID, draft: UUID, expected: int | None
) -> list[Attachment]:
    rows = db.execute(
        text(
            "SELECT "
            + FIELDS
            + " FROM article_attachments WHERE org_id=:org AND draft_id=:draft ORDER BY created,id"
        ),
        {"org": org, "draft": draft},
    ).mappings()
    items = [Attachment.model_validate(r) for r in rows]
    if expected is None:
        expected = db.scalar(
            text(
                "SELECT attachment_count FROM article_drafts WHERE org_id=:org AND id=:draft"
            ),
            {"org": org, "draft": draft},
        )
    if len(items) != expected:
        raise Problem("integrity_failed", 503)
    return items


def complete(items: list[Attachment]) -> None:
    if any(f.state != "ready" for f in items):
        raise Problem("attachment_incomplete", 409)


def signature(db: Session, org: UUID, doc: UUID, version: int) -> bytes | None:
    # Bind the whole set, including the release mode. Per-row byte counts
    # and both SHA-256 checksums are constrained at every write in PostgreSQL.
    rows = db.execute(
        text(
            """SELECT id::text,filename,size,downloadable,encode(digest,'hex'),encode(checksum,'hex')
        FROM article_attachments WHERE """
            + VERSION
            + " ORDER BY id"
        ),
        {"org": org, "doc": doc, "version": version},
    ).all()
    if not rows:
        return None
    return hashlib.sha256(json.dumps([tuple(row) for row in rows]).encode()).digest()


def verify(db: Session, org: UUID, doc: UUID, version: int) -> None:
    expected = db.execute(
        text(
            "SELECT attachment_hash FROM versions WHERE org_id=:org AND document_id=:doc AND number=:version"
        ),
        {"org": org, "doc": doc, "version": version},
    ).scalar_one()
    if expected != signature(db, org, doc, version):
        raise Problem("integrity_failed", 503)


def published(db: Session, org: UUID, doc: UUID, version: int) -> list[Attachment]:
    verify(db, org, doc, version)
    rows = db.execute(
        text(
            "SELECT "
            + FIELDS
            + " FROM article_attachments WHERE "
            + VERSION
            + " ORDER BY created,id"
        ),
        {"org": org, "doc": doc, "version": version},
    ).mappings()
    return [Attachment.model_validate(row) for row in rows]


def bind(
    db: Session,
    org: UUID,
    draft: UUID,
    doc: UUID,
    version: int,
    items: list[Attachment],
) -> bytes | None:
    complete(items)
    params = {"org": org, "draft": draft, "doc": doc, "version": version}
    moved = set(
        db.scalars(
            text("""UPDATE article_attachments SET document_id=:doc,version=:version,draft_id=NULL
        WHERE org_id=:org AND draft_id=:draft AND state='ready' RETURNING id"""),
            params,
        )
    )
    if moved != {item.id for item in items}:
        raise Problem("integrity_failed", 503)
    return signature(db, org, doc, version)


def duplicate(
    db: Session,
    org: UUID,
    *,
    draft: UUID | None = None,
    doc: UUID | None = None,
    version: int | None = None,
    to_draft: UUID | None = None,
    to_version: int | None = None,
) -> None:
    # A conflict copy cannot orphan or silently lose a pending upload.
    if (draft is None) == (doc is None or version is None) or (to_draft is None) == (
        to_version is None
    ):
        raise ValueError("Invalid attachment copy")
    if doc is not None and version is not None:
        verify(db, org, doc, version)
    source = "org_id=:org AND draft_id=:draft" if draft else VERSION
    params = {
        "org": org,
        "draft": draft,
        "doc": doc,
        "version": version,
        "target": to_draft,
        "number": to_version,
        "target_doc": doc if to_version else None,
    }
    rows = db.execute(
        text(
            "SELECT size,octet_length(preview) AS extra,state FROM article_attachments WHERE "
            + source
        ),
        params,
    ).all()
    if not rows:
        return
    if any(row.state != "ready" for row in rows):
        raise Problem("attachment_incomplete", 409)
    quotas.reserve(
        db, org, [row.size for row in rows], extra=sum(row.extra for row in rows)
    )
    db.execute(
        text(
            "INSERT INTO article_attachments(org_id,draft_id,document_id,version,"
            + COPIED
            + ") SELECT org_id,:target,:target_doc,:number,"
            + COPIED
            + " FROM article_attachments WHERE "
            + source
        ),
        params,
    )
    if to_draft:
        if doc is not None:
            documents = ["%." + ext for ext in formats.REVIEW_DOCUMENTS]
            slides = ["%." + ext for ext in formats.REVIEW_PRESENTATIONS]
            db.execute(
                text("""UPDATE article_attachments a SET
                   state=CASE WHEN content IS NULL THEN 'failed' ELSE 'pending' END,
                   error=CASE WHEN content IS NULL THEN
                     CASE WHEN lower(a.filename) LIKE ANY(:documents) THEN 'document_review' ELSE 'presentation_review' END END,
                   attempts=0,available=clock_timestamp(),lease=NULL,preview=NULL,checksum=NULL
                   WHERE a.org_id=:org AND a.draft_id=:target AND lower(a.filename) LIKE ANY(:review)
                     AND EXISTS (SELECT FROM versions WHERE org_id=:org AND document_id=:doc
                       AND number=:version AND error IN ('presentation_review','document_review'))"""),
                {**params, "documents": documents, "review": documents + slides},
            )
        db.execute(
            text(
                "UPDATE article_drafts SET attachment_count=:count WHERE org_id=:org AND id=:target"
            ),
            {**params, "count": len(rows)},
        )
    elif doc and to_version:
        db.execute(
            text("""UPDATE versions SET attachment_hash=(SELECT attachment_hash FROM versions
            WHERE org_id=:org AND document_id=:doc AND number=:version)
            WHERE org_id=:org AND document_id=:doc AND number=:number"""),
            params,
        )
        verify(db, org, doc, to_version)
