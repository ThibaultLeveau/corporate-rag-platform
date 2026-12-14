"""Bounded JSON structural walk. Decode string escapes but preserve decimal spelling."""

import json
import re
from collections.abc import Iterator
from dataclasses import dataclass

from service.data_sources import Address, Value, depth, key, quoted
from service.segments import MAX_PASSAGES

SPACE = re.compile(r"[ \t\n]*")
NUMBER = re.compile(
    r"-?(?:0|[1-9][0-9]*)(?:[.][0-9]+)?(?:[eE][-+]?[0-9]+)?|true|false|null"
)
DECODER = json.JSONDecoder()


@dataclass
class Reader:
    source: str
    record: int | None
    line: int
    offset: int = 0

    def next(self) -> str:
        space = SPACE.match(self.source, self.offset)
        assert space
        self.line += space[0].count("\n")
        self.offset = space.end()
        return self.source[self.offset : self.offset + 1]

    def take(self, token: str) -> bool:
        if self.next() != token:
            return False
        self.offset += 1
        return True

    def string(self) -> str:
        if self.next() != '"':
            raise ValueError("invalid_file")
        try:
            value, end = DECODER.raw_decode(self.source, self.offset)
        except json.JSONDecodeError:
            raise ValueError("invalid_file") from None
        if not isinstance(value, str):
            raise TypeError("invalid_file")
        self.offset = end
        return value

    def children(self, path: Address, mapping: bool) -> Iterator[Value]:
        seen: set[str] = set()
        close = "}" if mapping else "]"
        if self.take(close):
            return
        index = 0
        while True:
            self.next()
            first = self.line
            part: int | str = index
            if mapping:
                part = key(self.string())
                if part in seen or not self.take(":"):
                    raise ValueError("invalid_file")
                seen.add(part)
            yield from self.item((*path, part), first)
            if self.take(close):
                return
            if not self.take(","):
                raise ValueError("invalid_file")
            index += 1

    def item(self, path: Address, first: int) -> Iterator[Value]:
        depth(path)
        if self.take("{"):
            yield from self.children(path, True)
        elif self.take("["):
            yield from self.children(path, False)
        elif self.next() == '"':
            yield Value(path, quoted(self.string()), first, self.line, self.record)
        else:
            token = NUMBER.match(self.source, self.offset)
            if not token:
                raise ValueError("invalid_file")
            self.offset = token.end()
            yield Value(path, token[0], first, self.line, self.record)

    def complete(self) -> Iterator[Value]:
        self.next()
        yield from self.item((), self.line)
        if self.next():
            raise ValueError("invalid_file")


def values(text: str, lines: bool) -> Iterator[Value]:
    if not lines:
        yield from Reader(text, None, 1).complete()
        return
    for number, line in enumerate(text.removesuffix("\n").split("\n"), 1):
        if number > MAX_PASSAGES:
            raise ValueError("parser_limit")
        yield from Reader(line, number, number).complete()
