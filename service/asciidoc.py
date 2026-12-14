"""Static AsciiDoc sections. No substitutions, preprocessing, includes or conversion."""

import re
from collections.abc import Iterator

from service.handbook import BOLD, paragraph, table
from service.word_blocks import Paragraph, Table

TITLE = re.compile(r"(={1,6})[ \t]+(\S.*)")
LIST = re.compile(r"(\*{1,10}|\.{1,10}|-|\d+\.)[ \t]+(.+)")
ATTRIBUTE = re.compile(r":[!\w-]+:(?:[ \t].*)?")
LINK = re.compile(r"(?:link:)?https?://[^\s\[\]]{1,2048}\[([^\[\]]{1,512})\]")
MACRO = re.compile(r"(?:include|ifn?def|ifeval|endif)::", re.IGNORECASE)
TABLE_STYLE = re.compile(r'\[(?:cols="1(?:,1){1,63}",)?options="?header"?\]')
CODE_STYLE = re.compile(r"\[(?:listing|literal|source(?:,[\w+.#-]+)?)\]")
COMMENT = re.compile(r"/{4,}")
FENCE = re.compile(r"(?:-{4,}|\.{4,}|_{4,}|\|={3,})")


def inline(raw: str) -> str:
    value = LINK.sub(r"\1", raw)
    if re.search(
        r"(?i)(?:\{[^{}\n]*\}|(?<!\w)\w{1,40}::?[^\s\[:]{0,2048}\[|link:|://[^\s\[:]{0,2048}\[|<[/!a-z][^<>]*>|\+{3}|\[\[)",
        value,
    ):
        raise ValueError("invalid_file")
    return BOLD.sub(r"\2", value)


def closing(lines: list[str], start: int) -> int:
    marker = lines[start].rstrip()
    for stop in range(start + 1, len(lines)):
        if lines[stop].rstrip() == marker:
            return stop
    raise ValueError("invalid_file")


def blocks(lines: list[str]) -> Iterator[Paragraph | Table]:
    # The preprocessor normally runs before block parsing, including in
    # source listings. Never accept a partially resolved instruction.
    if any(MACRO.match(line.lstrip()) for line in lines):
        raise ValueError("invalid_file")
    i = level = 0
    while i < len(lines):
        raw = lines[i].rstrip()
        if not raw:
            i += 1
            continue
        if COMMENT.fullmatch(raw):
            i = closing(lines, i) + 1
            continue
        if raw.startswith("//"):
            i += 1
            continue
        if ATTRIBUTE.fullmatch(raw):
            if raw.endswith((" \\", " +")):
                raise ValueError("invalid_file")
            i += 1
            continue
        if heading := TITLE.fullmatch(raw):
            current = len(heading[1])
            if current > max(2, level + 1) or (current == 1 and level):
                raise ValueError("invalid_file")
            level = current
            yield paragraph(inline(heading[2]), i, i + 1, "heading", level)
            i += 1
            if level == 1:
                # The document header can contain author, revision and
                # private attribute values. It ends at the first blank line.
                while i < len(lines) and lines[i].strip():
                    if TITLE.fullmatch(lines[i]):
                        raise ValueError("invalid_file")
                    i += 1
            continue
        if re.fullmatch(r"(?:image::[^\s\[]+\[[^\]]*\]|\[\[[\w.:-]+\]\])", raw):
            i += 1
            continue
        if item := LIST.fullmatch(raw):
            marker = item[1]
            depth = len(marker) if marker[0] in "*." else 1
            yield paragraph(inline(item[2]), i, i + 1, "list", depth)
            i += 1
            continue
        style = ""
        if raw.startswith("["):
            style = raw
            i += 1
            if i >= len(lines):
                raise ValueError("invalid_file")
            raw = lines[i].rstrip()
        if FENCE.fullmatch(raw):
            end = closing(lines, i)
            if raw.startswith("|"):
                if style and not TABLE_STYLE.fullmatch(style):
                    raise ValueError("invalid_file")
                rows = []
                for pos in range(i + 1, end):
                    data = lines[pos].strip()
                    if not data:
                        continue
                    if (
                        not data.startswith("|")
                        or "\\|" in data
                        or re.search(r"\d[+.]+\|", data)
                    ):
                        raise ValueError("invalid_file")
                    rows.append((pos, data[1:].split("|")))
                if (
                    style.startswith("[cols=")
                    and rows
                    and style.count(",") != len(rows[0][1])
                ):
                    raise ValueError("invalid_file")
                yield table(rows, inline)
            elif raw.startswith("_"):
                if style not in ("", "[quote]") or end == i + 1:
                    raise ValueError("invalid_file")
                content = lines[i + 1 : end]
                if any(line.startswith(("//", ":", "[")) for line in content):
                    raise ValueError("invalid_file")
                yield paragraph(inline("\n".join(content)), i + 1, end, "quote")
            else:
                if style and not CODE_STYLE.fullmatch(style):
                    raise ValueError("invalid_file")
                if end > i + 1:
                    yield paragraph("\n".join(lines[i + 1 : end]), i + 1, end, "code")
            i = end + 1
            continue
        if style or raw.startswith(("=", "+", "|", "--", "****", ":", "====")):
            raise ValueError("invalid_file")
        first = i
        i += 1
        while i < len(lines) and lines[i].strip():
            value = lines[i].rstrip()
            # Underline-style legacy titles may start a metadata header.
            # Do not let the author or revision become a text paragraph.
            if re.fullmatch(r"(?:={2,}|-{2,}|~{2,}|\^{2,}|\+{2,})", value):
                raise ValueError("invalid_file")
            if (
                value.startswith(("//", "[", ":", "image::"))
                or TITLE.fullmatch(value)
                or LIST.fullmatch(value)
                or FENCE.fullmatch(value)
            ):
                break
            i += 1
        text = "\n".join(lines[first:i])
        if raw[0].isspace():
            yield paragraph(text, first, i, "code")
        else:
            yield paragraph(inline(text), first, i)
