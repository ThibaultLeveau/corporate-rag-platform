"""Store each extracted parent once, independently of retrieval and segmentation."""

import hashlib
import json
import unicodedata
from collections import Counter
from typing import Literal
from uuid import UUID, uuid5

from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.orm import Session

from service import diagnostics, library
from service import schemas as s
from service.blocks import (
    WORD_IMAGES,
    AttachmentChunk,
    BlockType,
    Cell,
    Chunk,
    Location,
    ReadingMethod,
    Section,
)
from service.errors import Problem
from service.segments import MAX_CHARS, clean
from service.visibility import Visibility

Change = Literal["unicode_nfc", "line_endings", "soft_hyphen", "bom", "trim"]


class Part(BaseModel):
    attachment: s.AttachmentReference | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    id: UUID
    position: int
    body: str
    start: int
    end: int
    windows: int
    sha256: str


class SourceBlock(BaseModel):
    id: UUID
    position: int
    page: int | None
    section: str | None
    location: Location | None
    kind: BlockType
    method: ReadingMethod
    text: str
    normalized: str
    transformations: list[Change]
    parts: list[Part]


class BlockPage(BaseModel):
    logical_parts: bool = Field(
        default_factory=bool,
        exclude_if=lambda v: not v,
        description="Page numbers represent logical text or illustration parts in a reflowable document.",
    )
    excluded_pages: s.ExcludedPages = Field(
        default_factory=list, exclude_if=lambda value: not value
    )
    legacy: bool
    total: int
    items: list[SourceBlock]


def normalize(raw: str) -> tuple[str, list[Change]]:
    changes: list[Change] = []
    if "\r" in raw:
        changes.append("line_endings")
    if not unicodedata.is_normalized("NFC", raw):
        changes.append("unicode_nfc")
    if "\u00ad" in raw:
        changes.append("soft_hyphen")
    if "\ufeff" in raw:
        changes.append("bom")
    value = clean(raw)
    if value.strip() != value:
        changes.append("trim")
    return value.strip(), changes


def describe(chunk: Chunk, *, article: bool) -> tuple[BlockType, ReadingMethod]:
    loc = chunk.location
    method: ReadingMethod = "article" if article else "native"
    region = chunk.region
    if region:
        if region.corrected:
            method = "corrected"
        elif region.confidence is not None:
            method = "ocr"
    if (
        isinstance(loc, Section)
        and loc.lines
        and not loc.mail
        and not loc.heading
        and not loc.chapter
        and loc.role == "paragraph"
    ):
        return "paragraph", method
    if loc:
        return loc.kind, method
    return ("section" if chunk.section else "paragraph"), method


def persist(
    db: Session,
    org: UUID,
    doc: UUID,
    version: int,
    chunks: list[Chunk],
    *,
    article: bool,
) -> list[dict[str, object]]:
    blocks: list[dict[str, object]] = []
    spans: list[dict[str, object]] = []
    occurrences: Counter[str] = Counter()
    parent: UUID | None = None
    normalized = ""
    size = 0
    for chunk in chunks:
        piece = chunk.location.value if isinstance(chunk.location, Cell) else chunk.body
        fragment = chunk.fragment
        start = fragment.start if fragment else 0
        if not fragment or fragment.text is not None:
            raw = fragment.text if fragment else piece
            if not raw:
                raise Problem("integrity_failed", 503)
            size += len(raw)
            if size > 2 * MAX_CHARS:
                raise Problem("parser_limit", 422)
            normalized, changes = normalize(raw)
            attached = isinstance(chunk, AttachmentChunk)
            kind, method = describe(chunk, article=article and not attached)
            location = chunk.location.model_dump_json() if chunk.location else None
            # The document namespace keeps identical text in another audience
            # unlinkable. Number only truly identical siblings, never all rows.
            signature = hashlib.sha256(
                json.dumps(
                    # Keep untitled paragraph IDs stable when another paragraph
                    # is inserted above them, including across version upgrades.
                    [
                        kind,
                        method,
                        chunk.page,
                        chunk.section,
                        None if kind == "paragraph" else location,
                        raw,
                    ],
                    ensure_ascii=False,
                ).encode()
            ).hexdigest()
            if isinstance(chunk, AttachmentChunk):
                signature = f"{chunk.attachment_id}/{signature}"
            occurrences[signature] += 1
            parent = uuid5(doc, f"{signature}/{occurrences[signature]}")
            blocks.append(
                {
                    "org": org,
                    "doc": doc,
                    "version": version,
                    "id": parent,
                    "position": len(blocks) + 1,
                    "kind": kind,
                    "method": method,
                    "page": chunk.page,
                    "section": chunk.section,
                    "location": location,
                    "raw": raw,
                    "normalized": normalized,
                    "changes": changes,
                }
            )
        end = start + len(piece)
        if parent is None or normalized[start:end] != piece:
            raise Problem("integrity_failed", 503)
        spans.append({"block": parent, "start": start, "end": end})
    db.execute(
        text("""INSERT INTO source_blocks(org_id,document_id,version,id,position,kind,method,page,
        section,location,source_text,normalized,transformations)
        VALUES(:org,:doc,:version,:id,:position,:kind,:method,:page,:section,CAST(:location AS jsonb),
            :raw,:normalized,CAST(:changes AS text[]))"""),
        blocks,
    )
    return spans


def inspect(
    db: Session, rights: Visibility, doc: UUID, version: int, offset: int, limit: int
) -> BlockPage:
    status = diagnostics.diagnose(db, rights, doc, version)
    if status.state != "ready":
        raise Problem()
    params = {
        "org": rights.org,
        "doc": doc,
        "version": version,
        "offset": offset,
        "limit": limit,
    }
    row = db.execute(
        text(
            """WITH eligible AS MATERIALIZED (
        SELECT b.* FROM source_blocks b WHERE org_id=:org AND document_id=:doc AND version=:version
    ), selection AS (
        SELECT id,position,kind,method,page,section,location,source_text AS text,normalized,transformations,
        (SELECT jsonb_agg(jsonb_build_object('id',p.id,'position',p.position+1,'body',p.body,'attachment',"""
            + library.ATTACHMENT
            + """,
            'sha256',encode(sha256(convert_to(p.body,'UTF8')),'hex'),
            'start',p.source_start,'end',p.source_end,'windows',1+(SELECT count(*) FROM passage_parts x
                WHERE (x.org_id,x.passage_id)=(p.org_id,p.id))) ORDER BY p.position)
            FROM passages p WHERE (p.org_id,p.document_id,p.version,p.block_id) =
            (b.org_id,b.document_id,b.version,b.id)) AS parts
        FROM eligible b ORDER BY position LIMIT :limit OFFSET :offset
    ) SELECT (SELECT count(*) FROM eligible) AS total,
        COALESCE((SELECT jsonb_agg(selection ORDER BY position) FROM selection),'[]') AS items"""
        ),
        params,
    ).one()
    result = BlockPage(
        logical_parts=status.format in WORD_IMAGES,
        excluded_pages=status.excluded_pages,
        legacy=not row.total,
        total=row.total,
        items=row.items,
    )
    # A content deadline can pass while materializing a long block.
    diagnostics.diagnose(db, rights, doc, version)
    return result
