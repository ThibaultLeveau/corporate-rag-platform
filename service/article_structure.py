"""Lossless block maps. The text is stored once, sliced by Unicode code point."""

import hashlib
from collections import defaultdict, deque
from itertools import pairwise
from typing import Literal
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, ValidationError

from service.errors import Problem

MAX_BLOCKS = 2400
Kind = Literal[
    "heading", "paragraph", "list", "quote", "code", "table", "image", "rule"
]


class Span(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kind: Kind
    level: int | None = Field(default=None, ge=1, le=6)
    start: int = Field(ge=0, le=120000)
    end: int = Field(gt=0, le=120000)


SPANS = TypeAdapter(list[Span])


class ArticleBlock(Span):
    id: UUID


BLOCKS = TypeAdapter(list[ArticleBlock])


def checksum(blocks: list[ArticleBlock], markdown: str) -> str:
    return hashlib.sha256(
        BLOCKS.dump_json(blocks) + b"\x00" + markdown.encode()
    ).hexdigest()


class ArticleStructure(BaseModel):
    model_config = ConfigDict(extra="forbid")
    schema_version: Literal[1] = 1
    blocks: list[ArticleBlock] = Field(max_length=MAX_BLOCKS)
    checksum: str = Field(pattern=r"^[0-9a-f]{64}$")

    def render(self, markdown: str) -> str:
        if checksum(self.blocks, markdown) != self.checksum:
            raise Problem("integrity_failed", 503)
        cursor = 0
        parts: list[str] = []
        ids: set[UUID] = set()
        for block in self.blocks:
            if (
                block.id in ids
                or (block.level is not None) != (block.kind == "heading")
                or block.start != cursor
                or not cursor < block.end <= len(markdown)
            ):
                raise Problem("integrity_failed", 503)
            parts.append(markdown[cursor : block.end])
            cursor = block.end
            ids.add(block.id)
        if cursor != len(markdown):
            raise Problem("integrity_failed", 503)
        return "".join(parts)


def load(value: object, markdown: str) -> ArticleStructure | None:
    # Old editions have no durable identities. Never invent anchors on a read.
    if value is None:
        return None
    try:
        layout = ArticleStructure.model_validate(value)
    except ValidationError:
        raise Problem("integrity_failed", 503) from None
    layout.render(markdown)
    return layout


def align(
    old: list[ArticleBlock], before: str, spans: list[Span], after: str
) -> dict[int, UUID]:
    # Match exact moves first. Equal siblings keep their occurrence order.
    occurrences: dict[tuple[str, str], deque[int]] = defaultdict(deque)
    for i, block in enumerate(old):
        occurrences[block.kind, before[block.start : block.end].strip()].append(i)
    anchors: dict[int, int] = {}
    for i, span in enumerate(spans):
        candidates = occurrences.get((span.kind, after[span.start : span.end].strip()))
        if candidates:
            anchors[i] = candidates.popleft()
    retained = {i: old[j].id for i, j in anchors.items()}
    used = set(anchors.values())
    # Changed peers between two matching neighbours retain their identities
    # only when the correspondence is unambiguous. Never recycle a moved ID.
    pairs = [(-1, -1), *anchors.items(), (len(spans), len(old))]
    for (x, a), (y, b) in pairwise(pairs):
        if y - x != b - a or y - x < 2:
            continue
        for i, j in zip(range(x + 1, y), range(a + 1, b), strict=True):
            if j not in used and spans[i].kind == old[j].kind:
                retained[i] = old[j].id
                used.add(j)
    return retained


def build(
    spans: list[Span],
    markdown: str,
    previous: ArticleStructure | None = None,
    before: str = "",
) -> ArticleStructure:
    if len(spans) > MAX_BLOCKS:
        raise Problem("parser_limit", 422)
    retained = align(previous.blocks, before, spans, markdown) if previous else {}
    blocks = [
        ArticleBlock(**span.model_dump(), id=retained.get(i) or uuid4())
        for i, span in enumerate(spans)
    ]
    layout = ArticleStructure(blocks=blocks, checksum=checksum(blocks, markdown))
    layout.render(markdown)
    return layout
