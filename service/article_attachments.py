"""Required file slots, retryable validation and audience-checked attachment reads."""

import hashlib
from uuid import UUID, uuid4

from pydantic import Field, StrictBool, field_validator
from sqlalchemy import text
from sqlalchemy.orm import Session

from service import (
    article_assets,
    article_reviews,
    articles,
    attachment_jobs,
    library,
    manifest,
    quotas,
    signatures,
    uploads,
)
from service import schemas as s
from service.blocks import INLINE_SIZE, Location
from service.errors import Problem
from service.visibility import Visibility


class Declaration(articles.DraftRevision):
    filename: str = Field(min_length=3, max_length=180)
    size: int = Field(ge=1, le=INLINE_SIZE, strict=True)
    sha256: manifest.Digest
    downloadable: StrictBool = False

    @field_validator("filename")
    @classmethod
    def validate_filename(cls, value: str) -> str:
        name = manifest.Entry.relative(value)
        if "/" in name or name.startswith((".", "~")) or "." not in name:
            raise ValueError("invalid")
        return name


class Status(article_assets.Attachment, articles.DraftRevision):
    pass


class Target(s.Payload):
    draft_id: UUID | None = None
    review_id: UUID | None = None
    document_id: UUID | None = None
    version: int | None = Field(default=None, ge=1, le=2147483647)

    def model_post_init(self, context: object) -> None:
        if sum(
            v is not None for v in (self.draft_id, self.review_id, self.document_id)
        ) != 1 or (self.document_id is None) != (self.version is None):
            raise ValueError("Select exactly one source")


class Selection(Target):
    offset: int = Field(default=0, ge=0, le=1200)
    limit: int = Field(default=20, ge=1, le=100)


class AttachmentText(s.Payload):
    position: int
    body: str
    page: int | None
    section: str | None
    location: Location | None


class AttachmentPreview(s.Payload):
    file: article_assets.Attachment
    items: list[AttachmentText]
    total: int


def status(
    db: Session,
    rights: Visibility,
    draft_id: UUID,
    ident: UUID,
    revision: int | None = None,
) -> Status:
    draft = articles.read(db, rights, draft_id, revision)
    for item in draft.attachments:
        if item.id == ident:
            return Status(**item.model_dump(), revision=draft.revision)
    raise Problem()


def bump(db: Session, rights: Visibility, draft_id: UUID, delta: int) -> None:
    db.execute(
        text("""UPDATE article_drafts SET revision=revision+1,updated=clock_timestamp(),attachment_count=attachment_count+:delta
        WHERE org_id=:org AND user_id=:user AND id=:draft RETURNING id"""),
        {"org": rights.org, "user": rights.user, "draft": draft_id, "delta": delta},
    ).scalar_one()


def receipt(
    db: Session,
    rights: Visibility,
    draft: UUID,
    key: UUID,
    fingerprint: bytes,
    action: str,
) -> Status | None:
    row = db.execute(
        text("""SELECT draft_id,attachment_id,creation_hash FROM attachment_keys
        WHERE org_id=:org AND user_id=:user AND action=:action AND request_id=:key"""),
        {"org": rights.org, "user": rights.user, "key": key, "action": action},
    ).one_or_none()
    if not row:
        return None
    if row.draft_id is None:
        raise Problem()
    result = status(db, rights, row.draft_id, row.attachment_id)
    if row.draft_id != draft or row.creation_hash != fingerprint:
        raise Problem("conflict", 409)
    return result


def remember(
    db: Session,
    rights: Visibility,
    draft: UUID,
    key: UUID,
    fingerprint: bytes,
    action: str,
    ident: UUID,
) -> Status:
    db.execute(
        text("""INSERT INTO attachment_keys(org_id,user_id,action,request_id,draft_id,attachment_id,creation_hash)
        VALUES(:org,:user,:action,:key,:draft,:id,:hash)"""),
        {
            "org": rights.org,
            "user": rights.user,
            "action": action,
            "key": key,
            "draft": draft,
            "id": ident,
            "hash": fingerprint,
        },
    )
    return status(db, rights, draft, ident)


def declare(
    db: Session, rights: Visibility, draft_id: UUID, data: Declaration, key: UUID
) -> Status:
    fingerprint = hashlib.sha256(data.model_dump_json().encode()).digest()
    prior = receipt(db, rights, draft_id, key, fingerprint, "reserve")
    if prior:
        return prior
    draft = articles.read(db, rights, draft_id, data.revision)
    if draft.outdated:
        raise Problem("draft_outdated", 409)
    uploads.file_type(data.filename)
    if any(
        item.filename.casefold() == data.filename.casefold()
        for item in draft.attachments
    ):
        raise Problem("attachment_collision", 409)
    if (
        len(draft.attachments) >= 12
        or data.size + sum(item.size for item in draft.attachments) > INLINE_SIZE
    ):
        raise Problem("attachment_limit", 409)
    quotas.reserve(db, rights.org, [data.size])
    ident = uuid4()
    db.execute(
        text("""INSERT INTO article_attachments(org_id,draft_id,id,filename,name_key,size,digest,downloadable)
        VALUES(:org,:draft,:id,:name,:normalized,:size,:digest,:share)"""),
        {
            "org": rights.org,
            "draft": draft_id,
            "id": ident,
            "name": data.filename,
            "normalized": data.filename.casefold(),
            "size": data.size,
            "digest": bytes.fromhex(data.sha256),
            "share": data.downloadable,
        },
    )
    bump(db, rights, draft_id, 1)
    return remember(db, rights, draft_id, key, fingerprint, "reserve", ident)


def receive(
    db: Session,
    rights: Visibility,
    draft: UUID,
    ident: UUID,
    revision: int,
    raw: bytes,
    key: UUID | None = None,
) -> Status:
    submitted = hashlib.sha256(raw).digest()
    fingerprint = hashlib.sha256(
        ident.bytes + revision.to_bytes(4, "big") + submitted
    ).digest()
    if key is not None and (
        prior := receipt(db, rights, draft, key, fingerprint, "send")
    ):
        return prior
    item = status(db, rights, draft, ident, revision)
    params = {"org": rights.org, "draft": draft, "id": ident}
    digest = db.scalar(
        text(
            "SELECT digest FROM article_attachments WHERE org_id=:org AND draft_id=:draft AND id=:id"
        ),
        params,
    )
    if len(raw) != item.size or submitted != digest:
        raise Problem("checksum_mismatch", 422)
    if item.state in ("waiting", "failed"):
        fmt = uploads.file_type(item.filename)
        signatures.validate_signature(fmt, raw[:16], has_null=b"\0" in raw)
        db.execute(
            text("""UPDATE article_attachments SET state='pending',content=:raw,attempts=0,error=NULL,
            available=clock_timestamp() WHERE org_id=:org AND draft_id=:draft AND id=:id"""),
            {**params, "raw": raw},
        )
    if key is not None:
        return remember(db, rights, draft, key, fingerprint, "send", ident)
    return status(db, rights, draft, ident)


def approve(
    db: Session, rights: Visibility, draft: UUID, ident: UUID, revision: int, key: UUID
) -> Status:
    fingerprint = hashlib.sha256(ident.bytes + revision.to_bytes(4, "big")).digest()
    previous = receipt(db, rights, draft, key, fingerprint, "approve")
    if previous:
        return previous
    item = status(db, rights, draft, ident, revision)
    if item.state != "review":
        raise Problem("attachment_incomplete", 409)
    db.execute(
        text(
            """UPDATE article_attachments SET state='ready' WHERE org_id=:org AND draft_id=:draft AND id=:id"""
        ),
        {"org": rights.org, "draft": draft, "id": ident},
    )
    return remember(db, rights, draft, key, fingerprint, "approve", ident)


def remove(
    db: Session, rights: Visibility, draft: UUID, ident: UUID, revision: int
) -> articles.ArticleDraft:
    status(db, rights, draft, ident, revision)
    db.execute(
        text(
            "DELETE FROM article_attachments WHERE org_id=:org AND draft_id=:draft AND id=:id RETURNING id"
        ),
        {"org": rights.org, "draft": draft, "id": ident},
    ).scalar_one()
    bump(db, rights, draft, -1)
    return articles.read(db, rights, draft)


def locate(
    db: Session, rights: Visibility, target: Target, ident: UUID
) -> tuple[article_assets.Attachment, UUID | None]:
    if target.draft_id:
        draft = articles.read(db, rights, target.draft_id)
        items = draft.attachments
        parent: UUID | None = draft.id
    elif target.review_id:
        review = article_reviews.current(db, rights, target.review_id)
        parent = review.draft_id
        items = article_assets.draft_files(db, rights.org, parent, None)
        article_assets.complete(items)
    elif target.document_id and target.version:
        doc = library.document(db, rights, target.document_id)
        if not doc.article or doc.published != target.version:
            raise Problem()
        parent = None
        items = article_assets.published(db, rights.org, doc.id, target.version)
    else:
        raise Problem()
    for item in items:
        if item.id == ident and (
            item.state == "ready" or (target.draft_id and item.state == "review")
        ):
            return item, parent
    raise Problem()


def read(
    db: Session,
    rights: Visibility,
    target: Target,
    ident: UUID,
    *,
    original: bool = False,
) -> tuple[article_assets.Attachment, bytes]:
    item, draft = locate(db, rights, target, ident)
    if original and not item.downloadable:
        raise Problem()
    fields = "content,digest" if original else "preview,checksum"
    row = db.execute(
        text(
            "SELECT "
            + fields
            + """ FROM article_attachments WHERE org_id=:org AND id=:id AND
        (draft_id=:draft OR (document_id=:doc AND version=:version))"""
        ),
        {
            "org": rights.org,
            "id": ident,
            "draft": draft,
            "doc": target.document_id,
            "version": target.version,
        },
    ).one_or_none()
    if row is None or not row[0] or hashlib.sha256(row[0]).digest() != row[1]:
        raise Problem("integrity_failed", 503)
    locate(db, rights, target, ident)
    return item, bytes(row[0])


def preview(
    db: Session, rights: Visibility, target: Selection, ident: UUID
) -> AttachmentPreview:
    item, raw = read(db, rights, target, ident)
    chunks = attachment_jobs.CHUNKS.validate_json(raw)
    items = [
        AttachmentText(
            position=i, body=c.body, section=c.section, page=c.page, location=c.location
        )
        for i, c in enumerate(
            chunks[target.offset : target.offset + target.limit], target.offset + 1
        )
    ]
    locate(db, rights, target, ident)
    return AttachmentPreview(file=item, total=len(chunks), items=items)
