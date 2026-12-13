import base64
import hashlib
import os
from pathlib import Path
from uuid import UUID, uuid4

from sqlalchemy import text
from sqlalchemy.orm import Session

from service import embeddings, folders, originals, quotas
from service import schemas as s
from service.blocks import COMPOUND, COMPOUND_TYPES, IMAGE_TYPES, PACKAGES, FileType
from service.errors import Problem
from service.text_sources import BOMS
from service.visibility import VISIBLE, Visibility

FILES = Path(os.getenv("FILES_DIR", "/private-files"))
FIELDS = """d.id,d.title,d.article,d.branch_id,d.team_id,d.published,
    (SELECT f.id FROM folders f WHERE f.org_id=d.org_id AND f.id=d.folder_id AND NOT f.root) AS folder_id,
    (SELECT f.name FROM folders f WHERE f.org_id=d.org_id AND f.id=d.folder_id AND NOT f.root) AS folder_name,d.tags,d.archived,
 json_build_object('number',v.number,'created',v.created,'format',v.format,'size',v.size,
 'state',v.state,'error',v.error,'restored_from',CASE WHEN v.restored_from>=d.first_visible THEN v.restored_from END,
 'passage_count',v.passage_count,'reused_count',v.reused_count,'ocr_count',v.ocr_count,'corrected_count',v.corrected_count) AS latest"""
SOURCE = (
    """ FROM documents d JOIN versions v ON (v.org_id,v.document_id,v.number)=(d.org_id,d.id,d.latest)
 WHERE """
    + VISIBLE
)
PASSAGE = """p.id,p.position+1 AS position,p.document_id,d.title,d.article,p.version,p.page,p.section,p.location,p.body"""
ACTIVE_FROM = """ FROM documents d JOIN passages p ON
    (p.org_id,p.document_id,p.version)=(d.org_id,d.id,d.published)"""
ACTIVE = ACTIVE_FROM + " WHERE " + VISIBLE


def as_document(row: dict[str, object], rights: Visibility) -> s.Document:
    audience = s.Scope.model_validate({k: row[k] for k in ("branch_id", "team_id")})
    return s.Document.model_validate({**row, "editable": rights.can_edit(audience)})


def documents(
    db: Session,
    rights: Visibility,
    scope: s.Selection,
    title: str,
    state: s.Stage | None,
    offset: int,
    limit: int,
    *,
    published_only: bool = False,
    common_only: bool = False,
    archived: bool = False,
    tag: str | None = None,
) -> s.Library:
    params = {
        **rights.filter(db, scope, archived=archived, common_only=common_only),
        "tag": tag.lower() if tag else None,
        "published_only": published_only,
        "query": title,
        "state": state,
        "offset": offset,
        "limit": limit,
    }
    source = (
        SOURCE
        + """ AND (NOT :published_only OR d.published IS NOT NULL)
                AND (CAST(:tag AS text) IS NULL OR d.tags @> ARRAY[CAST(:tag AS text)])
                AND strpos(lower(d.title),lower(:query))>0
                AND (CAST(:state AS text) IS NULL OR v.state=:state)"""
    )
    total = db.scalar(text("SELECT count(*)" + source), params)
    rows = db.execute(
        text(
            "SELECT "
            + FIELDS
            + source
            + " ORDER BY d.updated DESC,d.title,d.id LIMIT :limit OFFSET :offset"
        ),
        params,
    ).mappings()
    return s.Library(
        items=[as_document(dict(row), rights) for row in rows], total=total
    )


def tags(
    db: Session, rights: Visibility, scope: s.Selection, offset: int, limit: int
) -> s.TagPage:
    params = {**rights.filter(db, scope), "offset": offset, "limit": limit}
    labels = "SELECT DISTINCT unnest(d.tags) AS tag FROM documents d WHERE " + VISIBLE
    total = db.scalar(text("SELECT count(*) FROM (" + labels + ") AS labels"), params)
    items = list(
        db.scalars(text(labels + " ORDER BY tag LIMIT :limit OFFSET :offset"), params)
    )
    return s.TagPage(total=total, items=items)


def document(
    db: Session, rights: Visibility, doc: UUID, *, edit: bool = False
) -> s.Document:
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
    result = as_document(dict(row), rights)
    if edit and not result.editable:
        raise Problem("forbidden", 403)
    return result


def image_signature(data: bytes) -> str | None:
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "PNG"
    if data.startswith(b"\xff\xd8\xff"):
        return "JPEG"
    if data.startswith((b"II*\x00", b"MM\x00*")):
        return "TIFF"
    if data.startswith(b"BM") and b"\0" in data[:16]:
        return "BMP"
    if data.startswith(b"RIFF") and data[8:12] == b"WEBP":
        return "WEBP"
    return None


def decode(upload: s.Upload) -> tuple[bytes, bytes]:
    try:
        data = base64.b64decode(upload.content, validate=True)
    except ValueError:
        raise Problem("invalid_file", 422) from None
    if len(data) > 8388608:
        raise Problem("too_large", 413)
    if (
        not data
        or (upload.format == "pdf") != data.startswith(b"%PDF-")
        or (upload.format in PACKAGES) != data.startswith(b"PK\x03\x04")
        or (upload.format in COMPOUND_TYPES) != data.startswith(COMPOUND)
        or (upload.format == "rtf") != data.startswith(b"{\\rtf")
        or IMAGE_TYPES.get(upload.format) != image_signature(data)
        or (
            upload.format not in IMAGE_TYPES
            and upload.format not in PACKAGES
            and upload.format not in COMPOUND_TYPES
            and upload.format not in ("pdf", "rtf")
            and b"\0" in data
            and not any(data.startswith(marker) for marker, _ in BOMS)
        )
    ):
        raise Problem("invalid_file", 422)
    digest = hashlib.sha256(data).digest()
    if upload.sha256 is not None and bytes.fromhex(upload.sha256) != digest:
        raise Problem("checksum_mismatch", 422)
    return data, digest


def check_index(db: Session, org: UUID) -> None:
    if db.scalar(
        text("SELECT 1 FROM embedding_jobs WHERE org_id=:org AND state<>'failed'"),
        {"org": org},
    ):
        raise Problem("index_busy", 409)
    embeddings.configured(db, org)


def enqueue(
    db: Session, rights: Visibility, data: s.Upload, doc: UUID | None = None
) -> s.Document:
    if doc is None:
        if not isinstance(data, s.Publication):
            raise Problem("invalid", 422)
        folders.destination(db, rights, data, data.folder_id)
        raw, digest = decode(data)
        doc = uuid4()
        db.execute(
            text("""INSERT INTO documents(org_id,id,title,branch_id,team_id,folder_id)
                     VALUES (:org,:doc,:title,:branch_id,:team_id,:folder)"""),
            {
                "org": rights.org,
                "doc": doc,
                "title": data.title,
                "branch_id": data.branch_id,
                "team_id": data.team_id,
                "folder": data.folder_id,
            },
        )
        return insert_version(db, rights, doc, 1, data.format, raw, digest, None)
    previous = document(db, rights, doc, edit=True)
    if previous.article:
        raise Problem("article_required", 409)
    raw, digest = decode(data)
    return append_version(db, rights, previous, data.format, raw, digest)


def append_version(
    db: Session,
    rights: Visibility,
    previous: s.Document,
    fmt: FileType,
    raw: bytes,
    digest: bytes,
    *,
    restored_from: int | None = None,
) -> s.Document:
    doc = previous.id
    number = previous.latest.number + 1
    db.execute(
        text("""UPDATE documents SET latest=:number,updated=now()
                         WHERE org_id=:org AND id=:doc"""),
        {"org": rights.org, "doc": doc, "number": number},
    )
    # Superseded, unfinished versions must not be retried by an expired lease.
    db.execute(
        text("""UPDATE versions SET state='failed',error='superseded',lease=NULL,pending=NULL,working_copy=NULL,reviewer=NULL
                    WHERE org_id=:org AND document_id=:doc AND state<>'ready'"""),
        {"org": rights.org, "doc": doc},
    )
    return insert_version(db, rights, doc, number, fmt, raw, digest, restored_from)


def insert_version(
    db: Session,
    rights: Visibility,
    doc: UUID,
    number: int,
    fmt: FileType,
    raw: bytes,
    digest: bytes,
    restored_from: int | None,
) -> s.Document:
    check_index(db, rights.org)
    quotas.reserve(db, rights.org, [len(raw)])
    db.execute(
        text("""INSERT INTO versions(org_id,document_id,number,author,format,size,pending,sha256,restored_from)
            VALUES (:org,:doc,:number,:author,:format,:size,:raw,:digest,:restored_from)"""),
        {
            "org": rights.org,
            "doc": doc,
            "number": number,
            "author": rights.user,
            "format": fmt,
            "restored_from": restored_from,
            "size": len(raw),
            "raw": raw,
            "digest": digest,
        },
    )
    return document(db, rights, doc)


def retry(
    db: Session, rights: Visibility, doc: UUID, *, expected_latest: int | None = None
) -> s.Document:
    previous = document(db, rights, doc, edit=True)
    if expected_latest is not None and previous.latest.number != expected_latest:
        raise Problem("version_conflict", 409)
    if previous.latest.state != "failed":
        raise Problem("not_failed", 409)
    if previous.latest.error == "integrity_failed":
        raise Problem("integrity_failed", 409)
    check_index(db, rights.org)
    db.execute(
        text("""UPDATE versions SET state=CASE WHEN working_copy IS NULL THEN 'pending' ELSE 'review' END,
                     attempts=0,error=NULL,reviewer=NULL,revision=revision+1,available=now(),author=:actor WHERE org_id=:org AND document_id=:doc AND number=:number"""),
        {
            "org": rights.org,
            "doc": doc,
            "number": previous.latest.number,
            "actor": rights.user,
        },
    )
    return document(db, rights, doc)


def download(
    db: Session, rights: Visibility, doc: UUID, number: int
) -> tuple[str, bytes]:
    item = document(db, rights, doc)
    if item.published != number:
        raise Problem()
    row = db.execute(
        text("""SELECT storage,format,size,sha256 FROM versions WHERE
        org_id=:org AND document_id=:doc AND number=:number AND state='ready'"""),
        {"org": rights.org, "doc": doc, "number": number},
    ).one()
    raw = originals.read(FILES / str(row.storage), row.size, row.sha256)
    if document(db, rights, doc).published != number:
        raise Problem()
    return f"{item.title}.{row.format}", raw


def passages(
    db: Session, rights: Visibility, doc: UUID, offset: int
) -> list[s.Passage]:
    document(db, rights, doc)
    rows = db.execute(
        text(
            "SELECT "
            + PASSAGE
            + ACTIVE
            + " AND d.id=:doc ORDER BY p.position LIMIT 20 OFFSET :offset"
        ),
        {**rights.filter(db, s.Scope()), "doc": doc, "offset": offset},
    )
    return [s.Passage.model_validate(row) for row in rows.mappings()]


def citation(db: Session, rights: Visibility, passage: UUID) -> s.Passage:
    row = (
        db.execute(
            text("SELECT " + PASSAGE + ACTIVE + " AND p.id=:id"),
            {**rights.filter(db, s.Scope()), "id": passage},
        )
        .mappings()
        .one_or_none()
    )
    if not row:
        raise Problem()
    return s.Passage.model_validate(row)
