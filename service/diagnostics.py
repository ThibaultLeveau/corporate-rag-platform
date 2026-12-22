"""Contributor-only processing signals with no extracted text or job credentials."""

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.orm import Session

from service import article_assets, directory
from service import schemas as s
from service.blocks import (
    OFFICE_IMAGES,
    PAGED_FORMATS,
    Cell,
    CellIssues,
    Chunk,
    FileType,
    Region,
    Slide,
)
from service.errors import Problem
from service.sheet_issues import combine
from service.visibility import EDITABLE, VISIBLE, Visibility

Phase = Literal["integrity", "extraction", "embedding", "publication"]
QueueFilter = Literal["all", "processing", "review", "failed", "ready", "delayed"]


class Quality(BaseModel):
    cell_issues: CellIssues | None = Field(
        default=None,
        exclude_if=lambda value: value is None,
        description="Unavailable visible cells and up to 20 addresses. No expressions or error text.",
    )
    passages: int
    characters: int
    repeated_passages: int
    replacement_characters: int
    pages_with_text: int
    slides_with_text: int
    cell_passages: int
    ocr_passages: int
    corrected: int
    confidence_min: int | None
    threshold: int
    below_threshold: int


def measure(chunks: list[Chunk], threshold: int) -> Quality:
    scores = [
        min(
            [c.location.confidence, *(value.confidence for value in c.uncertain_values)]
        )
        for c in chunks
        if isinstance(c.location, Region) and c.location.confidence is not None
    ]
    return Quality(
        cell_issues=combine(chunks),
        passages=len(chunks),
        characters=sum(len(c.body) for c in chunks),
        repeated_passages=len(chunks) - len({c.body for c in chunks}),
        replacement_characters=sum(c.body.count("\ufffd") for c in chunks),
        pages_with_text=len({c.page for c in chunks if c.page is not None}),
        slides_with_text=len(
            {c.location.number for c in chunks if isinstance(c.location, Slide)}
            | {
                c.location.slide
                for c in chunks
                if isinstance(c.location, (Cell, Region))
                and c.location.slide is not None
            }
        ),
        cell_passages=sum(
            isinstance(c.location, Cell)
            or (isinstance(c.location, Region) and c.location.grid is not None)
            for c in chunks
        ),
        ocr_passages=len(scores),
        corrected=sum(
            c.location.corrected
            for c in chunks
            if isinstance(c.location, Region) and c.location.confidence is not None
        ),
        confidence_min=min(scores, default=None),
        threshold=threshold,
        below_threshold=sum(score < threshold for score in scores),
    )


class Durations(BaseModel):
    integrity: int | None = None
    extraction: int | None = None
    embedding: int | None = None
    publication: int | None = None


Warning = Literal[
    "low_confidence", "replacement_characters", "repetition", "cell_issues"
]


class Progress(BaseModel):
    phase: Phase | None
    elapsed_ms: int | None
    pages_with_text: int | None
    warnings: list[Warning]


def progress(
    phase: Phase | None, timings: Durations | None, quality: Quality | None
) -> Progress:
    times = timings.model_dump(exclude_none=True) if timings else {}
    result = Progress(
        phase=phase,
        elapsed_ms=sum(times.values()) if times else None,
        pages_with_text=quality.pages_with_text if quality else None,
        warnings=[],
    )
    if quality:
        if quality.cell_issues:
            result.warnings.append("cell_issues")
        if quality.below_threshold:
            result.warnings.append("low_confidence")
        if quality.replacement_characters:
            result.warnings.append("replacement_characters")
        if quality.repeated_passages:
            result.warnings.append("repetition")
    return result


class QueueEntry(BaseModel):
    document_id: UUID
    title: str
    article: bool
    branch_id: UUID | None
    team_id: UUID | None
    number: int
    created: datetime
    state: s.Stage
    phase: Phase | None
    delayed: bool


class FormatMetrics(BaseModel):
    """Latest matching versions before pagination. Unknown measurements stay null."""

    format: FileType | Literal["article"]
    versions: int
    failed: int
    source_bytes: int
    runs: int | None
    measured_waits: int
    wait_ms: int | None = Field(
        description="Sum of known last-claim delays since eligibility."
    )
    processing_ms: int | None = Field(
        description="Recorded stage durations, excluding human review."
    )
    peak_rss_bytes: int | None = Field(
        description="Largest observed single reader or OCR child peak."
    )
    passages: int | None
    input_bytes: int | None
    tokens: int | None = Field(
        description="Input tokens of completed new embedding batches. Null if incomplete."
    )
    token_gaps: int = Field(
        description="Versions with sent inputs lacking a complete token count."
    )


class Queue(BaseModel):
    by_format: list[FormatMetrics]
    total: int
    processing: int
    review: int
    failed: int
    ready: int
    delayed: int
    items: list[QueueEntry]


class EmbeddingProgress(BaseModel):
    planned: int
    completed: int = 0
    resumed: int = 0
    saved: int = 0
    input_bytes: int = 0
    tokens: int | None


class Activation(BaseModel):
    at: datetime = Field(
        description="When this edition became readable, independent of receipt time."
    )
    publisher: str | None = Field(
        description="Current name of the approving contributor or submitter when still authorized in the original audience."
    )


class Diagnostic(QueueEntry):
    activation: Activation | None = Field(
        default=None,
        exclude_if=lambda value: value is None,
        description="Only available for editions published since migration 0089.",
    )
    cell_issue_files: dict[UUID, str] = Field(
        default_factory=dict,
        exclude_if=lambda value: not value,
        description="Names of sampled attachments in this version, by UUID.",
    )
    recovery: s.ReadingRecovery | None = None
    can_open_review: bool
    excluded_pages: s.ExcludedPages
    has_corrections: bool
    has_blocks: bool
    embedding: EmbeddingProgress | None
    extraction_saved: bool
    extraction_reused: bool
    retryable: bool = False
    latest: int
    published: int | None
    format: FileType
    error: str | None
    runs: int | None
    processing_id: UUID | None = Field(
        description="Last attempt's log identifier. Confers no access."
    )
    wait_ms: int | None = Field(
        description="Time from eligibility to the most recent claim, excluding backoff."
    )
    peak_rss_bytes: int | None = Field(
        description="Maximum observed parser or OCR process RSS for this version."
    )
    timings_ms: Durations
    quality: Quality | None
    window_count: int | None
    reused_count: int | None


# A worker leases an indexing job for three minutes. A pending job can also
# wait deliberately for a retry, so count lag from eligibility, not receipt.
FIELDS = """d.id AS document_id,d.title,d.article,d.branch_id,d.team_id,
    v.number,v.created,v.state,v.phase,
    ((v.state='indexing' AND v.available<=clock_timestamp()) OR
     (v.state='pending' AND v.available<=clock_timestamp()-interval '3 minutes')) AS delayed"""
ALLOWED = VISIBLE + " AND " + EDITABLE + " AND d.sn_connection IS NULL"


def queue(
    db: Session,
    rights: Visibility,
    scope: s.Selection,
    title: str,
    view: QueueFilter,
    offset: int,
    limit: int,
) -> Queue:
    # Aggregate and paginate the exact same snapshot, including deadlines.
    query = (
        """WITH eligible AS MATERIALIZED (
        SELECT """
        + FIELDS
        + """,CASE WHEN d.article THEN 'article' ELSE v.format END AS format,
        v.size,v.runs,v.wait_ms,v.peak_rss_bytes,
        (v.quality->>'passages')::integer AS passages,
        (v.embedding_progress->>'input_bytes')::bigint AS input_bytes,
        (v.embedding_progress->>'tokens')::bigint AS tokens,
        CASE WHEN v.timings<>'{}' THEN
          coalesce((v.timings->>'integrity')::bigint,0)+coalesce((v.timings->>'extraction')::bigint,0)+
          coalesce((v.timings->>'embedding')::bigint,0)+coalesce((v.timings->>'publication')::bigint,0)
        END AS completed_ms
        FROM documents d JOIN versions v ON
          (v.org_id,v.document_id,v.number)=(d.org_id,d.id,d.latest)
        WHERE """
        + ALLOWED
        + """ AND strpos(lower(d.title),lower(:title))>0
    ), selection AS (
        SELECT * FROM eligible WHERE :view='all' OR state=:view
            OR (:view='processing' AND state IN ('pending','indexing'))
            OR (:view='delayed' AND delayed)
    ), statistics AS (
        SELECT format,count(*) AS versions,count(*) FILTER(WHERE state='failed') AS failed,
          sum(size) AS source_bytes,sum(runs) AS runs,count(wait_ms) AS measured_waits,
          sum(wait_ms) AS wait_ms,sum(completed_ms) AS processing_ms,max(peak_rss_bytes) AS peak_rss_bytes,
          sum(passages) AS passages,sum(input_bytes) AS input_bytes,
          CASE WHEN NOT bool_or(input_bytes>0 AND tokens IS NULL) THEN sum(tokens) END AS tokens,
          count(*) FILTER(WHERE input_bytes>0 AND tokens IS NULL) AS token_gaps
        FROM selection GROUP BY format
    ), page AS (
        SELECT document_id,title,article,branch_id,team_id,number,created,state,phase,delayed
        FROM selection ORDER BY delayed DESC,
        CASE state WHEN 'failed' THEN 0 WHEN 'review' THEN 1 WHEN 'indexing' THEN 2
             WHEN 'pending' THEN 3 ELSE 4 END, created DESC, document_id
        LIMIT :limit OFFSET :offset
    )
    SELECT (SELECT count(*) FROM selection) AS total,
      count(*) FILTER(WHERE state IN ('pending','indexing')) AS processing,
      count(*) FILTER(WHERE state='review') AS review,
      count(*) FILTER(WHERE state='failed') AS failed,
      count(*) FILTER(WHERE state='ready') AS ready,
      count(*) FILTER(WHERE delayed) AS delayed,
      COALESCE((SELECT json_agg(statistics ORDER BY format) FROM statistics),'[]'::json) AS by_format,
      COALESCE((SELECT json_agg(page) FROM page),'[]'::json) AS items
      FROM eligible"""
    )
    result = (
        db.execute(
            text(query),
            {
                **rights.filter(db, scope),
                "title": title,
                "offset": offset,
                "limit": limit,
                "view": view,
            },
        )
        .mappings()
        .one()
    )
    return Queue.model_validate(result)


def recovery(
    db: Session, org: UUID, doc: UUID, version: int
) -> s.ReadingRecovery | None:
    # Blank pages require no action. Never offer an incomplete report, a
    # refused file or a draft that already contains text as an empty draft.
    row = (
        db.execute(
            text("""SELECT v.revision + (v.state='failed')::int AS revision,
            max(p.total) AS physical_pages,
            array_agg(p.number ORDER BY p.number) FILTER (WHERE p.status<>'blank') AS pages
        FROM versions v JOIN documents d ON (d.org_id,d.id,d.latest)=(v.org_id,v.document_id,v.number)
        JOIN extraction_pages p ON (p.org_id,p.document_id,p.version)=(v.org_id,v.document_id,v.number)
        WHERE v.org_id=:org AND v.document_id=:doc AND v.number=:version AND
            (v.pending IS NOT NULL OR v.disk_original) AND v.reviewer IS NULL AND
            ((v.state='failed' AND v.error IN ('ocr_disabled','ocr_failed','ocr_missing')
                AND v.working_copy IS NULL)
             OR (v.state='review' AND v.working_copy='[]'))
        GROUP BY v.revision,v.state HAVING count(*)=min(p.total) AND min(p.total)=max(p.total)
            AND bool_or(p.status<>'blank') AND bool_and(p.status IN ('blank','disabled','failed','unreadable'))"""),
            {"org": org, "doc": doc, "version": version},
        )
        .mappings()
        .one_or_none()
    )
    return s.ReadingRecovery.model_validate(row) if row else None


def publisher_name(
    db: Session, org: UUID, person: UUID | None, audience: s.Scope
) -> str | None:
    if person is None:
        return None
    # A decision is not a permanent directory grant. Suspension and loss of
    # publication rights also hide a former contributor's current name.
    try:
        access = directory.access(db, org, person)
    except Problem:
        return None
    if not Visibility(org, person, access).can_edit(audience):
        return None
    name = db.scalar(
        text("SELECT name FROM users WHERE id=:person"), {"person": person}
    )
    return name if isinstance(name, str) else None


def diagnose(db: Session, rights: Visibility, doc: UUID, version: int) -> Diagnostic:
    result = (
        db.execute(
            text(
                "SELECT "
                + FIELDS
                + """,
        d.latest,d.published,v.excluded_pages,v.format,v.error,v.runs,v.timings AS timings_ms,
        v.processing_id,v.wait_ms,v.peak_rss_bytes,
        v.embedding_progress || jsonb_build_object('saved',(SELECT coalesce(sum(b.entries),0)
            FROM embedding_batches b WHERE (b.org_id,b.document_id,b.version)=(v.org_id,v.document_id,v.number)
            AND b.created>clock_timestamp()-interval '24 hours')) AS embedding,
        v.state='ready' AND EXISTS(SELECT FROM source_blocks b WHERE (b.org_id,b.document_id,b.version)=
            (v.org_id,v.document_id,v.number)) AS has_blocks,
        EXISTS(SELECT FROM ocr_corrections c WHERE (c.org_id,c.document_id,c.version,c.digest,c.audience)=
            (v.org_id,v.document_id,v.number,v.sha256,d.audience)
            AND (v.state='ready' OR (d.latest=v.number AND v.state='review'))) AS has_corrections,
        COALESCE(d.latest=v.number AND d.published=v.number AND v.state='ready' AND
            v.format=ANY(CAST(:visual_formats AS text[])) AND v.passage_count>0 AND
            (SELECT count(*)=min(p.total) AND min(p.total)=max(p.total)
             AND (NOT v.format=ANY(CAST(:office AS text[])) OR bool_or(p.scanned OR p.status='disabled')) FROM extraction_pages p
             WHERE (p.org_id,p.document_id,p.version)=(v.org_id,v.document_id,v.number)),false) AS can_open_review,
        v.extraction_reused,EXISTS(SELECT FROM extraction_checkpoints c
            WHERE (c.org_id,c.document_id,c.version)=(v.org_id,v.document_id,v.number)
            AND c.created>clock_timestamp()-interval '24 hours') AS extraction_saved,
        v.quality,v.window_count,v.reused_count,r.activated_at,
        CASE WHEN r.audience=d.audience THEN r.publisher END AS publisher
        FROM documents d JOIN versions v ON
            (v.org_id,v.document_id)=(d.org_id,d.id)
        LEFT JOIN publication_records r ON
            (r.org_id,r.document_id,r.version)=(v.org_id,v.document_id,v.number)
        WHERE d.id=:doc AND v.number=:version AND v.number>=d.first_visible AND """
                + ALLOWED
            ),
            {
                **rights.filter(db, s.Scope()),
                "doc": doc,
                "version": version,
                "visual_formats": list(PAGED_FORMATS),
                "office": list(OFFICE_IMAGES),
            },
        )
        .mappings()
        .one_or_none()
    )
    if not result:
        raise Problem()
    value = Diagnostic.model_validate(result)
    if result["activated_at"] and value.state == "ready":
        value.activation = Activation(
            at=result["activated_at"],
            publisher=publisher_name(
                db,
                rights.org,
                result["publisher"],
                s.Scope(branch_id=value.branch_id, team_id=value.team_id),
            ),
        )
    if value.quality and value.quality.cell_issues:
        references = {
            sample.attachment_id
            for sample in value.quality.cell_issues.samples
            if sample.attachment_id is not None
        }
        if references:
            value.cell_issue_files = {
                file.id: file.filename
                for file in article_assets.published(db, rights.org, doc, version)
                if file.id in references
            }
    if value.state == "failed" and value.format in PAGED_FORMATS:
        value.recovery = recovery(db, rights.org, doc, version)
    value.retryable = value.number == value.latest and s.can_retry(
        value.state, value.error
    )
    return value
