"""One live selection for the import centre and its two download formats."""

import csv
from io import StringIO
from typing import Literal
from uuid import UUID

from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.orm import Session

from service import diagnostics, import_views, manifest, schemas
from service.errors import Problem
from service.visibility import Visibility

ReportView = Literal[
    "all",
    "receiving",
    "processing",
    "attention",
    "ready",
    "review",
    "failed",
    "skipped",
]
Outcome = Literal[
    "empty", "receiving", "processing", "review", "with_errors", "partial", "published"
]
Warning = Literal["low_confidence", "replacement_characters", "repetition"]

STATES: dict[ReportView, frozenset[manifest.ImportState]] = {
    "all": frozenset(),
    "receiving": frozenset({"waiting", "staged"}),
    "processing": frozenset({"pending", "indexing"}),
    "attention": frozenset({"failed", "rejected", "review"}),
    "ready": frozenset({"ready"}),
    "review": frozenset({"review"}),
    "failed": frozenset({"failed", "rejected"}),
    "skipped": frozenset({"skipped", "superseded"}),
}
ERRORS = frozenset(
    {
        "checksum_mismatch",
        "content_expired",
        "embedding_failed",
        "embedding_missing",
        "encrypted",
        "file_limit",
        "forbidden",
        "integrity_failed",
        "interrupted",
        "invalid_file",
        "no_text",
        "ocr_disabled",
        "ocr_failed",
        "ocr_missing",
        "parser_limit",
        "reindex_required",
        "too_large",
        "unsupported_format",
    }
)


class ReportItem(BaseModel):
    path: str
    size: int
    received_bytes: int
    state: manifest.ImportState
    version: int | None
    error: str | None
    phase: diagnostics.Phase | None
    elapsed_ms: int | None
    pages_with_text: int | None
    warnings: list[Warning]


class ImportReport(BaseModel):
    total: int
    size: int
    outcome: Outcome
    items: list[ReportItem]


class _Record(BaseModel):
    path: str
    size: int
    received_bytes: int
    state: manifest.ImportState
    version: int | None
    error: str | None
    phase: diagnostics.Phase | None
    timings: diagnostics.Durations | None
    quality: diagnostics.Quality | None

    def export(self) -> ReportItem:
        warnings: list[Warning] = []
        if self.quality:
            if self.quality.below_threshold:
                warnings.append("low_confidence")
            if self.quality.replacement_characters:
                warnings.append("replacement_characters")
            if self.quality.repeated_passages:
                warnings.append("repetition")
        times = self.timings.model_dump(exclude_none=True) if self.timings else {}
        try:
            path = manifest.Entry.relative(self.path)
        except ValueError:
            # Legacy single uploads may have an arbitrary title instead of a path.
            path = "document"
        return ReportItem(
            path=path,
            size=self.size,
            received_bytes=self.received_bytes,
            state=self.state,
            version=self.version,
            error=self.error
            if not self.error or self.error in ERRORS
            else "unavailable",
            phase=self.phase,
            elapsed_ms=sum(times.values()) if times else None,
            pages_with_text=self.quality.pages_with_text if self.quality else None,
            warnings=warnings,
        )


def outcome(items: list[ReportItem]) -> Outcome:
    states = {item.state for item in items}
    if not states:
        return "empty"
    if states & STATES["receiving"]:
        return "receiving"
    if states & STATES["processing"]:
        return "processing"
    if "review" in states:
        return "review"
    if states & STATES["failed"]:
        return "with_errors"
    return "published" if states == {"ready"} else "partial"


def report(
    db: Session,
    rights: Visibility,
    batch: UUID,
    view: ReportView,
    offset: int = 0,
    limit: int = 500,
) -> ImportReport:
    import_views.summary(db, rights, batch)
    # A manifest holds at most 500 entries. Read the minimal fields once so
    # totals and page always refer to the same snapshot, even during indexing.
    rows = (
        db.execute(
            text(
                import_views.VISIBLE_BATCHES
                + """
            SELECT i.path,i.size,i.received_bytes,i.state,i.version,i.error,v.phase,v.timings,v.quality
            FROM items i LEFT JOIN versions v ON
            (v.org_id,v.document_id,v.number)=(i.org_id,i.document_id,i.version)
            ORDER BY i.position"""
            ),
            {**rights.filter(db, schemas.Scope()), "batch": batch},
        )
        .mappings()
        .all()
    )
    if not rows:
        raise Problem()
    items = [
        _Record.model_validate(row).export()
        for row in rows
        if view == "all" or row["state"] in STATES[view]
    ]
    return ImportReport(
        total=len(items),
        size=sum(item.size for item in items),
        outcome=outcome(items),
        items=items[offset : offset + limit],
    )


def spreadsheet_path(path: str) -> str:
    # Preserve a benign first character even if spreadsheet software removes
    # quotes on re-save. Escape common cell boundaries in the only free text.
    for char in '%,;"\t\r\n':
        path = path.replace(char, f"%{ord(char):02X}")
    return "./" + path


def as_csv(data: ImportReport) -> bytes:
    stream = StringIO(newline="")
    writer = csv.writer(stream, quoting=csv.QUOTE_ALL)
    writer.writerow(
        (
            "path",
            "size",
            "received_bytes",
            "state",
            "version",
            "error",
            "phase",
            "elapsed_ms",
            "pages_with_text",
            "warnings",
        )
    )
    for item in data.items:
        writer.writerow(
            (
                spreadsheet_path(item.path),
                item.size,
                item.received_bytes,
                item.state,
                item.version,
                item.error,
                item.phase,
                item.elapsed_ms,
                item.pages_with_text,
                " ".join(item.warnings),
            )
        )
    return stream.getvalue().encode("utf-8-sig")
