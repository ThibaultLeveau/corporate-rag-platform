"""Open a cited block in its own section, version and attachment, never in a draft."""

from uuid import UUID

from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.orm import Session

from service import library
from service.blocks import DataAddress, Lines, Section, WordRole, XmlPath
from service.errors import Problem
from service.visibility import Visibility


class SectionLine(BaseModel):
    element: XmlPath | None = Field(
        default=None,
        min_length=1,
        max_length=64,
        exclude_if=lambda value: value is None,
        description="Absolute XML path as expanded names, each followed by its one-based ordinal among siblings of the same name.",
    )
    data: DataAddress | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    block: int = Field(ge=1, le=1200)
    role: WordRole
    level: int | None
    lines: Lines | None = Field(
        default=None,
        exclude_if=lambda value: value is None,
        description="Inclusive physical line range of this block in the source file, starting at one.",
    )
    text: str = Field(min_length=1, max_length=160000)


class CitedSection(BaseModel):
    anchor: Section
    start: int = Field(
        ge=0, description="Unicode code points in the cited block, inclusive."
    )
    end: int = Field(
        gt=0, description="Unicode code points in the cited block, exclusive."
    )
    items: list[SectionLine] = Field(
        min_length=1,
        max_length=9,
        description="Cited paragraph and up to four adjacent text blocks on each side under the same heading, or values under the same parent in one record or XML element. Log events and program blocks have no neighbors.",
    )


def read(db: Session, rights: Visibility, passage: UUID) -> CitedSection:
    source = library.citation(db, rights, passage)
    anchor = source.location
    origin = source.origin
    if not isinstance(anchor, Section) or not origin:
        raise Problem()
    rows = db.execute(
        text("""
        SELECT b.id,b.location,b.normalized
        FROM passages a JOIN source_blocks b ON
          (b.org_id,b.document_id,b.version)=(a.org_id,a.document_id,a.version)
        WHERE a.org_id=:org AND a.id=:passage AND a.document_id=:doc AND a.version=:version
          AND b.kind IN ('section','paragraph') AND b.location->>'kind'='section'
          AND b.location->'mail' IS NOT DISTINCT FROM a.location->'mail'
          AND b.location->'chapter' IS NOT DISTINCT FROM a.location->'chapter'
          AND (b.location->'data' IS NULL)=(a.location->'data' IS NULL)
          AND b.location->'data'->'record' IS NOT DISTINCT FROM a.location->'data'->'record'
          AND (a.location->>'role'<>'event' OR b.id=a.block_id)
          AND (a.location->'program' IS NULL OR b.id=a.block_id)
          AND ((b.location->'element') - (-1)) IS NOT DISTINCT FROM ((a.location->'element') - (-1))
          AND b.location->'heading'=a.location->'heading'
          AND b.location->'path'=a.location->'path'
          AND CAST(b.location->>'block' AS int) BETWEEN :target-4 AND :target+4
          AND EXISTS (SELECT FROM passages p WHERE
            (p.org_id,p.document_id,p.version,p.block_id)=(b.org_id,b.document_id,b.version,b.id)
            AND p.attachment_id IS NOT DISTINCT FROM a.attachment_id AND p.location=b.location)
        ORDER BY b.position LIMIT 10"""),
        {
            "org": rights.org,
            "doc": source.document_id,
            "passage": passage,
            "version": source.version,
            "target": anchor.block,
        },
    )
    items: list[SectionLine] = []
    found = False
    for row in rows:
        loc = Section.model_validate(row.location)
        if loc.block == anchor.block:
            if (
                row.id != origin.block_id
                or loc != anchor
                or row.normalized[origin.start : origin.end] != source.body
            ):
                raise Problem()
            found = True
        if items and items[-1].block >= loc.block:
            raise Problem()
        items.append(
            SectionLine(
                block=loc.block,
                role=loc.role,
                level=loc.level,
                lines=loc.lines,
                data=loc.data,
                element=loc.element,
                text=row.normalized,
            )
        )
    if not found or len(items) > 9:
        raise Problem()
    result = CitedSection(
        anchor=anchor, start=origin.start, end=origin.end, items=items
    )
    library.citation(db, rights, passage)
    return result
