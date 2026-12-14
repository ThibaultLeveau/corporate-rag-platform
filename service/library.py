import base64
import hashlib
import os
from collections.abc import Iterator
from pathlib import Path
from uuid import UUID, uuid4

from sqlalchemy import text
from sqlalchemy.orm import Session

from service import embeddings, folders, identity, image_containers, originals, quotas
from service import schemas as s
from service.blocks import COMPOUND, COMPOUND_TYPES, IMAGE_TYPES, PACKAGES, FileType
from service.db import engine
from service.errors import Problem
from service.text_sources import BOMS
from service.visibility import VISIBLE, Visibility, visibility

FILES = Path(os.getenv("FILES_DIR", "/private-files"))
FIELDS = """d.id,d.title,d.article,d.branch_id,d.team_id,d.published,
    EXISTS(SELECT FROM versions pub WHERE (pub.org_id,pub.document_id,pub.number)=(d.org_id,d.id,d.published)
           AND pub.format IN ('docx','odt','rtf','doc','pages')) AS published_logical_parts,
    coalesce((SELECT pub.preview_only FROM versions pub
       WHERE (pub.org_id,pub.document_id,pub.number)=(d.org_id,d.id,d.published)),false) AS published_preview_only,
    coalesce((SELECT pub.excluded_pages FROM versions pub
       WHERE (pub.org_id,pub.document_id,pub.number)=(d.org_id,d.id,d.published)),'{}') AS published_excluded_pages,
    (SELECT f.id FROM folders f WHERE f.org_id=d.org_id AND f.id=d.folder_id AND NOT f.root) AS folder_id,
    (SELECT f.name FROM folders f WHERE f.org_id=d.org_id AND f.id=d.folder_id AND NOT f.root) AS folder_name,d.tags,d.archived,
 json_build_object('number',v.number,'created',v.created,'format',v.format,'size',v.size,
 'state',v.state,'error',v.error,'preview_only',v.preview_only,'excluded_pages',v.excluded_pages,'restored_from',CASE WHEN v.restored_from>=d.first_visible THEN v.restored_from END,
 'passage_count',v.passage_count,'reused_count',v.reused_count,'ocr_count',v.ocr_count,'corrected_count',v.corrected_count) AS latest"""
SOURCE = (
    """ FROM documents d JOIN versions v ON (v.org_id,v.document_id,v.number)=(d.org_id,d.id,d.latest)
 WHERE """
    + VISIBLE
)
# Use the full version key. The same file ID can also occur in a draft
# or in another publication after copying or restoring a revision.
ATTACHMENT = """(SELECT jsonb_build_object('id',a.id,'filename',a.filename,'downloadable',a.downloadable,
    'position',p.attachment_position) FROM article_attachments a
    WHERE p.attachment_id IS NOT NULL AND (a.org_id,a.document_id,a.version,a.id)=
    (p.org_id,p.document_id,p.version,p.attachment_id) AND a.state='ready')"""
PASSAGE = (
    """p.id,p.position+1 AS position,p.document_id,d.title,d.article,p.version,p.page,p.section,p.location,p.body,
    EXISTS(SELECT FROM versions pub WHERE (pub.org_id,pub.document_id,pub.number)=(p.org_id,p.document_id,p.version)
           AND pub.format IN ('docx','odt','rtf','doc','pages')) AS logical_parts,
    (SELECT pub.preview_only FROM versions pub WHERE (pub.org_id,pub.document_id,pub.number)=
        (p.org_id,p.document_id,p.version)) AS preview_only,
    (SELECT pub.excluded_pages FROM versions pub WHERE (pub.org_id,pub.document_id,pub.number)=
        (p.org_id,p.document_id,p.version)) AS excluded_pages,
    (SELECT jsonb_build_object('block_id',b.id,'attachment',"""
    + ATTACHMENT
    + """,
         'article_block_id',CASE WHEN p.article_index IS NOT NULL AND d.article THEN
            (SELECT v.article_layout->'blocks'->(p.article_index::integer)->>'id'
             FROM versions v WHERE (v.org_id,v.document_id,v.number)=(p.org_id,p.document_id,p.version)) END,
         'kind',b.kind,'method',b.method,'start',p.source_start,'end',p.source_end)
        FROM source_blocks b WHERE (b.org_id,b.document_id,b.version,b.id)=
        (p.org_id,p.document_id,p.version,p.block_id)) AS origin"""
)
ACTIVE_FROM = """ FROM documents d JOIN passages p ON
    (p.org_id,p.document_id,p.version)=(d.org_id,d.id,d.published)"""
ACTIVE = ACTIVE_FROM + " WHERE " + VISIBLE


def as_document(row: dict[str, object], rights: Visibility) -> s.Document:
    audience = s.Scope.model_validate({k: row[k] for k in ("branch_id", "team_id")})
    doc = s.Document.model_validate({**row, "editable": rights.can_edit(audience)})
    return doc.model_copy(update={"latest": version_for(doc, doc.latest)})


def version_for(doc: s.Document, version: s.Version) -> s.Version:
    if doc.editable:
        return version.model_copy(
            update={
                "retryable": version.number == doc.latest.number
                and s.can_retry(version.state, version.error)
            }
        )
    # Keep the V1 fields and state while hiding processing internals.
    return version.model_copy(
        update={
            "excluded_pages": version.excluded_pages
            if version.state == "ready"
            else [],
            **dict.fromkeys(
                (
                    "error",
                    "passage_count",
                    "reused_count",
                    "ocr_count",
                    "corrected_count",
                )
            ),
        }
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
    if data.startswith(image_containers.GIF_HEADERS):
        return "GIF"
    if image_containers.heif(data):
        return "HEIF"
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


def decode(upload: s.FilePayload) -> tuple[bytes, bytes]:
    try:
        data = base64.b64decode(upload.content, validate=True)
    except ValueError:
        raise Problem("invalid_file", 422) from None
    if len(data) > 8388608:
        raise Problem("too_large", 413)
    validate_signature(upload.format, data[:16], has_null=b"\0" in data)
    digest = hashlib.sha256(data).digest()
    if upload.sha256 is not None and bytes.fromhex(upload.sha256) != digest:
        raise Problem("checksum_mismatch", 422)
    return data, digest


def validate_signature(fmt: FileType, header: bytes, *, has_null: bool) -> None:
    # Encrypted XLSB files have a compound envelope. The sandbox only
    # identifies that envelope and never indexes it as a legacy workbook.
    if fmt == "xlsb" and header.startswith(COMPOUND):
        return
    if (
        not header
        or (fmt == "pdf") != header.startswith(b"%PDF-")
        or (fmt in PACKAGES) != header.startswith(b"PK\x03\x04")
        or (fmt in COMPOUND_TYPES) != header.startswith(COMPOUND)
        or (fmt == "rtf") != header.startswith(b"{\\rtf")
        or IMAGE_TYPES.get(fmt) != image_signature(header)
        or (
            fmt not in IMAGE_TYPES
            and fmt not in PACKAGES
            and fmt not in COMPOUND_TYPES
            and fmt not in ("pdf", "rtf")
            and has_null
            and not any(header.startswith(marker) for marker, _ in BOMS)
        )
    ):
        raise Problem("invalid_file", 422)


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
        return create_document(
            db,
            rights,
            data,
            data.title,
            data.format,
            raw,
            digest,
            preview_only=data.preview_only,
        )
    previous = document(db, rights, doc, edit=True)
    if previous.article:
        raise Problem("article_required", 409)
    raw, digest = decode(data)
    return append_version(
        db, rights, previous, data.format, raw, digest, preview_only=data.preview_only
    )


def create_document(
    db: Session,
    rights: Visibility,
    target: s.Destination,
    title: str,
    fmt: FileType,
    raw: originals.Original,
    digest: bytes,
    *,
    preview_only: bool,
) -> s.Document:
    folders.destination(db, rights, target, target.folder_id)
    doc = uuid4()
    db.execute(
        text("""INSERT INTO documents(org_id,id,title,branch_id,team_id,folder_id)
                VALUES (:org,:doc,:title,:branch_id,:team_id,:folder)"""),
        {
            "org": rights.org,
            "doc": doc,
            "title": title,
            "branch_id": target.branch_id,
            "team_id": target.team_id,
            "folder": target.folder_id,
        },
    )
    return insert_version(
        db, rights, doc, 1, fmt, raw, digest, None, preview_only=preview_only
    )


def append_version(
    db: Session,
    rights: Visibility,
    previous: s.Document,
    fmt: FileType,
    raw: originals.Original,
    digest: bytes,
    *,
    restored_from: int | None = None,
    preview_only: bool = False,
    article_layout: str | None = None,
) -> s.Document:
    doc = previous.id
    number = previous.latest.number + 1
    db.execute(
        text("""UPDATE documents SET latest=:number,updated=now()
                         WHERE org_id=:org AND id=:doc"""),
        {"org": rights.org, "doc": doc, "number": number},
    )
    # Retire an unfinished private key once. A later document deletion
    # will enqueue only the replacement key, never collide with this purge.
    db.execute(
        text("""INSERT INTO file_purges(storage)
                SELECT storage FROM versions WHERE org_id=:org AND document_id=:doc
                AND state<>'ready' AND error IS DISTINCT FROM 'presentation_review' AND error IS DISTINCT FROM 'document_review' AND disk_original"""),
        {"org": rights.org, "doc": doc},
    )
    # Superseded, unfinished versions must not be retried by an expired lease.
    db.execute(
        text("""UPDATE versions SET state='failed',error='superseded',lease=NULL,pending=NULL,working_copy=NULL,reviewer=NULL,article_layout=NULL,excluded_pages='{}',
                    storage=CASE WHEN disk_original THEN gen_random_uuid() ELSE storage END,disk_original=false
                    WHERE org_id=:org AND document_id=:doc AND state<>'ready' AND error IS DISTINCT FROM 'presentation_review' AND error IS DISTINCT FROM 'document_review'"""),
        {"org": rights.org, "doc": doc},
    )
    return insert_version(
        db,
        rights,
        doc,
        number,
        fmt,
        raw,
        digest,
        restored_from,
        # Replacing or restoring through an old client must never silently
        # share bytes after a restricted release or a pending restriction.
        preview_only=preview_only
        or previous.latest.preview_only
        or previous.published_preview_only,
        article_layout=article_layout,
    )


def insert_version(
    db: Session,
    rights: Visibility,
    doc: UUID,
    number: int,
    fmt: FileType,
    raw: originals.Original,
    digest: bytes,
    restored_from: int | None,
    *,
    preview_only: bool = False,
    article_layout: str | None = None,
) -> s.Document:
    check_index(db, rights.org)
    external = isinstance(raw, originals.Stored)
    size = raw.size if isinstance(raw, originals.Stored) else len(raw)
    transfer = (
        raw.key if isinstance(raw, originals.Stored) and restored_from is None else None
    )
    quotas.reserve(db, rights.org, [size], transfer=transfer)
    db.execute(
        text("""INSERT INTO versions(org_id,document_id,number,author,format,size,pending,sha256,restored_from,storage,disk_original,article_layout,preview_only)
            VALUES (:org,:doc,:number,:author,:format,:size,:raw,:digest,:restored_from,:storage,:external,CAST(:layout AS jsonb),:preview)"""),
        {
            "org": rights.org,
            "doc": doc,
            "number": number,
            "author": rights.user,
            "format": fmt,
            "restored_from": restored_from,
            "size": size,
            "raw": None if external else raw,
            "storage": transfer or uuid4(),
            "external": transfer is not None,
            "layout": article_layout,
            "preview": preview_only,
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
    if not previous.latest.retryable:
        raise Problem("new_original_required", 409)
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


def original(
    db: Session, rights: Visibility, doc: UUID, number: int
) -> tuple[str, originals.Stored, list[int]]:
    item = document(db, rights, doc)
    if item.published != number or item.published_preview_only:
        raise Problem()
    row = db.execute(
        text("""SELECT storage,format,size,sha256 FROM versions WHERE
        org_id=:org AND document_id=:doc AND number=:number AND state='ready'"""),
        {"org": rights.org, "doc": doc, "number": number},
    ).one()
    return (
        f"{item.title}.{row.format}",
        originals.Stored(FILES / str(row.storage), row.size, row.sha256),
        item.published_excluded_pages,
    )


def stream(
    db: Session,
    actor: identity.Actor,
    org: UUID,
    doc: UUID,
    version: int,
    *,
    original_file: bool = True,
) -> tuple[str, int, Iterator[bytes], list[int]]:
    name, source, excluded = original(
        db, visibility(db, org, actor, lock=True), doc, version
    )
    hashes = source.check()
    filename = name
    size = source.size
    payload = source.blocks(hashes)
    stem, _, extension = name.rpartition(".")
    if not original_file and not s.legacy_format(extension):
        # The four-format client gets exactly the published passages. Never
        # fall back to the binary if there is no authorized representation.
        rows = db.scalars(
            text("""SELECT p.body FROM passages p JOIN documents d
                ON (d.org_id,d.id,d.published)=(p.org_id,p.document_id,p.version)
                WHERE p.org_id=:org AND p.document_id=:doc AND p.version=:version
                ORDER BY p.position"""),
            {"org": org, "doc": doc, "version": version},
        )
        content = "\n\n".join(rows).encode("utf-8")
        if not content:
            raise Problem("integrity_failed", 503)
        filename = stem + ".txt"
        size = len(content)
        payload = iter([content])

    def authorize(session: Session) -> None:
        current = original(
            session, visibility(session, org, actor, lock=True), doc, version
        )
        if current != (name, source, excluded):
            raise Problem()

    # Integrity checks may cross a deadline. Refuse before disclosing the
    # name or size in HTTP headers, then check every block independently.
    authorize(db)

    def chunks() -> Iterator[bytes]:
        for block in payload:
            # Release the lock before a slow client can stall a revocation.
            with Session(engine) as session, session.begin():
                authorize(session)
            yield block

    return filename, size, chunks(), excluded


def download(
    db: Session, rights: Visibility, doc: UUID, number: int
) -> tuple[str, bytes]:
    name, source, _ = original(db, rights, doc, number)
    raw = originals.read(source.path, source.size, source.digest)
    if document(db, rights, doc).published != number:
        raise Problem()
    return name, raw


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
