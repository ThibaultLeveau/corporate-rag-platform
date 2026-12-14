"""One independently citable scalar at a time, within a single record."""

import json
import re
from collections.abc import Iterator
from dataclasses import dataclass

from service.blocks import Chunk, DataAddress, Lines, Section
from service.segments import MAX_CHARS, MAX_PASSAGES, Block, clean, split

type Address = tuple[str | int, ...]


def depth(path: Address) -> None:
    if len(path) > 11:
        raise ValueError("parser_limit")


def key(value: str) -> str:
    if (
        not value.strip()
        or value != clean(value)
        or any(not c.isprintable() for c in value)
    ):
        raise ValueError("invalid_file")
    if len(value) > 160:
        raise ValueError("parser_limit")
    return value


def quoted(value: str) -> str:
    if re.search(r"[\ud800-\udfff]", value):
        raise ValueError("invalid_file")
    # Keep empty values, line breaks and numeric-looking strings distinct.
    return (
        json.dumps(value, ensure_ascii=False)
        .replace("\u00ad", r"\u00ad")
        .replace("\ufeff", r"\ufeff")
    )


@dataclass(frozen=True)
class Value:
    path: Address
    text: str
    start: int
    end: int
    record: int | None = None

    def chunks(self, position: int) -> Iterator[Chunk]:
        depth(self.path)
        pointer = "".join(
            "/" + str(p).replace("~", "~0").replace("/", "~1") for p in self.path
        )
        parents = [str(p) for p in self.path[:-1]]
        group = " › ".join(parents)
        if len(pointer) > 512 or len(group) > 160:
            raise ValueError("parser_limit")
        data = DataAddress(pointer=pointer, record=self.record)
        anchor = Section(
            block=position,
            heading=0,
            path=parents,
            data=data,
            role="paragraph",
            lines=Lines(start=self.start, end=self.end),
        )
        label = ""
        if self.path:
            leaf = self.path[-1]
            if isinstance(leaf, int):
                name = f"[{leaf}]"
            else:
                name = (
                    leaf
                    if re.fullmatch(r"[\w][\w .-]*", leaf) and leaf == leaf.strip()
                    else quoted(leaf)
                )
            label = name + " = "
        for chunk in split(Block(label + self.text, group or None)):
            yield chunk.model_copy(update={"location": anchor})


def values(text: str, fmt: str) -> Iterator[Value]:
    if fmt in ("json", "jsonl"):
        from service import data_json

        yield from data_json.values(text, fmt == "jsonl")
    elif fmt in ("yaml", "yml"):
        from service import data_yaml

        yield from data_yaml.values(text)
    elif fmt in ("ini", "toml"):
        from service import data_config

        yield from (data_config.ini(text) if fmt == "ini" else data_config.toml(text))
    else:
        raise ValueError("invalid_file")


def read(text: str, fmt: str) -> Iterator[Chunk]:
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    if (
        len(text) > 2 * MAX_CHARS
        or text.count("\n") >= 50000
        or (
            fmt not in ("json", "jsonl")
            and any(len(row) > 16384 for row in text.split("\n"))
        )
    ):
        raise ValueError("parser_limit")
    try:
        for i, value in enumerate(values(text, fmt), 1):
            if i > MAX_PASSAGES:
                raise ValueError("parser_limit")
            yield from value.chunks(i)
    except RecursionError:
        raise ValueError("parser_limit") from None
