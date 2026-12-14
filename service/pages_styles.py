"""Indexed Pages attributes use UTF-16 offsets, even inside a UTF-8 archive."""

from bisect import bisect_right
from dataclasses import dataclass

from service.iwork import Archive, Message
from service.keynote import scalar
from service.word_blocks import Paragraph


@dataclass(frozen=True)
class Attributes:
    positions: list[int]
    values: dict[int, int]

    @classmethod
    def read(
        cls,
        storage: Message,
        key: int,
        offsets: dict[int, int],
        *,
        levels: bool = False,
    ) -> "Attributes":
        items: dict[int, int] = {}
        if key in storage.fields:
            position = -1
            for entry in storage.child(key).children(1):
                at = entry.number(1)
                if at <= position or at not in offsets:
                    raise ValueError("invalid_file")
                position = at
                value = (
                    entry.number(2)
                    if levels
                    else (entry.reference(2) if 2 in entry.fields else 0)
                )
                items[offsets[at]] = value
        return cls(list(items), items)

    def at(self, index: int) -> int:
        n = bisect_right(self.positions, index)
        return self.values[self.positions[n - 1]] if n else 0


def check_ink(style: Message) -> None:
    if 11 not in style.fields:
        return
    ink = style.child(11)
    if 3 in ink.fields and scalar(ink, 3) <= 0:
        raise ValueError("invalid_file")
    if 7 in ink.fields:
        color = ink.child(7)
        if 6 in color.fields and scalar(color, 6) <= 0:
            raise ValueError("invalid_file")


class Styles:
    def __init__(self, archive: Archive, sheet: int):
        self.archive = archive
        self.sheet = sheet
        self.cache: dict[tuple[int, int], list[Message]] = {}

    def chain(self, key: int, kind: int) -> list[Message]:
        token = key, kind
        if not key:
            return []
        if token in self.cache:
            return self.cache[token]
        chain: list[Message] = []
        while key:
            if len(chain) >= 32:
                raise ValueError("invalid_file")
            style = self.archive.read(key, kind)
            base = style.child(1)
            if 5 in base.fields and base.reference(5) != self.sheet:
                raise ValueError("invalid_file")
            if kind != 2023:
                check_ink(style)
            chain.append(style)
            key = base.reference(3) if 3 in base.fields else 0
        self.cache[token] = chain
        return chain

    def paragraph(self, text: str, style: int, listing: int, level: int) -> Paragraph:
        for item in self.chain(style, 2022):
            if 12 not in item.fields:
                continue
            props = item.child(12)
            if 27 not in props.fields:
                continue
            outline = props.number(27)
            if outline != 0xFFFFFFFF and props.number(28, 2) == 2:
                if outline > 9:
                    raise ValueError("invalid_file")
                return Paragraph(text, "heading", outline + 1)
            break
        for item in self.chain(listing, 2023):
            labels = list(item.numbers(11))
            if labels:
                if level > 9 or level >= len(labels):
                    raise ValueError("invalid_file")
                if labels[level]:
                    return Paragraph(text, "list", level + 1)
                break
        return Paragraph(text)
