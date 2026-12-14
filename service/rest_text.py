"""Passive reStructuredText sections and simple tables with physical line numbers."""

import re
from collections.abc import Iterator
from itertools import pairwise
from textwrap import dedent

from service.handbook import BOLD, paragraph, table
from service.word_blocks import Paragraph, Table

TITLE = re.compile(r"""([!"#$%&'()*+,./:;<=>?@\[\]^_`{|}~-])\1+""")
LIST = re.compile(r"([-*+]|\d+\.|#\.)[ \t]+(\S.*)")
LINK = re.compile(r"`([^`<>\n]{1,512}) <[^\s<>`]{1,2048}>`__?")
GRID = re.compile(r"=+(?: +[=]+)+")
DIRECTIVE = re.compile(r"\.\.\s+([\w.-]+)::(?:\s+(.*))?")


def inline(raw: str) -> str:
    value = LINK.sub(r"\1", raw)
    if re.search(r"`[^\n`]*<|>`_|\|[^|\n]+\||:[\w.-]+:`", value):
        raise ValueError("invalid_file")
    return BOLD.sub(r"\2", value)


def indented(lines: list[str], start: int) -> int:
    while start < len(lines) and (
        not lines[start].strip() or lines[start][0].isspace()
    ):
        start += 1
    return start


def literal(lines: list[str], start: int, stop: int, quote: bool = False) -> Paragraph:
    while start < stop and not lines[start].strip():
        start += 1
    while stop > start and not lines[stop - 1].strip():
        stop -= 1
    if start == stop:
        raise ValueError("invalid_file")
    data = dedent("\n".join(lines[start:stop]))
    if quote:
        if any(s.lstrip().startswith(("..", "|", ":")) for s in data.splitlines()):
            raise ValueError("invalid_file")
        return paragraph(inline(data), start, stop, "quote")
    return paragraph(data, start, stop, "code")


def grid(lines: list[str], start: int) -> tuple[Table, int]:
    border = lines[start].rstrip()
    columns = [m.span() for m in re.finditer(r"=+", border)]
    if len(columns) > 64:
        raise ValueError("parser_limit")
    rows: list[tuple[int, list[str]]] = []
    for i in range(start + 1, len(lines)):
        data = lines[i].rstrip()
        if data == border:
            if len(rows) == 1 and i == start + 2:
                continue
            return table(rows, inline), i + 1
        if not data or len(data) > len(border) or "\t" in data or data.startswith(".."):
            raise ValueError("invalid_file")
        if any(data[end:left].strip() for (_, end), (left, _) in pairwise(columns)):
            raise ValueError("invalid_file")
        rows.append((i, [data[a:b] for a, b in columns]))
    raise ValueError("invalid_file")


def blocks(lines: list[str]) -> Iterator[Paragraph | Table]:
    styles: dict[tuple[str, bool], int] = {}
    level = i = 0
    while i < len(lines):
        raw = lines[i].rstrip()
        if not raw:
            i += 1
            continue
        if raw[0].isspace():
            stop = indented(lines, i)
            yield literal(lines, i, stop, quote=True)
            i = stop
            continue
        if raw == ".." or raw.startswith((".. ", "..\t")):
            stop = indented(lines, i + 1)
            content = raw[2:].strip()
            directive = DIRECTIVE.fullmatch(raw)
            if directive:
                name, option = directive[1].lower(), directive[2]
                if name in {"code", "code-block", "sourcecode"}:
                    if (
                        (option and not re.fullmatch(r"[\w.+#-]+", option))
                        or i + 1 >= stop
                        or lines[i + 1].strip()
                    ):
                        raise ValueError("invalid_file")
                    yield literal(lines, i + 1, stop)
                elif name != "image":
                    raise ValueError("invalid_file")
            elif content.startswith(("|", "[")) or (
                "::" in content and not content.startswith("_")
            ):
                raise ValueError("invalid_file")
            elif not content and (i + 1 >= len(lines) or not lines[i + 1].strip()):
                # The empty comment ends a preceding list. A separated
                # indented paragraph is then an independent block quote.
                stop = i + 1
            i = stop
            continue
        if GRID.fullmatch(raw):
            result, i = grid(lines, i)
            yield result
            continue
        before = TITLE.fullmatch(raw) if raw != "::" else None
        heading = i + int(bool(before))
        under = lines[heading + 1].rstrip() if heading + 1 < len(lines) else ""
        if before or TITLE.fullmatch(under):
            if not under or (before and raw != under):
                raise ValueError("invalid_file")
            name = lines[heading].strip()
            key = under[0], bool(before)
            size = styles.setdefault(key, len(styles) + 1)
            if not name or len(under) < len(name) or size > level + 1 or size > 10:
                raise ValueError("invalid_file")
            level = size
            yield paragraph(inline(name), i, heading + 2, "heading", level)
            i = heading + 2
            continue
        if raw.startswith(("|", "+--", "__ ", ":")) and raw != "::":
            raise ValueError("invalid_file")
        if item := LIST.fullmatch(raw):
            yield paragraph(inline(item[2]), i, i + 1, "list", 1)
            i += 1
            continue
        first = i
        i += 1
        while i < len(lines) and lines[i].strip():
            value = lines[i]
            if (
                value.startswith((".. ", "..\t"))
                or LIST.fullmatch(value)
                or value[0].isspace()
            ):
                break
            i += 1
        value = "\n".join(lines[first:i]).rstrip()
        if value.endswith("::"):
            if value != "::":
                yield paragraph(inline(value[:-1]), first, i)
            stop = indented(lines, i)
            yield literal(lines, i, stop)
            i = stop
        else:
            yield paragraph(inline(value), first, i)
