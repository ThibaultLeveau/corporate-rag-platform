"""Contributor-only processing signals with no extracted text or job credentials."""

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.orm import Session

from service import schemas as s
from service.blocks import Cell, Chunk, FileType, Region, Slide
from service.errors import Problem
from service.visibility import EDITABLE, VISIBLE, Visibility

Phase = Literal["integrity", "extraction", "embedding", "publication"]
QueueFilter = Literal["all", "processing", "review", "failed", "ready", "delayed"]


class Quality(BaseModel):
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
    scans = [
        c.location
        for c in chunks
        if isinstance(c.location, Region) and c.location.confidence is not None
    ]
    scores = [r.confidence for r in scans if r.confidence is not None]
    return Quality(
        passages=len(chunks),
        characters=sum(len(c.body) for c in chunks),
        repeated_passages=len(chunks) - len({c.body for c in chunks}),
        replacement_characters=sum(c.body.count("\ufffd") for c in chunks),
        pages_with_text=len({c.page for c in chunks if c.page is not None}),
        slides_with_text=len(
            {c.location.number for c in chunks if isinstance(c.location, Slide)}
        ),
        cell_passages=sum(isinstance(c.location, Cell) for c in chunks),
        ocr_passages=len(scans),
        corrected=sum(r.corrected for r in scans),
        confidence_min=min(scores, default=None),
        threshold=threshold,
        below_threshold=sum(score < threshold for score in scores),
    )


class Durations(BaseModel):
    integrity: int | None = None
    extraction: int | None = None
    embedding: int | None = None
    publication: int | None = None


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


class Queue(BaseModel):
    total: int
    processing: int
    review: int
    failed: int
    ready: int
    delayed: int
    items: list[QueueEntry]


class Diagnostic(QueueEntry):
    latest: int
    published: int | None
    format: FileType
    error: str | None
    runs: int | None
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
ALLOWED = VISIBLE + " AND " + EDITABLE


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
        + """ FROM documents d JOIN versions v ON
          (v.org_id,v.document_id,v.number)=(d.org_id,d.id,d.latest)
        WHERE """
        + ALLOWED
        + """ AND strpos(lower(d.title),lower(:title))>0
    ), selection AS (
        SELECT * FROM eligible WHERE :view='all' OR state=:view
            OR (:view='processing' AND state IN ('pending','indexing'))
            OR (:view='delayed' AND delayed)
    ), page AS (
        SELECT * FROM selection ORDER BY delayed DESC,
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


def diagnose(db: Session, rights: Visibility, doc: UUID, version: int) -> Diagnostic:
    result = (
        db.execute(
            text(
                "SELECT "
                + FIELDS
                + """,
        d.latest,d.published,v.format,v.error,v.runs,v.timings AS timings_ms,
        v.quality,v.window_count,v.reused_count
        FROM documents d JOIN versions v ON
            (v.org_id,v.document_id)=(d.org_id,d.id)
        WHERE d.id=:doc AND v.number=:version AND v.number>=d.first_visible AND """
                + ALLOWED
            ),
            {**rights.filter(db, s.Scope()), "doc": doc, "version": version},
        )
        .mappings()
        .one_or_none()
    )
    if not result:
        raise Problem()
    return Diagnostic.model_validate(result)
