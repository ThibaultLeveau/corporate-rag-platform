"""Common reading order for reflowable documents, independent of printed pagination."""

from collections.abc import Iterable, Iterator
from dataclasses import dataclass

from service.blocks import Chunk, Lines, Section, WordRole
from service.segments import Block, Row, cells, clean, split
from service.sheet_issues import SheetIssues
from service.slide_images import Picture


@dataclass(frozen=True)
class Paragraph:
    text: str
    role: WordRole = "paragraph"
    level: int | None = None
    lines: Lines | None = None
    title: str | None = None


@dataclass(frozen=True)
class Table:
    rows: Iterable[Row]
    issues: SheetIssues | None = None
    row_lines: dict[int, Lines] | None = None


@dataclass(frozen=True)
class Graphic:
    picture: Picture
    size: tuple[int, int]


@dataclass(frozen=True)
class Figure:
    graphic: Graphic
    section: str | None
    ordinal: int


type Part = Paragraph | Table | Graphic


def ordered(
    parts: Iterable[Part], *, chapter: int | None = None
) -> Iterator[Chunk | Figure]:
    headings: dict[int, str] = {}
    current = number = table = images = 0
    for part in parts:
        if isinstance(part, Paragraph):
            line = clean(part.text).strip()
            if not line:
                continue
            if part.role == "heading":
                if part.level is None or not 1 <= part.level <= 10:
                    raise ValueError("invalid_file")
                headings = {
                    level: name
                    for level, name in headings.items()
                    if level < part.level
                }
                headings[part.level] = " ".join((part.title or line).split())[:160]
                current = number + 1
        path = list(headings.values())
        section = " › ".join(path)
        # Keep the nearest heading readable even when the full path needs
        # more than 160 characters. The typed anchor retains each label.
        label = section if len(section) <= 160 else "… " + section[-158:]
        if isinstance(part, Graphic):
            images += 1
            if images > 100:
                raise ValueError("parser_limit")
            yield Figure(part, label or None, images)
            continue
        if isinstance(part, Table):
            table += 1
            items = cells(
                part.rows,
                table=str(table),
                section=label or None,
                row_lines=part.row_lines,
                chapter=chapter,
            )
            yield from (part.issues.extract(items) if part.issues else items)
            continue
        number += 1
        if number > 1200:
            raise ValueError("parser_limit")
        anchor = Section(
            chapter=chapter,
            block=number,
            role=part.role,
            lines=part.lines,
            heading=current,
            path=path,
            level=part.level,
        )
        for chunk in split(Block(part.text, label or None)):
            yield chunk.model_copy(update={"location": anchor})
