"""Static evidence blocks from the visible nodes of a single source document."""

import re
from collections.abc import Iterator

from service import web_tree
from service.blocks import Chunk, Lines, WordRole
from service.segments import Row
from service.web_tree import Element, Text
from service.word_blocks import Paragraph, Table, ordered

HEADINGS = {f"h{i}" for i in range(1, 7)}
FLOW = (
    web_tree.PARAGRAPH_BREAKS
    | HEADINGS
    | {
        "html",
        "body",
        "li",
        "dd",
        "dt",
        "details",
        "summary",
        "figcaption",
        "figure",
        "caption",
        "center",
    }
)
TABLE = {"tr", "thead", "tbody", "tfoot", "td", "th", "colgroup", "col"}


def line(text: str) -> str:
    return re.sub(r"[ \t\r\n\f]+", " ", text)


def as_text(node: Element, *, formatted: bool = False) -> Iterator[str]:
    for child in node.children:
        if isinstance(child, Text):
            yield child.value if formatted else line(child.value)
        elif not child.visible:
            continue
        elif child.tag == "table":
            raise ValueError("invalid_file")
        elif child.tag in {"br", "hr"}:
            yield "\n"
        else:
            if child.tag in FLOW:
                yield "\n"
            yield from as_text(child, formatted=formatted)
            if child.tag in FLOW:
                yield "\n"


def text(node: Element) -> str:
    return "".join(as_text(node)).strip()


def table_rows(node: Element) -> Iterator[Element]:
    for item in node.elements():
        if not item.visible:
            continue
        if item.tag == "tr":
            yield item
        elif item.tag in {"thead", "tbody", "tfoot"}:
            for row in item.elements():
                if row.visible:
                    if row.tag != "tr":
                        raise ValueError("invalid_file")
                    yield row
        elif item.tag != "caption":
            raise ValueError("invalid_file")


def table(node: Element) -> Table:
    width = 0
    addresses: dict[int, Lines] = {}
    rows: list[Row] = []
    for number, row in enumerate(table_rows(node), 1):
        values = {}
        for column, cell in enumerate(row.elements(), 1):
            # Reject shifted headings and spanning or concealed cells. Never
            # pair a visible price with a neighboring product by compression.
            if (
                not cell.visible
                or cell.tag not in {"th", "td"}
                or cell.attrs.get("colspan", "1") != "1"
                or cell.attrs.get("rowspan", "1") != "1"
            ):
                raise ValueError("invalid_file")
            values[column] = text(cell)
        width = width or len(values)
        if not width or width != len(values):
            raise ValueError("invalid_file")
        if number * width > 1200:
            raise ValueError("parser_limit")
        addresses[number] = Lines(start=row.start, end=row.end)
        rows.append((number, values))
    return Table(rows, row_lines=addresses)


def blocks(
    node: Element, depth: int = 0, quote: bool = False
) -> Iterator[Paragraph | Table]:
    if not node.visible:
        return
    tag = node.tag
    span = Lines(start=node.start, end=node.end)
    if tag in HEADINGS:
        title = text(node)
        if not title:
            raise ValueError("invalid_file")
        yield Paragraph(title, "heading", int(tag[1]), span)
        return
    if tag == "pre":
        yield Paragraph("".join(as_text(node, formatted=True)), "code", lines=span)
        return
    if tag == "table":
        for child in node.elements():
            if child.visible and child.tag == "caption":
                yield Paragraph(
                    text(child), lines=Lines(start=child.start, end=child.end)
                )
        yield table(node)
        return
    if tag in {"ul", "ol"}:
        depth += 1
        if depth > 10:
            raise ValueError("parser_limit")
    quote = quote or tag == "blockquote"
    role: WordRole = "list" if depth else "quote" if quote else "paragraph"
    pending: list[str] = []
    first = last = 0

    def flush() -> Iterator[Paragraph]:
        if not pending:
            return
        value = "".join(pending).strip()
        pending.clear()
        if value:
            yield Paragraph(value, role, depth or None, Lines(start=first, end=last))

    for item in node.children:
        if isinstance(item, Text):
            if not pending and not item.value.strip():
                continue
            if not pending:
                first = item.line + item.value[
                    : len(item.value) - len(item.value.lstrip())
                ].count("\n")
            if item.value.strip():
                last = item.line + item.value.rstrip().count("\n")
            pending.append(line(item.value))
        elif not item.visible:
            continue
        elif item.tag in TABLE:
            raise ValueError("invalid_file")
        elif item.tag in FLOW:
            yield from flush()
            yield from blocks(item, depth, quote)
        elif item.tag == "br":
            if pending:
                pending.append("\n")
        else:
            inline = "".join(as_text(item))
            if not inline.strip():
                if pending and inline:
                    pending.append(inline)
                continue
            if not pending:
                first = item.start
            last = item.end
            pending.append(inline)
    yield from flush()


def content(root: Element, chapter: int | None = None) -> Iterator[Chunk]:
    for item in ordered(blocks(root), chapter=chapter):
        assert isinstance(item, Chunk)
        yield item


def html(text: str) -> Iterator[Chunk]:
    yield from content(web_tree.html(text))
