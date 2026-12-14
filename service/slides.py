"""Shape order is local to a physical slide, never to the ZIP directory."""

from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass

from service.blocks import Chunk
from service.segments import Block, Row, cells, clean, split


@dataclass(frozen=True)
class Table:
    read: Callable[[int], Iterator[Row]]


@dataclass(frozen=True)
class Illustration:
    read: Callable[[int, str | None], Iterator[Chunk]]


def ordered(
    number: int, content: Iterable[str | Table | Illustration]
) -> Iterator[Chunk]:
    visible: list[str | Table | Illustration] = []
    for item in content:
        if isinstance(item, str):
            item = clean(item)
            if not item.strip():
                continue
        if len(visible) >= 1200:
            raise ValueError("parser_limit")
        visible.append(item)
    title = None
    if visible and isinstance(visible[0], str):
        title = visible[0].strip().splitlines()[0][:96]
    for index, entry in enumerate(visible, 1):
        if isinstance(entry, Illustration):
            yield from entry.read(index, title)
        elif isinstance(entry, Table):
            yield from cells(
                entry.read(index), slide=number, block=index, section=title
            )
        else:
            yield from split(
                Block(
                    entry,
                    title,
                    slide=number,
                    slide_block=index if len(visible) > 1 else None,
                )
            )
