"""Common reading order for reflowable documents, independent of printed pagination."""

from collections.abc import Iterable, Iterator
from dataclasses import dataclass

from service.blocks import Chunk, Section, WordRole
from service.segments import Block, Row, cells, clean, split


@dataclass(frozen=True)
class Paragraph:
    text: str
    role: WordRole = "paragraph"
    level: int | None = None


@dataclass(frozen=True)
class Table:
    rows: Iterable[Row]


def ordered(parts: Iterable[Paragraph | Table]) -> Iterator[Chunk]:
    headings: dict[int, str] = {}
    current = number = table = 0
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
                headings[part.level] = " ".join(line.split())[:160]
                current = number + 1
        path = list(headings.values())
        section = " › ".join(path)
        # Keep the nearest heading readable even when the full path needs
        # more than 160 characters. The typed anchor retains each label.
        label = section if len(section) <= 160 else "… " + section[-158:]
        if isinstance(part, Table):
            table += 1
            yield from cells(part.rows, table=str(table), section=label or None)
            continue
        number += 1
        if number > 1200:
            raise ValueError("parser_limit")
        anchor = Section(
            block=number, role=part.role, heading=current, path=path, level=part.level
        )
        for chunk in split(Block(part.text, label or None)):
            yield chunk.model_copy(update={"location": anchor})
