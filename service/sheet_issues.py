"""Report unreadable visible cells separately from searchable content."""

from collections.abc import Iterator
from dataclasses import dataclass, field

from service.blocks import (
    ISSUE_SAMPLES,
    AttachmentChunk,
    CellIssue,
    CellIssueKind,
    CellIssues,
    Chunk,
)
from service.segments import MAX_ROW, clean, column_name


@dataclass
class SheetIssues:
    missing: int = 0
    errors: int = 0
    samples: list[CellIssue] = field(default_factory=list)

    def record(
        self,
        sheet: str,
        row: int,
        columns: dict[int, CellIssueKind],
        *,
        repeats: int = 1,
        table: str | None = None,
        slide: int | None = None,
        block: int | None = None,
    ) -> None:
        if not columns:
            return
        if row < 1 or row + repeats - 1 > MAX_ROW:
            raise ValueError("parser_limit")
        # ODS can repeat one sparse row a million times. Count the range
        # arithmetically and visit at most the remaining sample positions.
        missing = sum(item == "missing" for item in columns.values())
        self.missing += repeats * missing
        self.errors += repeats * (len(columns) - missing)
        for number in range(row, row + repeats):
            for column, reason in columns.items():
                if len(self.samples) == ISSUE_SAMPLES:
                    return
                self.samples.append(
                    CellIssue(
                        sheet=clean(sheet),
                        table=table,
                        slide=slide,
                        block=block,
                        address=column_name(column) + str(number),
                        reason=reason,
                    )
                )

    def extract(self, chunks: Iterator[Chunk]) -> Iterator[Chunk]:
        # Keep a single chunk in hand until all sheets have been read. This
        # transports the report through the normal sealed extraction checkpoint
        # without an extra passage, a synthetic cell or any embedding payload.
        last = None
        for chunk in chunks:
            if last:
                yield last
            last = chunk
        if last is None:
            if self.samples:
                raise ValueError("unresolved_cells")
            return
        if self.samples:
            issues = CellIssues(
                missing=self.missing, errors=self.errors, samples=self.samples
            )
            last = last.model_copy(update={"cell_issues": issues})
        yield last


def combine(chunks: list[Chunk]) -> CellIssues | None:
    samples: list[CellIssue] = []
    missing = errors = 0
    for chunk in chunks:
        report = chunk.cell_issues
        if report is None:
            continue
        missing += report.missing
        errors += report.errors
        # An attachment identifier is trusted only when assigned by the worker.
        attachment = chunk.attachment_id if isinstance(chunk, AttachmentChunk) else None
        samples.extend(
            item.model_copy(update={"attachment_id": attachment})
            for item in report.samples[: ISSUE_SAMPLES - len(samples)]
        )
    return (
        CellIssues(missing=missing, errors=errors, samples=samples) if samples else None
    )
