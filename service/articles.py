"""Private drafts and atomic publication through the standard ingestion queue."""

import hashlib
import re
import subprocess
import sys
from dataclasses import dataclass
from datetime import datetime
from functools import cached_property
from pathlib import Path
from threading import BoundedSemaphore
from typing import Annotated, Literal, Self
from uuid import UUID, uuid4

from pydantic import AfterValidator, Field, TypeAdapter, model_validator
from sqlalchemy import text
from sqlalchemy.orm import Session

from service import (
    article_assets,
    article_paste,
    edition,
    folders,
    ingestion,
    library,
    originals,
    parsers,
    quotas,
)
from service import article_structure as structure
from service import schemas as s
from service.blocks import CaptureSettings
from service.errors import Problem
from service.segments import clean
from service.visibility import AUDIENCE, CURRENT, EDITABLE, Visibility

PARSERS = BoundedSemaphore(2)


def safe_text(value: str) -> str:
    clean(value)
    return value


DraftText = Annotated[
    str, Field(max_length=edition.MAX_SOURCE), AfterValidator(safe_text)
]


class ArticleStart(s.Destination, s.Title):
    markdown: DraftText = ""


class DraftRevision(s.Payload):
    revision: int = Field(ge=1, le=2147483647, strict=True)


class DraftUpdate(DraftRevision, s.Title):
    markdown: DraftText


class DraftSummary(s.Destination, s.Title, DraftRevision):
    id: UUID
    updated: datetime
    document_id: UUID | None
    base_version: int | None
    outdated: bool


class ArticleDraft(DraftSummary, article_assets.Attachments):
    markdown: str
    structure: structure.ArticleStructure | None


class DraftPage(s.Payload):
    items: list[DraftSummary]
    total: int


class ArticleSource(s.Title, article_assets.Attachments):
    version: int
    markdown: str
    structure: structure.ArticleStructure | None


class ImageFields(s.Payload):
    format: Literal["jpg", "jpeg", "png", "webp"]
    sha256: str = Field(pattern=r"^[a-fA-F0-9]{64}$")
    revision: int | None = Field(default=None, ge=1, le=2147483647, strict=True)
    alternative: str | None = Field(default=None, min_length=1, max_length=160)

    @model_validator(mode="after")
    def check_reference(self) -> Self:
        # Legacy file pickers only request a digest. A ready-to-insert reference
        # binds both the description and its destination to one draft revision.
        alt = self.alternative
        if (self.revision is None) != (alt is None):
            raise ValueError("invalid_reference")
        if alt is not None and (
            not clean(alt).strip()
            or alt != alt.strip()
            or re.search(
                r"[\[\]<>\\\t\r\n\u2028-\u202e\u2066-\u2069]|data\s*:\s*image",
                alt,
                re.IGNORECASE,
            )
        ):
            raise ValueError("invalid_reference")
        return self


class ArticleImage(ImageFields, s.FilePayload):
    content: str = Field(
        min_length=4, max_length=2796204, json_schema_extra={"format": "byte"}
    )

    @cached_property
    def original(self) -> bytes:
        return library.raw_content(self.content)


class ImageFile(ImageFields):
    content: bytes = Field(
        strict=True,
        min_length=1,
        max_length=edition.IMAGE_BYTES,
        json_schema_extra={"format": "binary"},
    )

    @property
    def original(self) -> bytes:
        return self.content


type ImageSource = ArticleImage | ImageFile


class ImageReference(s.Payload):
    sha256: str
    markdown: str | None = Field(default=None, exclude_if=lambda value: value is None)


FIELDS = """d.id,d.revision,d.updated,d.document_id,d.branch_id,d.team_id,CASE WHEN f.root THEN NULL ELSE d.folder_id END AS folder_id,
    d.base_version,coalesce(a.title,d.title) AS title,(d.base_version IS DISTINCT FROM a.latest) AS outdated"""
DRAFT_SOURCE = """ FROM article_drafts d
    LEFT JOIN documents a ON (d.org_id,d.document_id,d.audience)=(a.org_id,a.id,a.audience)
    LEFT JOIN folders f ON (d.org_id,d.folder_id,d.audience)=(f.org_id,f.id,f.audience)
    """
ELIGIBLE = (
    AUDIENCE
    + " AND "
    + EDITABLE
    + """
    AND (d.folder_id IS NULL OR (f.id IS NOT NULL AND f.archive_root IS NULL))
    AND (d.document_id IS NULL OR (a.article AND NOT a.archived AND """
    + CURRENT.replace("d.expires_at", "a.expires_at")
    + """ AND d.base_version>=a.first_visible
       AND d.folder_id IS NOT DISTINCT FROM a.folder_id))"""
)


SOURCE = DRAFT_SOURCE + " WHERE d.user_id=:user AND " + ELIGIBLE


def listing(db: Session, rights: Visibility, offset: int, limit: int) -> DraftPage:
    params = {**rights.filter(db, s.Scope()), "offset": offset, "limit": limit}
    total = db.scalar(text("SELECT count(*)" + SOURCE), params)
    rows = db.execute(
        text(
            "SELECT "
            + FIELDS
            + SOURCE
            + " ORDER BY d.updated DESC,d.id LIMIT :limit OFFSET :offset"
        ),
        params,
    ).mappings()
    return DraftPage(total=total, items=[DraftSummary.model_validate(r) for r in rows])


def read(
    db: Session, rights: Visibility, ident: UUID, revision: int | None = None
) -> ArticleDraft:
    row = (
        db.execute(
            text(
                "SELECT "
                + FIELDS
                + ",d.markdown,d.article_layout,d.attachment_count"
                + SOURCE
                + " AND d.id=:id"
            ),
            {**rights.filter(db, s.Scope()), "id": ident},
        )
        .mappings()
        .one_or_none()
    )
    if not row:
        raise Problem()
    record = dict(row)
    record["structure"] = structure.load(
        record.pop("article_layout"), record["markdown"]
    )
    record["attachments"] = article_assets.draft_files(
        db, rights.org, ident, record.pop("attachment_count")
    )
    draft = ArticleDraft.model_validate(record)
    if revision is not None and revision != draft.revision:
        raise Problem("draft_conflict", 409)
    return draft


def convert_clipboard(data: article_paste.Clipboard) -> article_paste.PasteResult:
    if not PARSERS.acquire(blocking=False):
        raise Problem("busy", 503)
    try:
        return parsers.run(
            "article-paste",
            data.html.encode(),
            CaptureSettings(),
            TypeAdapter(article_paste.PasteResult),
        )
    finally:
        PARSERS.release()


def layout(
    markdown: str, previous: ArticleDraft | None = None
) -> structure.ArticleStructure:
    if not markdown:
        return structure.build([], markdown)
    if not PARSERS.acquire(blocking=False):
        raise Problem("busy", 503)
    try:
        spans = parsers.run(
            "article-blocks", markdown.encode(), CaptureSettings(), structure.SPANS
        )
    finally:
        PARSERS.release()
    return structure.build(
        spans,
        markdown,
        previous.structure if previous else None,
        previous.markdown if previous else "",
    )


def version_layout(
    db: Session, rights: Visibility, doc: UUID, version: int, markdown: str
) -> structure.ArticleStructure | None:
    raw = db.execute(
        text("""SELECT article_layout FROM versions
             WHERE org_id=:org AND document_id=:doc AND number=:version"""),
        {"org": rights.org, "doc": doc, "version": version},
    ).scalar_one()
    return structure.load(raw, markdown)


@dataclass(frozen=True)
class Imported:
    digest: bytes
    images: list[bytes]


def start(
    db: Session,
    rights: Visibility,
    data: ArticleStart,
    *,
    blocks: structure.ArticleStructure | None,
    previous: s.Document | None = None,
    key: UUID | None = None,
    copy_from: tuple[ArticleDraft, int] | None = None,
    imported: Imported | None = None,
) -> ArticleDraft:
    folders.destination(db, rights, data, data.folder_id)
    operation = "copy" if copy_from else "create"
    footprint = data.model_dump_json().encode()
    if imported:
        operation = "markdown"
        # Use the original bytes so two inputs normalizing to the same image
        # are still different operations, even after a software upgrade.
        footprint = (
            imported.digest + data.model_dump_json(exclude={"markdown"}).encode()
        )
    if copy_from:
        source, expected = copy_from
        footprint = source.id.bytes + expected.to_bytes(4, "big") + footprint
    fingerprint = hashlib.sha256(footprint).digest() if key else None
    if key:
        receipt = db.execute(
            text("""SELECT r.draft_id,d.creation_hash FROM draft_creations r
              LEFT JOIN article_drafts d ON (d.org_id,d.user_id,d.id)=(r.org_id,r.user_id,r.draft_id)
              WHERE r.org_id=:org AND r.user_id=:user AND r.operation=:op AND r.request_id=:key"""),
            {"org": rights.org, "user": rights.user, "key": key, "op": operation},
        ).one_or_none()
        if receipt:
            if receipt.draft_id is None:
                raise Problem()
            existing = read(db, rights, receipt.draft_id)
            if receipt.creation_hash != fingerprint:
                raise Problem("conflict", 409)
            return existing
    if copy_from and copy_from[0].revision != copy_from[1]:
        raise Problem("draft_conflict", 409)
    ident = uuid4()
    params = {
        "org": rights.org,
        "user": rights.user,
        **data.model_dump(),
        "id": ident,
        "doc": previous.id if previous else None,
        "base": previous.latest.number if previous else None,
        "layout": blocks.model_dump_json() if blocks else None,
        "digest": fingerprint,
        "op": operation,
        "key": key,
    }
    if db.scalar(
        text(
            "SELECT count(*)>=100 FROM article_drafts WHERE org_id=:org AND user_id=:user"
        ),
        params,
    ):
        raise Problem("draft_limit", 409)
    quotas.reserve(db, rights.org, [len(data.markdown.encode())])
    db.execute(
        text("""INSERT INTO article_drafts(org_id,id,user_id,title,branch_id,team_id,folder_id,document_id,base_version,markdown,creation_hash,article_layout)
       VALUES(:org,:id,:user,:title,:branch_id,:team_id,:folder_id,:doc,:base,:markdown,:digest,CAST(:layout AS jsonb))"""),
        params,
    )
    if key:
        db.execute(
            text("""INSERT INTO draft_creations(org_id,user_id,operation,request_id,draft_id)
            VALUES(:org,:user,:op,:key,:id)"""),
            params,
        )
    if imported:
        for picture in imported.images:
            store(db, rights, ident, picture)
    if copy_from:
        source = copy_from[0]
        references = {match[2] for match in edition.REFERENCE.finditer(data.markdown)}
        if len(references) > edition.MAX_IMAGES:
            raise Problem("image_limit", 409)
        for digest in references:
            store(db, rights, ident, image(db, rights, source.id, digest))
        read(db, rights, source.id, source.revision)
        article_assets.duplicate(db, rights.org, draft=source.id, to_draft=ident)
    return read(db, rights, ident)


def save(
    db: Session,
    rights: Visibility,
    ident: UUID,
    data: DraftUpdate,
    blocks: structure.ArticleStructure,
) -> ArticleDraft:
    draft = read(db, rights, ident)
    if data.revision != draft.revision:
        # Receipt of the last successful PUT can be lost when a tab goes offline.
        if (data.revision + 1, data.title, data.markdown) == (
            draft.revision,
            draft.title,
            draft.markdown,
        ):
            return draft
        raise Problem("draft_conflict", 409)
    if draft.document_id and draft.title != data.title:
        raise Problem("draft_conflict", 409)
    growth = len(data.markdown.encode()) - len(draft.markdown.encode())
    if growth > 0:
        quotas.reserve(db, rights.org, [growth])
    db.execute(
        text("""UPDATE article_drafts SET revision=revision+1,updated=now(),title=:title,markdown=:markdown,article_layout=CAST(:layout AS jsonb)
        WHERE org_id=:org AND id=:id AND user_id=:user"""),
        {
            "org": rights.org,
            "user": rights.user,
            "id": ident,
            "title": data.title,
            "markdown": data.markdown,
            "layout": blocks.model_dump_json(),
        },
    )
    return read(db, rights, ident)


def discard(db: Session, rights: Visibility, ident: UUID, revision: int) -> None:
    read(db, rights, ident, revision)
    db.execute(
        text(
            "DELETE FROM article_drafts WHERE org_id=:org AND id=:id AND user_id=:user"
        ),
        {"org": rights.org, "user": rights.user, "id": ident},
    )


def normalized(data: ImageSource) -> bytes:
    raw, _ = library.verify_upload(data.format, data.original, data.sha256)
    if len(raw) > edition.IMAGE_BYTES:
        raise Problem("too_large", 413)
    if not PARSERS.acquire(blocking=False):
        raise Problem("busy", 503)
    try:
        proc = subprocess.run(
            [
                sys.executable,
                "-I",
                str(Path(__file__).with_name("extract.py")),
                "article-image",
                "normalize",
            ],
            input=raw,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            env={"PYTHONDONTWRITEBYTECODE": "1"},
            timeout=10,
            check=True,
        )
    except subprocess.SubprocessError:
        raise Problem("parser_limit", 422) from None
    finally:
        PARSERS.release()
    if not proc.stdout.startswith(b"\x89PNG\r\n\x1a\n"):
        raise Problem(
            "parser_limit" if b"parser_limit" in proc.stdout else "invalid_file", 422
        )
    return proc.stdout


def store(
    db: Session,
    rights: Visibility,
    ident: UUID,
    raw: bytes,
    alternative: str | None = None,
) -> ImageReference:
    digest = hashlib.sha256(raw).digest()
    params = {"org": rights.org, "id": ident, "digest": digest}
    count, exists = db.execute(
        text("""SELECT count(*),bool_or(digest=:digest) FROM draft_images
      WHERE org_id=:org AND draft_id=:id"""),
        params,
    ).one()
    if not exists:
        if count >= edition.MAX_IMAGES:
            raise Problem("image_limit", 409)
        quotas.reserve(db, rights.org, [len(raw)])
        db.execute(
            text(
                "INSERT INTO draft_images(org_id,draft_id,digest,content) VALUES (:org,:id,:digest,:raw)"
            ),
            {**params, "raw": raw},
        )
    return reference(digest, alternative)


def reference(digest: bytes, alternative: str | None) -> ImageReference:
    return ImageReference(
        sha256=digest.hex(),
        markdown=f"![{alternative}](media/{digest.hex()})" if alternative else None,
    )


def image(db: Session, rights: Visibility, ident: UUID, digest: str) -> bytes:
    read(db, rights, ident)
    return image_bytes(db, rights, ident, digest)


def image_bytes(db: Session, rights: Visibility, ident: UUID, digest: str) -> bytes:
    """The caller must first authorize the draft or its exact review revision."""
    raw = db.scalar(
        text(
            "SELECT content FROM draft_images WHERE org_id=:org AND draft_id=:id AND digest=:digest"
        ),
        {"org": rights.org, "id": ident, "digest": bytes.fromhex(digest)},
    )
    if raw is None:
        raise Problem()
    originals.verify(raw, len(raw), bytes.fromhex(digest))
    return bytes(raw)


def unpack(raw: bytes) -> tuple[str, dict[str, bytes]]:
    try:
        return edition.unpack(raw)
    except ValueError:
        raise Problem("integrity_failed", 503) from None


def published(
    db: Session, rights: Visibility, doc: UUID, version: int
) -> tuple[ArticleSource, dict[str, bytes]]:
    current = library.document(db, rights, doc)
    if not current.article or current.published != version:
        raise Problem()
    _, raw = library.download(db, rights, doc, version)
    markdown, images = unpack(raw)
    return ArticleSource(
        title=current.title,
        attachments=article_assets.published(db, rights.org, doc, version),
        version=version,
        markdown=markdown,
        structure=version_layout(db, rights, doc, version, markdown),
    ), images


def edit(db: Session, rights: Visibility, doc: UUID, expected: int) -> ArticleDraft:
    previous = library.document(db, rights, doc, edit=True)
    if not previous.article:
        raise Problem()
    params = {"org": rights.org, "user": rights.user, "doc": doc, "version": expected}
    existing = db.scalar(
        text(
            "SELECT id FROM article_drafts WHERE org_id=:org AND user_id=:user AND document_id=:doc"
        ),
        params,
    )
    if existing:
        return read(db, rights, existing)
    if previous.latest.number != expected or previous.latest.state not in {
        "ready",
        "failed",
    }:
        raise Problem("draft_outdated", 409)
    if previous.latest.state == "failed":
        row = db.execute(
            text("""SELECT pending,size,sha256,author,error,storage,profile FROM versions
          WHERE org_id=:org AND document_id=:doc AND number=:version AND state='failed'"""),
            params,
        ).one()
        if row.author != rights.user:
            raise Problem()
        if (
            row.error in {"presentation_review", "document_review"}
            and row.profile is not None
        ):
            # Only the submitter with a current grant can recover the article
            # body. Its withdrawn attachment is checked again on the draft.
            raw = originals.read(library.FILES / str(row.storage), row.size, row.sha256)
        elif row.pending is not None:
            raw = bytes(row.pending)
            originals.verify(raw, row.size, row.sha256)
        else:
            raise Problem("integrity_failed", 503)
    else:
        _, raw = library.download(db, rights, doc, expected)
    markdown, images = unpack(raw)
    draft = start(
        db,
        rights,
        ArticleStart(
            title=previous.title,
            team_id=previous.team_id,
            branch_id=previous.branch_id,
            folder_id=previous.folder_id,
            markdown=markdown,
        ),
        blocks=version_layout(db, rights, doc, expected, markdown),
        previous=previous,
    )
    article_assets.duplicate(
        db, rights.org, doc=doc, version=expected, to_draft=draft.id
    )
    for data in images.values():
        store(db, rights, draft.id, data)
    return read(db, rights, draft.id)


def prepare(
    db: Session, rights: Visibility, ident: UUID, revision: int
) -> tuple[ArticleDraft, bytes, structure.ArticleStructure]:
    draft = read(db, rights, ident, revision)
    if draft.outdated:
        raise Problem("draft_outdated", 409)
    article_assets.complete(draft.attachments)
    if not draft.markdown.strip():
        raise Problem("no_text", 422)
    images = {
        digest.hex(): data
        for digest, data in db.execute(
            text(
                "SELECT digest,content FROM draft_images WHERE org_id=:org AND draft_id=:id"
            ),
            {"org": rights.org, "id": ident},
        )
    }
    db.close()
    blocks = draft.structure or layout(draft.markdown)
    if not PARSERS.acquire(blocking=False):
        raise Problem("busy", 503)
    try:
        try:
            raw = edition.pack(blocks.render(draft.markdown), images)
        except ValueError as exc:
            raise Problem(
                "file_limit" if str(exc) == "parser_limit" else "unsafe_article", 422
            ) from None
        # Reject unsupported content before consuming the private draft.
        ingestion.extract("article", raw)
        return draft, raw, blocks
    finally:
        PARSERS.release()


def submit(
    db: Session,
    rights: Visibility,
    draft: ArticleDraft,
    raw: bytes,
    blocks: structure.ArticleStructure,
) -> s.Document:
    if read(db, rights, draft.id, draft.revision) != draft or draft.outdated:
        raise Problem("draft_outdated", 409)
    folders.destination(db, rights, draft, draft.folder_id)
    digest = hashlib.sha256(raw).digest()
    doc = draft.document_id or uuid4()
    number = (draft.base_version or 0) + 1
    seal = article_assets.bind(db, rights.org, draft.id, doc, number, draft.attachments)
    # Release the draft reservation in the same transaction. On failure it rolls back.
    db.execute(
        text(
            "DELETE FROM article_drafts WHERE org_id=:org AND id=:draft AND revision=:rev AND user_id=:user RETURNING id"
        ),
        {
            "org": rights.org,
            "draft": draft.id,
            "rev": draft.revision,
            "user": rights.user,
        },
    ).scalar_one()
    if draft.document_id:
        previous = library.document(db, rights, draft.document_id, edit=True)
        if (
            not previous.article
            or previous.latest.number != draft.base_version
            or previous.latest.state not in {"ready", "failed"}
        ):
            raise Problem("draft_outdated", 409)
        submitted = library.append_version(
            db,
            rights,
            previous,
            "md",
            raw,
            digest,
            article_layout=blocks.model_dump_json(),
        )
        seal_version(db, rights.org, doc, number, seal)
        return submitted
    db.execute(
        text("""INSERT INTO documents(org_id,id,title,branch_id,team_id,folder_id,article)
        VALUES(:org,:doc,:title,:branch_id,:team_id,:folder_id,true)"""),
        {
            "org": rights.org,
            "doc": doc,
            "title": draft.title,
            "branch_id": draft.branch_id,
            "team_id": draft.team_id,
            "folder_id": draft.folder_id,
        },
    )
    submitted = library.insert_version(
        db,
        rights,
        doc,
        1,
        "md",
        raw,
        digest,
        None,
        article_layout=blocks.model_dump_json(),
    )
    seal_version(db, rights.org, doc, number, seal)
    return submitted


def seal_version(
    db: Session, org: UUID, doc: UUID, number: int, seal: bytes | None
) -> None:
    if seal:
        db.execute(
            text(
                "UPDATE versions SET attachment_hash=:seal WHERE org_id=:org AND document_id=:doc AND number=:number RETURNING number"
            ),
            {"org": org, "doc": doc, "number": number, "seal": seal},
        ).scalar_one()
