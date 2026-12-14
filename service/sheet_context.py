"""Paginate the visible cells of one cited row without opening the workbook."""

from uuid import UUID

from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.orm import Session

from service import library
from service.blocks import Cell
from service.errors import Problem
from service.visibility import Visibility


class CellSegment(BaseModel):
    passage_id: UUID
    cell: Cell
    segment: int = Field(ge=1, description="One-based segment within this cell.")
    segments: int = Field(ge=1)


class CitedRow(BaseModel):
    page: int | None = Field(
        default=None,
        ge=1,
        le=300,
        exclude_if=lambda value: value is None,
        description="One-based physical page of a PDF table.",
    )

    slide: int | None = Field(
        default=None, ge=1, le=300, exclude_if=lambda value: value is None
    )
    block: int | None = Field(
        default=None, ge=1, le=1200, exclude_if=lambda value: value is None
    )
    sheet: str | None
    table: str | None = Field(
        default=None,
        min_length=1,
        max_length=96,
        exclude_if=lambda value: value is None,
    )
    row: int
    range: str = Field(
        description="First and last visible addresses, possibly with gaps."
    )
    target: int = Field(
        ge=0, description="Zero-based position of the citation in the entire row."
    )
    offset: int = Field(ge=0)
    total: int = Field(
        description="Total visible cell segments, including the cited one."
    )
    items: list[CellSegment]


def read(
    db: Session, rights: Visibility, passage: UUID, offset: int | None, limit: int
) -> CitedRow:
    source = library.citation(db, rights, passage)
    anchor = source.location
    if not isinstance(anchor, Cell):
        raise Problem()
    # Ambiguous legacy article tables without a block ID can share an
    # address and heading. Never join these tables on their address alone.
    if source.article and not (
        source.origin and (source.origin.article_block_id or source.origin.attachment)
    ):
        raise Problem()
    row = anchor.address.lstrip("ABCDEFGHIJKLMNOPQRSTUVWXYZ")
    rows = db.execute(
        text("""
        WITH cells AS (
          SELECT p.id AS passage_id, p.location AS cell, p.position,
                 p.location->>'address' AS address
          FROM passages a JOIN passages p ON
              (p.org_id,p.document_id,p.version)=(a.org_id,a.document_id,a.version)
              AND p.attachment_id IS NOT DISTINCT FROM a.attachment_id
              AND p.article_index IS NOT DISTINCT FROM a.article_index
              AND p.page IS NOT DISTINCT FROM a.page
              AND p.location->>'sheet' IS NOT DISTINCT FROM a.location->>'sheet'
              AND p.location->'mail' IS NOT DISTINCT FROM a.location->'mail'
              AND p.location->'chapter' IS NOT DISTINCT FROM a.location->'chapter'
              AND p.location->>'table' IS NOT DISTINCT FROM a.location->>'table'
              AND p.location->>'slide' IS NOT DISTINCT FROM a.location->>'slide'
              AND p.location->>'block' IS NOT DISTINCT FROM a.location->>'block'
          WHERE a.org_id=:org AND a.id=:passage AND a.document_id=:doc AND a.version=:version
            AND p.location->>'kind'='cell' AND p.location->>'address' ~ :pattern
        )
        SELECT passage_id,cell,
            row_number() OVER (PARTITION BY address ORDER BY position) AS segment,
            count(*) OVER (PARTITION BY address) AS segments
        FROM cells ORDER BY position
        """),
        {
            "org": rights.org,
            "doc": source.document_id,
            "version": source.version,
            "passage": passage,
            "pattern": "^[A-Z]{1,3}" + row + "$",
        },
    ).mappings()
    # At most 1200 version passages, with a much smaller public page.
    items = [CellSegment.model_validate(r) for r in rows]
    target = next(
        (i for i, item in enumerate(items) if item.passage_id == passage), None
    )
    if target is None:
        raise Problem()
    if offset is None:
        offset = target // limit * limit
    result = CitedRow(
        page=source.page if anchor.region else None,
        slide=anchor.slide,
        block=anchor.block,
        sheet=anchor.sheet,
        table=anchor.table,
        row=int(row),
        range=items[0].cell.address + ":" + items[-1].cell.address,
        target=target,
        offset=offset,
        total=len(items),
        items=items[offset : offset + limit],
    )
    library.citation(db, rights, passage)
    return result
