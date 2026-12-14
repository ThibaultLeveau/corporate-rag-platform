"""Locate plain-text paragraphs without rewriting their source or line endings."""

import re
from collections.abc import Iterator
from dataclasses import dataclass

from service.blocks import Chunk, Lines
from service.segments import MAX_CHARS, clean
from service.word_blocks import Paragraph, ordered

PHYSICAL = re.compile(r"([^\r\n]*)(?:\r\n?|\n|$)")
UNDERLINE = re.compile(r" {0,3}(={3,}|-{3,})[ \t]*")


@dataclass(frozen=True)
class Line:
    number: int
    value: str
    start: int
    end: int


def lines(raw: str) -> Iterator[Line]:
    for number, match in enumerate(PHYSICAL.finditer(raw), 1):
        if match[0]:
            yield Line(number, match[1], match.start(), match.end(1))


def paragraphs(raw: str) -> Iterator[Paragraph]:
    # Only an explicit underline marks a heading. Never infer one from
    # capitalization, numbers, a filename, markup or punctuation alone.
    if len(raw) > 2 * MAX_CHARS:
        raise ValueError("parser_limit")
    if raw.lstrip().startswith(("%PDF-", "%!PS-Adobe-", "{\\rtf")):
        raise ValueError("invalid_file")
    source = lines(raw)
    item = next(source, None)
    first: Line | None = None
    last: Line | None = None
    while item is not None:
        following = next(source, None)
        title = clean(item.value).strip()
        marker = UNDERLINE.fullmatch(following.value) if following else None
        heading = bool(
            marker and 0 < len(title) <= 160 and any(c.isalnum() for c in title)
        )
        if not title or heading:
            if first and last:
                yield Paragraph(
                    raw[first.start : last.end],
                    lines=Lines(start=first.number, end=last.number),
                )
                first = last = None
            if heading and marker and following:
                yield Paragraph(
                    item.value,
                    "heading",
                    1 if marker[1][0] == "=" else 2,
                    Lines(start=item.number, end=following.number),
                )
                following = next(source, None)
        else:
            first = first or item
            last = item
        item = following
    if first and last:
        yield Paragraph(
            raw[first.start : last.end],
            lines=Lines(start=first.number, end=last.number),
        )


def chunks(raw: str) -> Iterator[Chunk]:
    for part in ordered(paragraphs(raw)):
        assert isinstance(part, Chunk)
        yield part
