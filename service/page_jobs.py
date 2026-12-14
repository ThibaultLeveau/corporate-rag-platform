"""Fenced PDF and image checkpoints and bounded coverage summaries. No texts in the report."""

import hashlib
from uuid import UUID

from pydantic import BaseModel, Field, TypeAdapter, ValidationError
from sqlalchemy import text
from sqlalchemy.orm import Session

from service import checkpoints, diagnostics, originals, parsers
from service import schemas as s
from service.blocks import (
    IMAGE_TYPES,
    OFFICE_IMAGES,
    PAGED_FORMATS,
    CaptureSettings,
    Chunk,
    ExtractedPage,
    LayerWarning,
    OcrLanguage,
    PageStatus,
    Region,
)
from service.checkpoints import Job
from service.errors import Problem
from service.visibility import Visibility

PAGE = TypeAdapter(ExtractedPage)
PAGES_PER_TURN = 12
TURN_SECONDS = 20
MAX_BYTES = 4 * 1024**2


def parse_page(
    raw: originals.Original, policy: CaptureSettings, number: int, used: int
) -> ExtractedPage:
    return parsers.run("pdf", raw, policy, PAGE, "page", str(number), str(used))


def parse_image(
    fmt: str, raw: originals.Original, policy: CaptureSettings, number: int
) -> ExtractedPage:
    if fmt not in IMAGE_TYPES:
        raise Problem("invalid_file", 422)
    return parsers.run(fmt, raw, policy, PAGE, "page", str(number))


def parse_office(
    fmt: str, raw: originals.Original, policy: CaptureSettings, number: int, used: int
) -> ExtractedPage:
    if fmt not in OFFICE_IMAGES:
        raise Problem("invalid_file", 422)
    return parsers.run(fmt, raw, policy, PAGE, "page", str(number), str(used))


def fingerprint(job: Job, policy: CaptureSettings) -> bytes:
    family = b"pdf-v1" if job.format == "pdf" else b"image-v1"
    if job.format in OFFICE_IMAGES:
        family = b"office-images-v1"
    return hashlib.sha256(family + checkpoints.profile(job, policy)).digest()


def checksum(key: bytes, number: int, data: bytes) -> bytes:
    return hashlib.sha256(key + number.to_bytes(2) + data).digest()


def restore(db: Session, job: Job, policy: CaptureSettings) -> dict[int, ExtractedPage]:
    key = fingerprint(job, policy)
    params = {**job.model_dump(), "profile": key}
    # Called after locking the current version. Never mix OCR settings or reuse
    # a failed page on manual retry. A pause preserves the complete report.
    db.execute(
        text("""DELETE FROM extraction_pages p USING versions v
        WHERE (p.org_id,p.document_id,p.version)=(v.org_id,v.document_id,v.number)
          AND v.org_id=:org AND v.document_id=:doc AND v.number=:number
          AND v.lease=:lease AND v.available>clock_timestamp() AND v.state='indexing'
          AND (p.profile<>:profile OR p.payload IS NULL OR p.created<=clock_timestamp()-interval '24 hours')"""),
        params,
    )
    rows = db.execute(
        text("""UPDATE extraction_pages p SET reused=true FROM versions v
        WHERE (p.org_id,p.document_id,p.version)=(v.org_id,v.document_id,v.number)
          AND v.org_id=:org AND v.document_id=:doc AND v.number=:number
          AND v.lease=:lease AND v.available>clock_timestamp() AND v.state='indexing'
          AND p.profile=:profile AND p.created>clock_timestamp()-interval '24 hours'
        RETURNING p.number,p.total,p.status,p.checksum,p.payload"""),
        params,
    )
    result: dict[int, ExtractedPage] = {}
    for row in rows:
        if checksum(key, row.number, row.payload) != row.checksum:
            raise Problem("integrity_failed", 503)
        try:
            page = PAGE.validate_json(row.payload, strict=True)
        except ValidationError:
            raise Problem("integrity_failed", 503) from None
        if (page.number, page.total, page.status) != (
            row.number,
            row.total,
            row.status,
        ):
            raise Problem("integrity_failed", 503)
        result[row.number] = page
    if len({item.total for item in result.values()}) > 1:
        raise Problem("integrity_failed", 503)
    return result


def save(
    db: Session, job: Job, policy: CaptureSettings, page: ExtractedPage, elapsed: int
) -> None:
    key = fingerprint(job, policy)
    data = PAGE.dump_json(page)
    params = {
        **job.model_dump(),
        **measure(policy, page, elapsed),
        "profile": key,
        "payload": data,
        "checksum": checksum(key, page.number, data),
    }
    if not db.scalar(
        text("""SELECT coalesce(sum(octet_length(payload)),0)+:bytes<=:budget
        FROM extraction_pages WHERE org_id=:org AND document_id=:doc AND version=:number"""),
        {**params, "bytes": len(data), "budget": MAX_BYTES},
    ):
        raise Problem("parser_limit", 422)
    if not db.scalar(
        text("""INSERT INTO extraction_pages(org_id,document_id,version,number,total,status,layer_warning,
        scanned,languages,automatic_language,recognized_languages,reading_rotation,passages,characters,confidence_min,low_confidence,elapsed_ms,profile,payload,checksum)
        SELECT org_id,document_id,number,:page,:total,:status,:warning,:scanned,:languages,:automatic,CAST(:recognized AS text[]),:rotation,:passages,
            :characters,:confidence,:low,:elapsed,:profile,:payload,:checksum
        FROM versions WHERE org_id=:org AND document_id=:doc AND number=:number
          AND lease=:lease AND available>clock_timestamp() AND state='indexing'
        RETURNING version"""),
        params,
    ):
        raise Problem()


def measure(
    policy: CaptureSettings, page: ExtractedPage, elapsed: int
) -> dict[str, object]:
    metrics = diagnostics.measure(page.chunks, policy.threshold)
    angles = {
        chunk.location.rotation
        for chunk in page.chunks
        if isinstance(chunk.location, Region) and chunk.location.confidence is not None
    }
    return {
        "page": page.number,
        "total": page.total,
        "status": page.status,
        "warning": page.layer_warning,
        "scanned": page.scanned,
        "languages": policy.languages if page.scanned else None,
        "automatic": policy.automatic_language if page.scanned else None,
        "recognized": sorted(
            {
                chunk.location.ocr_languages or policy.languages
                for chunk in page.chunks
                if isinstance(chunk.location, Region)
                and chunk.location.confidence is not None
            }
        ),
        "rotation": next(iter(angles)) if len(angles) == 1 and page.scanned else None,
        "passages": metrics.passages,
        "characters": metrics.characters,
        "confidence": metrics.confidence_min,
        "low": metrics.below_threshold > 0,
        "elapsed": elapsed,
    }


def copy_report(db: Session, job: Job, source: int) -> None:
    # A restored transcription is a new revision. Copy its measurements,
    # never the old worker payload or authorization.
    db.execute(
        text("""INSERT INTO extraction_pages (org_id,document_id,version,number,total,status,
        layer_warning,scanned,languages,automatic_language,recognized_languages,reading_rotation,passages,characters,confidence_min,
        low_confidence,elapsed_ms,profile,reused)
        SELECT p.org_id,p.document_id,:number,p.number,p.total,p.status,p.layer_warning,p.scanned,
        p.languages,p.automatic_language,p.recognized_languages,p.reading_rotation,p.passages,p.characters,p.confidence_min,p.low_confidence,0,p.profile,true
        FROM extraction_pages p JOIN versions v ON (v.org_id,v.document_id,v.number)=(p.org_id,p.document_id,:number)
        WHERE p.org_id=:org AND p.document_id=:doc AND p.version=:source AND v.restored_from=:source
          AND v.lease=:lease AND v.available>clock_timestamp() ON CONFLICT DO NOTHING"""),
        {**job.model_dump(), "source": source},
    )


def verify_coverage(
    db: Session, job: Job, chunks: list[Chunk], excluded: list[int]
) -> None:
    if not chunks or any(chunk.page in excluded for chunk in chunks):
        raise Problem("integrity_failed", 503)
    row = db.execute(
        text("""SELECT count(*) AS measured,max(total) AS expected,
        coalesce(array_agg(number ORDER BY number) FILTER (WHERE status IN ('failed','unreadable','disabled')),'{}') AS missing
        FROM extraction_pages WHERE org_id=:org AND document_id=:doc AND version=:number"""),
        job.model_dump(),
    ).one()
    if row.missing != excluded or (excluded and row.measured != row.expected):
        raise Problem("integrity_failed", 503)


def pause(db: Session, job: Job) -> None:
    # Yield after durable progress. A voluntary pause is not a failed attempt.
    if not db.scalar(
        text("""UPDATE versions SET state='pending', attempts=attempts-1,
        available=clock_timestamp(),lease=NULL WHERE org_id=:org AND document_id=:doc AND number=:number
          AND lease=:lease AND state='indexing' AND available>clock_timestamp() RETURNING number"""),
        job.model_dump(),
    ):
        raise Problem()


class PageResult(BaseModel):
    number: int
    status: PageStatus
    layer_warning: LayerWarning | None
    scanned: bool
    languages: OcrLanguage | None
    automatic_language: bool | None
    recognized_languages: list[OcrLanguage]
    reading_rotation: float | None
    passages: int
    characters: int
    confidence_min: int | None
    low_confidence: bool
    elapsed_ms: int
    reused: bool


class Coverage(BaseModel):
    excluded_pages: s.ExcludedPages = Field(
        default_factory=list, exclude_if=lambda value: not value
    )
    total: int | None
    processed: int
    attention: int
    items: list[PageResult]


def report(
    db: Session, rights: Visibility, doc: UUID, version: int, offset: int, limit: int
) -> Coverage:
    if diagnostics.diagnose(db, rights, doc, version).format not in PAGED_FORMATS:
        raise Problem()
    result = (
        db.execute(
            text("""WITH summary AS (
        SELECT number,total,status,layer_warning,scanned,languages,automatic_language,recognized_languages,reading_rotation,passages,characters,confidence_min,low_confidence,elapsed_ms,reused
        FROM extraction_pages WHERE org_id=:org AND document_id=:doc AND version=:version
    ) SELECT max(total) AS total,count(*) AS processed,
       count(*) FILTER(WHERE layer_warning IS NOT NULL OR low_confidence OR status IN ('disabled','unreadable','failed')) AS attention,
       ARRAY(SELECT to_json(item) FROM (SELECT * FROM summary ORDER BY
          (layer_warning IS NOT NULL OR low_confidence OR status IN ('disabled','unreadable','failed')) DESC,number LIMIT :limit OFFSET :offset) item) AS items
     FROM summary"""),
            {
                "org": rights.org,
                "doc": doc,
                "version": version,
                "limit": limit,
                "offset": offset,
            },
        )
        .mappings()
        .one()
    )
    coverage = Coverage.model_validate(result)
    coverage.excluded_pages = diagnostics.diagnose(
        db, rights, doc, version
    ).excluded_pages
    return coverage
