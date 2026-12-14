"""Static Markdown extraction. No HTML rendering, includes or link fetching."""

import re
from collections.abc import Iterator

from markdown_it.rules_block.table import escapedSplit
from markdown_it.token import Token

from service.blocks import Chunk, Lines, WordRole
from service.edition import parser
from service.segments import MAX_CHARS, Row
from service.word_blocks import Paragraph, Table, ordered

COMMENT = re.compile(r"<!--(?:(?!-->)[\s\S])*-->")
UNPARSED = re.compile(r"<!--|\]\s*[(\[]|data:image/[^\s,]*;base64,", re.IGNORECASE)


def metadata(lines: list[str]) -> int:
    index = next((i for i, line in enumerate(lines) if line.strip()), 0)
    marker = lines[index].strip()
    if marker not in {"---", "+++"}:
        return 0
    for end in range(index + 1, len(lines)):
        token = lines[end].strip()
        if token == marker or (marker == "---" and token == "..."):
            return end + 1
        if end - index > 1000:
            raise ValueError("parser_limit")
    raise ValueError("invalid_file")


def inline(token: Token) -> str:
    pieces: list[str] = []
    deleted = 0
    for child in token.children or []:
        if child.level >= 18:
            raise ValueError("parser_limit")
        if child.type == "s_open":
            deleted += 1
        elif child.type == "s_close":
            deleted -= 1
            pieces.append(" ")
        elif deleted:
            continue
        elif child.type == "text":
            # A denied destination can fall back to literal text in CommonMark.
            # Do not let a malformed image or unsafe link become plain evidence.
            if UNPARSED.search(child.content):
                raise ValueError("invalid_file")
            pieces.append(child.content)
        elif child.type == "code_inline":
            pieces.append(child.content)
        elif child.type in {"softbreak", "hardbreak"}:
            pieces.append("\n")
        elif child.type == "html_inline":
            if not COMMENT.fullmatch(child.content):
                raise ValueError("invalid_file")
        elif child.type == "image":
            pieces.append(" ")
        elif child.type not in {
            "link_open",
            "link_close",
            "em_open",
            "em_close",
            "strong_open",
            "strong_close",
        }:
            raise ValueError("invalid_file")
    return "".join(pieces).strip()


def extent(token: Token) -> Lines:
    if not token.map:
        raise ValueError("invalid_file")
    return Lines(start=token.map[0] + 1, end=token.map[1])


def table(tokens: list[Token], lines: list[str], start: int) -> tuple[Table, int]:
    rows: list[Row] = []
    addresses: dict[int, Lines] = {}
    width = 0
    # CommonMark's optional table extension silently pads or drops surplus
    # cells. Only accept complete rows, with the parser's own pipe escaping.
    for index in range(start + 1, len(tokens)):
        item = tokens[index]
        if item.type == "table_close":
            return Table(rows, row_lines=addresses), index + 1
        if item.type == "tr_open":
            position = extent(item)
            raw = lines[position.start - 1].strip()
            parts = escapedSplit(raw)
            count = len(parts) - int(not parts[0]) - int(not parts[-1])
            width = width or count
            if count != width or count < 1 or position.start != position.end:
                raise ValueError("invalid_file")
            if (len(rows) + 1) * width > 1200:
                raise ValueError("parser_limit")
            addresses[len(rows) + 1] = position
            rows.append((len(rows) + 1, {}))
        elif item.type == "inline":
            row = rows[-1][1]
            row[len(row) + 1] = inline(item)
        elif item.type == "tr_close" and len(rows[-1][1]) != width:
            raise ValueError("invalid_file")
    raise ValueError("invalid_file")


def heading(tokens: list[Token], lines: list[str], index: int) -> tuple[Paragraph, int]:
    token = tokens[index]
    level = int(token.tag[1:])
    span = extent(token)
    title = inline(tokens[index + 1])
    if not title:
        raise ValueError("invalid_file")
    following = index + 3
    # Preserve the existing short, literal ATX heading + lead passage, including
    # its hash and whitespace. Never copy a raw line if parsing hid any syntax.
    if token.markup.startswith("#") and not token.level and following + 2 < len(tokens):
        opening = tokens[following]
        if opening.type == "paragraph_open" and not opening.level:
            body = extent(opening)
            label = lines[span.start - 1]
            lead = lines[body.start - 1]
            if (
                body.start == body.end
                and body.start - span.end in {1, 2}
                and label == token.markup + " " + title
                and all(not line for line in lines[span.end : body.start - 1])
                and len(label) + len(lead) <= 548
                and inline(tokens[following + 1]) == lead
            ):
                text = "\n".join(lines[span.start - 1 : body.end])
                return Paragraph(
                    text, "heading", level, Lines(start=span.start, end=body.end), title
                ), following + 3
    return Paragraph(title, "heading", level, span), following


def parts(text: str) -> Iterator[Paragraph | Table]:
    if len(text) > 2 * MAX_CHARS:
        raise ValueError("parser_limit")
    if text.lstrip().startswith(("%PDF-", "%!PS-Adobe-", "{\\rtf")):
        raise ValueError("invalid_file")
    lines = text.split("\n")
    header = metadata(lines)
    lines[:header] = [""] * header
    tokens = parser().parse("\n".join(lines))
    if len(tokens) + sum(len(t.children or []) for t in tokens) > 100000:
        raise ValueError("parser_limit")
    index = depth = quotes = 0
    while index < len(tokens):
        token = tokens[index]
        kind = token.type
        if token.level >= 18:
            raise ValueError("parser_limit")
        if kind == "heading_open":
            title, index = heading(tokens, lines, index)
            yield title
            continue
        if kind == "table_open":
            if token.level:
                raise ValueError("invalid_file")
            grid, index = table(tokens, lines, index)
            yield grid
            continue
        if kind == "html_block":
            if not COMMENT.fullmatch(token.content.strip()):
                raise ValueError("invalid_file")
        elif kind in {"bullet_list_open", "ordered_list_open"}:
            depth += 1
        elif kind in {"bullet_list_close", "ordered_list_close"}:
            depth -= 1
        elif kind == "blockquote_open":
            quotes += 1
        elif kind == "blockquote_close":
            quotes -= 1
        elif kind == "inline":
            role: WordRole = "list" if depth else "quote" if quotes else "paragraph"
            yield Paragraph(
                inline(token), role, depth or None, extent(tokens[index - 1])
            )
        elif kind in {"code_block", "fence"}:
            span = extent(token)
            if kind == "fence":
                last = lines[span.end - 1].lstrip(" \t>").rstrip()
                if (
                    span.end <= span.start
                    or len(last) < len(token.markup)
                    or set(last) != {token.markup[0]}
                ):
                    raise ValueError("invalid_file")
            yield Paragraph(token.content.rstrip("\n"), "code", lines=span)
        index += 1


def chunks(text: str) -> Iterator[Chunk]:
    for part in ordered(parts(text)):
        assert isinstance(part, Chunk)
        yield part
