"""Keep a citation within one address, slide, section or page."""

import re
import unicodedata
from collections.abc import Iterable, Iterator
from dataclasses import dataclass

from service.blocks import Cell, Chunk, Fragment, Lines, Slide

MAX_CHARS = 160000
MAX_PASSAGES = 1200
MAX_COL = 16384
MAX_ROW = 1048576
type Row = tuple[int, dict[int, str]]


def clean(text: str) -> str:
    text = unicodedata.normalize("NFC", text.replace("\r\n", "\n").replace("\r", "\n"))
    if re.search(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f\ud800-\udfff]", text):
        raise ValueError("invalid_file")
    return text.replace("\u00ad", "").replace("\ufeff", "")


@dataclass(frozen=True)
class Block:
    text: str
    section: str | None = None
    page: int | None = None
    slide: int | None = None
    slide_block: int | None = None
    line: int | None = None


def windows(
    text: str, limit: int, *, allow_overlap: bool = True
) -> Iterator[tuple[int, str]]:
    # Preserve complete paragraphs and sentences. On forced cuts, repeat the
    # last few words without allowing overlap to cross a structural boundary.
    start = 0
    while start < len(text):
        end = min(start + limit, len(text))
        overlap = 0
        if end < len(text):
            low = start + limit // 2
            breaks = list(re.finditer(r"\n|(?<=[.!?。！？])\s", text[low:end]))
            if breaks:
                end = low + breaks[-1].start()
            else:
                end = max(text.rfind(" ", low, end), 0) or end
                repeat = text.find(" ", end - min(55, limit // 4), end)
                overlap = end - repeat if repeat != -1 else min(55, limit // 4)
        piece = text[start:end]
        if piece.strip():
            yield start + len(piece) - len(piece.lstrip()), piece.strip()
        if end >= len(text):
            break
        start = end - overlap if allow_overlap else end
        while start < len(text) and text[start].isspace():
            start += 1


def split(block: Block) -> Iterator[Chunk]:
    section = clean(block.section).strip()[:160] if block.section else None
    text = clean(block.text)
    if len(text) > MAX_CHARS:
        raise ValueError("parser_limit")
    offset = len(text) - len(text.lstrip())
    for i, (start, body) in enumerate(windows(text, 550)):
        location: Slide | Lines | None = None
        if block.slide is not None:
            location = Slide(number=block.slide, block=block.slide_block)
        if block.line is not None:
            line = block.line + text.count("\n", 0, start)
            location = Lines(start=line, end=line + body.count("\n"))
        yield Chunk(
            page=block.page,
            section=section,
            body=body,
            location=location,
            fragment=Fragment(
                text=block.text if i == 0 else None, start=start - offset
            ),
        )


def column_name(index: int) -> str:
    if not 1 <= index <= MAX_COL:
        raise ValueError("parser_limit")
    name = ""
    while index:
        index, position = divmod(index - 1, 26)
        name = chr(65 + position) + name
    return name


def sheet_name(value: str, names: set[str]) -> None:
    key = clean(value).casefold()
    if not key.strip() or key in names:
        raise ValueError("invalid_file")
    names.add(key)


def cell_prefix(
    section: str | None, table: str | None, label: str | None, heading: str | None
) -> str:
    context = " · ".join(item for item in (section, table, label, heading) if item)
    return context + "\n" if context else ""


def cells(
    rows: Iterable[Row],
    sheet: str | None = None,
    *,
    table: str | None = None,
    slide: int | None = None,
    block: int | None = None,
    section: str | None = None,
    row_lines: dict[int, Lines] | None = None,
    chapter: int | None = None,
) -> Iterator[Chunk]:
    if sheet is not None:
        sheet = clean(sheet)
    headings: dict[int, str] = {}
    single: dict[int, str] = {}
    # A title or a date alone does not establish a set of column names.
    # Wait for the first populated row spanning more than one visible column.
    for number, raw in rows:
        if not 1 <= number <= MAX_ROW:
            raise ValueError("parser_limit")
        values = {i: clean(value).strip() for i, value in raw.items() if value.strip()}
        if not values:
            continue
        key = min(values)
        for column, value in sorted(values.items()):
            # A row identifier and column heading stay beside their value,
            # even if a long cell produces multiple evidence passages.
            label = values[key][:96] if column != key and headings else None
            heading = headings.get(column)
            if not headings and len(values) == 1:
                heading = single.get(column)
            address = column_name(column) + str(number)
            prefix = cell_prefix(section or sheet, table, label, heading)
            if len(prefix) > 370:
                raise ValueError("parser_limit")
            for i, (start, part) in enumerate(windows(value, 550 - len(prefix))):
                cell = Cell(
                    chapter=chapter,
                    lines=row_lines[number] if row_lines is not None else None,
                    sheet=sheet,
                    table=table,
                    slide=slide,
                    block=block,
                    address=address,
                    label=label,
                    heading=heading,
                    value=part,
                )
                yield Chunk(
                    body=prefix + part,
                    section=section or sheet,
                    location=cell,
                    fragment=Fragment(
                        text=raw[column] if i == 0 else None, start=start
                    ),
                )
        if not headings and not single and len(values) == 1:
            # Keep the first label on one-column lists only.
            single[key] = values[key][:96]
        if not headings and len(values) > 1:
            headings = {i: value[:96] for i, value in values.items()}


def bounded(chunks: Iterable[Chunk], *, allow_empty: bool = False) -> list[Chunk]:
    total = 0
    result: list[Chunk] = []
    for chunk in chunks:
        total += len(chunk.body)
        if total > MAX_CHARS or len(result) >= MAX_PASSAGES:
            raise ValueError("parser_limit")
        result.append(chunk)
    if not result and not allow_empty:
        raise ValueError("no_text")
    return result
