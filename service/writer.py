"""Read the OpenDocument text story. Tail text belongs to the enclosing element."""

from collections.abc import Iterator
from xml.etree.ElementTree import Element
from zipfile import ZipFile

from service import odf_drawing, word_drawing
from service.odf import DRAW, OFFICE, STYLE, TABLE, TEXT, count
from service.packages import part
from service.segments import MAX_COL, MAX_ROW, Row
from service.word_blocks import Graphic, Paragraph, Part, Table


def suppressed(item: Element) -> bool:
    return (
        item.get(TEXT + "display", "true") not in {"true", "always"}
        or item.get(TEXT + "is-hidden") == "true"
        or TEXT + "condition" in item.attrib
        or item.get(TABLE + "visibility", "visible") != "visible"
        or item.get(TABLE + "display") == "false"
    )


class Writer:
    def __init__(self, archive: ZipFile, content: Element):
        self.parents: dict[tuple[str, str], str] = {}
        self.private: set[tuple[str, str]] = set()
        roots = [content]
        if "styles.xml" in archive.namelist():
            roots.append(part(archive, "styles.xml", OFFICE + "document-styles"))
        self.archive = archive
        self.graphics = (
            odf_drawing.style_index(x for tree in roots for x in tree.iter())
            if content.find(".//" + DRAW + "frame") is not None
            else {}
        )
        for root in roots:
            for group in root:
                if group.tag not in (OFFICE + "automatic-styles", OFFICE + "styles"):
                    continue
                for item in group:
                    if item.tag not in (STYLE + "style", STYLE + "default-style"):
                        continue
                    family = item.get(STYLE + "family", "")
                    key = family, item.get(STYLE + "name", "")
                    parent = item.get(STYLE + "parent-style-name", "")
                    if key in self.parents and parent != self.parents[key]:
                        raise ValueError("invalid_file")
                    self.parents[key] = parent
                    if any(suppressed(prop) for prop in item):
                        self.private.add(key)

    def hidden(self, item: Element, family: str) -> bool:
        if suppressed(item) or (family, "") in self.private:
            return True
        prefix = TABLE if family.startswith("table") else TEXT
        name = item.get(prefix + "style-name", "")
        seen: set[str] = set()
        while name:
            if name in seen or len(seen) >= 32:
                raise ValueError("invalid_file")
            if (family, name) in self.private:
                return True
            seen.add(name)
            name = self.parents.get((family, name), "")
        return False

    def inline(
        self, node: Element, notes: list[Element], depth: int = 0
    ) -> Iterator[str | Graphic]:
        if depth > 32:
            raise ValueError("parser_limit")
        yield node.text or ""
        for child in node:
            if not self.hidden(child, "text"):
                if child.tag in {TEXT + "a", TEXT + "span"}:
                    yield from self.inline(child, notes, depth + 1)
                elif child.tag == TEXT + "s":
                    yield " " * count(child, TEXT + "c", 1024)
                elif child.tag == TEXT + "tab":
                    yield "\t"
                elif child.tag == TEXT + "line-break":
                    yield "\n"
                elif child.tag == DRAW + "frame":
                    graphic = word_drawing.writer(self.archive, self.graphics, child)
                    if graphic:
                        yield graphic
                elif child.tag.startswith(DRAW):
                    raise ValueError("invalid_file")
                elif child.tag == TEXT + "note":
                    notes.append(child)
            yield child.tail or ""

    def paragraph(
        self, item: Element, level: int, *, in_note: bool = False
    ) -> Iterator[Paragraph | Graphic]:
        if self.hidden(item, "paragraph") or any(
            True for _ in item.iter(TEXT + "hidden-paragraph")
        ):
            return
        notes: list[Element] = []
        pieces: list[str] = []
        for piece in self.inline(item, notes):
            if isinstance(piece, str):
                pieces.append(piece)
            else:
                if item.tag == TEXT + "h" or in_note:
                    raise ValueError("invalid_file")
                if pieces:
                    yield Paragraph(
                        "".join(pieces), "list" if level else "paragraph", level or None
                    )
                    pieces = []
                yield piece
        line = "".join(pieces)
        if item.tag == TEXT + "h":
            yield Paragraph(line, "heading", count(item, TEXT + "outline-level", 10))
        elif level:
            yield Paragraph(line, "list", level)
        else:
            yield Paragraph(line)
        for note in notes:
            kind = note.get(TEXT + "note-class")
            body = note.find(TEXT + "note-body")
            if in_note or kind not in ("footnote", "endnote") or body is None:
                raise ValueError("invalid_file")
            for child in body:
                if child.tag == TEXT + "p":
                    for part_of_note in self.paragraph(child, 0, in_note=True):
                        if isinstance(part_of_note, Graphic):
                            raise TypeError("invalid_file")
                        yield Paragraph(
                            part_of_note.text,
                            "footnote" if kind == "footnote" else "endnote",
                        )

    def read(self, body: Element, depth: int = 0, level: int = 0) -> Iterator[Part]:
        if depth > 32 or level > 10:
            raise ValueError("parser_limit")
        for item in body:
            if item.tag.startswith(DRAW):
                raise ValueError("invalid_file")
            if item.tag in {TEXT + "h", TEXT + "p"}:
                yield from self.paragraph(item, level)
            elif item.tag in {
                TEXT + "list",
                TEXT + "list-item",
                TEXT + "list-header",
                TEXT + "section",
            }:
                if not self.hidden(item, "section"):
                    yield from self.read(
                        item, depth + 1, level + int(item.tag == TEXT + "list")
                    )
            elif item.tag == TABLE + "table" and not self.hidden(item, "table"):
                yield Table(self.rows(item))

    def axis(self, parent: Element, item: str, depth: int = 0) -> Iterator[Element]:
        if depth > 32:
            raise ValueError("parser_limit")
        for child in parent:
            if child.tag == TABLE + "table-" + item:
                yield child
            elif child.tag in {
                TABLE + "table-" + item + "s",
                TABLE + "table-header-" + item + "s",
                TABLE + "table-" + item + "-group",
            }:
                if suppressed(child):
                    raise ValueError("invalid_file")
                yield from self.axis(child, item, depth + 1)

    def rows(self, table: Element) -> Iterator[Row]:
        if table.findall(".//" + TABLE + "table"):
            raise ValueError("invalid_file")
        hidden: set[int] = set()
        start = 1
        for column in self.axis(table, "column"):
            end = start + count(column, TABLE + "number-columns-repeated", MAX_COL)
            if end > MAX_COL + 1:
                raise ValueError("parser_limit")
            if self.hidden(column, "table-column"):
                hidden.update(range(start, end))
            start = end
        number = 1
        for row in self.axis(table, "row"):
            stop = number + count(row, TABLE + "number-rows-repeated", MAX_ROW)
            if stop > MAX_ROW + 1:
                raise ValueError("parser_limit")
            if not self.hidden(row, "table-row"):
                values: dict[int, str] = {}
                start = 1
                for cell in row:
                    if cell.tag not in (
                        TABLE + "table-cell",
                        TABLE + "covered-table-cell",
                    ):
                        continue
                    end = start + count(
                        cell, TABLE + "number-columns-repeated", MAX_COL
                    )
                    if end > MAX_COL + 1:
                        raise ValueError("parser_limit")
                    if cell.tag == TABLE + "table-cell" and not self.hidden(
                        cell, "table-cell"
                    ):
                        lines: list[str] = []
                        for para in self.read(cell):
                            if not isinstance(para, Paragraph):
                                raise TypeError("invalid_file")
                            lines.append(para.text)
                        value = "\n".join(lines)
                        if value.strip():
                            values.update(
                                (c, value) for c in range(start, end) if c not in hidden
                            )
                    start = end
                if values:
                    for index in range(number, stop):
                        yield index, values
            number = stop
