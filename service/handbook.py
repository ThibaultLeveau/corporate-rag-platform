"""Bounds and evidence shared by the two static handbook readers."""

import re
from collections.abc import Callable, Iterator

from service.blocks import Chunk, Lines, WordRole
from service.segments import MAX_CHARS, Row
from service.word_blocks import Paragraph, Table, ordered

type Reader = Callable[[list[str]], Iterator[Paragraph | Table]]
type Inline = Callable[[str], str]

BOLD = re.compile(r"(?<![\w*])(\*{1,2})([^*\n]{1,2048})\1(?![\w*])")


def paragraph(
    data: str,
    first: int,
    stop: int,
    role: WordRole = "paragraph",
    level: int | None = None,
) -> Paragraph:
    return Paragraph(data, role, level, Lines(start=first + 1, end=stop))


def table(rows: list[tuple[int, list[str]]], inline: Inline) -> Table:
    width = len(rows[0][1]) if rows else 0
    if width < 2 or len(rows) < 2 or width > 64:
        raise ValueError("invalid_file")
    if len(rows) * width > 1200:
        raise ValueError("parser_limit")
    addresses: dict[int, Lines] = {}
    result: list[Row] = []
    for number, (index, values) in enumerate(rows, 1):
        if len(values) != width or not all(v.strip() for v in values):
            raise ValueError("invalid_file")
        result.append((number, {i: inline(v.strip()) for i, v in enumerate(values, 1)}))
        addresses[number] = Lines(start=index + 1, end=index + 1)
    return Table(result, row_lines=addresses)


def read(text: str, reader: Reader) -> Iterator[Chunk]:
    if len(text) > 2 * MAX_CHARS or text.count("\n") >= 50000:
        raise ValueError("parser_limit")
    if text.lstrip().startswith(
        ("%PDF-", "%!PS-Adobe-", "{\\rtf", "<!DOCTYPE", "<html")
    ):
        raise ValueError("invalid_file")
    lines = text.split("\n")
    if any(len(line) > 16384 for line in lines):
        raise ValueError("parser_limit")
    for item in ordered(reader(lines)):
        assert isinstance(item, Chunk)
        yield item
