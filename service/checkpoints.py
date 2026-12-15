"""Short-lived, version-bound parser output. Never used to answer queries directly."""

import hashlib
from uuid import UUID

from pydantic import BaseModel, ValidationError
from sqlalchemy import text
from sqlalchemy.orm import Session

from service import formats, review
from service.blocks import (
    IMAGE_TYPES,
    MAIL_FORMATS,
    PAGED_FORMATS,
    CaptureSettings,
    Chunk,
)
from service.errors import Problem
from service.segments import bounded


class Job(BaseModel):
    org: UUID
    doc: UUID
    number: int
    lease: UUID
    processing_id: UUID
    format: str
    storage: UUID
    author: UUID
    attempts: int
    size: int
    sha256: bytes


def profile(job: Job, policy: CaptureSettings) -> bytes:
    # Change the format revision whenever extraction semantics change.
    schema = b"extraction-v2\0"
    if job.format == "article":
        schema = b"article-anchors-v2\0"
    elif job.format in {"html", "htm", "xhtml", "epub"}:
        schema = b"static-web-chapters-v1\0"
    elif job.format in {"json", "jsonl", "yaml", "yml", "toml", "ini"}:
        schema = b"structured-values-v1\0"
    elif job.format in {"rst", "asciidoc", "adoc"}:
        schema = b"static-handbook-v1\0"
    elif job.format in formats.GRAMMARS:
        schema = b"static-source-v1\0"
    elif job.format == "log":
        schema = b"log-event-lines-v1\0"
    elif job.format == "md":
        schema = b"markdown-visible-v1\0"
    elif job.format == "txt":
        schema = b"plain-section-lines-v1\0"
    elif job.format in {"tex", "latex"}:
        schema = b"latex-sections-v1\0"
    elif job.format == "vsdx":
        schema = b"visio-visible-labels-v1\0"
    elif job.format == "drawio":
        schema = b"drawio-visible-labels-v1\0"
    elif job.format == "svg":
        schema = b"svg-visible-labels-v1\0"
    elif job.format in MAIL_FORMATS:
        schema = b"mail-parts-v1\0"
    elif job.format == "xml":
        schema = b"xml-elements-v1\0"
    elif job.format in {"dita", "ditamap"}:
        schema = b"dita-visible-blocks-v1\0"
    elif job.format == "pages":
        schema = b"pages-graph-v1\0"
    elif job.format == "doc":
        schema = b"word-binary-v1\0"
    elif job.format == "rtf":
        schema = b"visible-rtf-v1\0"
    elif job.format in {"docx", "odt"}:
        schema = b"word-illustrations-v1\0"
    elif job.format in {"pptx", "odp", "ppt", "key"}:
        schema = b"picture-slides-v1\0"
    elif job.format in {"xls", "xlsx", "xlsb", "numbers", "ods"}:
        schema = b"sheet-notices-v3\0"
    elif job.format in {"csv", "tsv"}:
        schema = b"sheet-headings-v2\0"
    elif job.format == "pdf":
        schema = b"pdf-scan-tables-v7\0"
    elif job.format in IMAGE_TYPES:
        schema = b"image-pages-v3\0"
    # A previous extractor could have accepted a partial language pack.
    if policy.enabled and job.format in PAGED_FORMATS | MAIL_FORMATS:
        schema += b"ocr-packs-v1\0"
    return hashlib.sha256(
        schema
        + job.org.bytes
        + job.doc.bytes
        + job.number.to_bytes(4)
        + job.sha256
        + job.format.encode()
        + b"\0"
        + policy.model_dump_json().encode()
    ).digest()


def save(db: Session, job: Job, policy: CaptureSettings, chunks: list[Chunk]) -> None:
    key = profile(job, policy)
    data = review.CHUNKS.dump_json(chunks)
    if len(data) > 4 * 1024**2:
        raise Problem("parser_limit", 422)
    # The phase transition has already closed the extraction timing under
    # the version lock. A stale claim must roll the entire transition back.
    if not db.scalar(
        text("""INSERT INTO extraction_checkpoints(org_id,document_id,version,profile,checksum,payload,elapsed_ms)
        SELECT org_id,document_id,number,:profile,:checksum,:data,(timings->>'extraction')::bigint
        FROM versions WHERE org_id=:org AND document_id=:doc AND number=:number
        AND lease=:lease AND available>clock_timestamp() AND state='indexing'
        ON CONFLICT(org_id,document_id,version) DO UPDATE SET profile=excluded.profile,
          checksum=excluded.checksum,payload=excluded.payload,elapsed_ms=excluded.elapsed_ms,created=clock_timestamp()
        RETURNING version"""),
        {
            **job.model_dump(),
            "profile": key,
            "data": data,
            "checksum": hashlib.sha256(key + data).digest(),
        },
    ):
        raise Problem()


def load(db: Session, job: Job, policy: CaptureSettings) -> list[Chunk] | None:
    key = profile(job, policy)
    row = db.execute(
        text("""SELECT c.payload,c.checksum,c.elapsed_ms FROM extraction_checkpoints c
        JOIN versions v ON (c.org_id,c.document_id,c.version)=(v.org_id,v.document_id,v.number)
        WHERE c.org_id=:org AND c.document_id=:doc AND c.version=:number AND c.profile=:profile
          AND v.lease=:lease AND v.available>clock_timestamp() AND c.created>clock_timestamp()-interval '24 hours'"""),
        {**job.model_dump(), "profile": key},
    ).one_or_none()
    if not row:
        return None
    if hashlib.sha256(key + row.payload).digest() != row.checksum:
        raise Problem("integrity_failed", 503)
    try:
        chunks = bounded(review.CHUNKS.validate_json(row.payload, strict=True))
    except (ValidationError, ValueError):
        raise Problem("integrity_failed", 503) from None
    if not db.scalar(
        text("""UPDATE versions SET extraction_reused=true,
        timings=timings||jsonb_build_object('extraction',CAST(:duration AS bigint))
        WHERE org_id=:org AND document_id=:doc AND number=:number AND lease=:lease
        AND available>clock_timestamp() AND state='indexing' RETURNING number"""),
        {**job.model_dump(), "duration": row.elapsed_ms},
    ):
        raise Problem()
    return chunks
