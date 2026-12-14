"""Read the current WordprocessingML story and only the notes cited by visible runs."""

import re
from collections.abc import Iterator
from xml.etree.ElementTree import Element
from zipfile import ZipFile

from service import word_drawing
from service.ooxml import REL, W
from service.packages import part, valid_path
from service.segments import MAX_COL, Row
from service.word_blocks import Graphic, Paragraph, Part, Table


def value(node: Element, path: str) -> str | None:
    item = node.find(path)
    return item.get(W + "val") if item is not None else None


def enabled(node: Element, path: str) -> bool:
    return any(
        item.get(W + "val", "1").lower() not in ("0", "false", "off")
        for item in node.findall(path)
    )


def hidden(node: Element) -> bool:
    return any(
        enabled(node, W + "rPr/" + W + name)
        for name in ("vanish", "webHidden", "specVanish")
    )


def related(archive: ZipFile) -> dict[str, Element]:
    files: dict[str, Element] = {}
    names = {"footnotes", "endnotes", "styles"}
    path = "word/_rels/document.xml.rels"
    if path in archive.namelist():
        ids: set[str] = set()
        for link in part(archive, path):
            key = link.attrib["Id"]
            if key in ids:
                raise ValueError("invalid_file")
            ids.add(key)
            relationship = link.get("Type", "")
            if not relationship.startswith(REL + "/"):
                continue
            kind = relationship.removeprefix(REL + "/")
            if kind not in names:
                continue
            target = link.attrib["Target"]
            name = target[1:] if target.startswith("/") else "word/" + target
            if (
                kind in files
                or link.get("TargetMode", "Internal") != "Internal"
                or not valid_path(name)
                or not name.startswith("word/")
                or not name.endswith(".xml")
            ):
                raise ValueError("invalid_file")
            files[kind] = part(archive, name, W + kind)
    if "word/styles.xml" in archive.namelist() and "styles" not in files:
        raise ValueError("invalid_file")
    return files


class Styles:
    def __init__(self, root: Element | None):
        self.items: dict[str, Element] = {}
        self.defaults: dict[str, str] = {}
        if root is None:
            return
        defaults = root.find(W + "docDefaults/" + W + "rPrDefault")
        if defaults is not None and hidden(defaults):
            raise ValueError("invalid_file")
        for element in root.findall(W + "style"):
            key = element.attrib[W + "styleId"]
            if key in self.items:
                raise ValueError("invalid_file")
            self.items[key] = element
            if element.get(W + "default", "0") in ("1", "true", "on"):
                self.defaults[element.attrib[W + "type"]] = key

    def chain(self, key: str | None, kind: str) -> Iterator[Element]:
        key = key or self.defaults.get(kind)
        visited: set[str] = set()
        while key and key in self.items:
            if key in visited or len(visited) >= 32:
                raise ValueError("invalid_file")
            visited.add(key)
            item = self.items[key]
            if item.get(W + "type") != kind:
                raise ValueError("invalid_file")
            yield item
            key = value(item, W + "basedOn")


def paragraph_type(para: Element, styles: list[Element], name: str) -> Paragraph:
    outline = None
    listing = None
    for item in (para, *styles):
        if outline is None:
            outline = value(item, W + "pPr/" + W + "outlineLvl")
        if listing is None:
            listing = item.find(W + "pPr/" + W + "numPr")
    if outline is not None:
        if not 0 <= int(outline) <= 9:
            raise ValueError("invalid_file")
        if int(outline) < 9:
            return Paragraph("", "heading", int(outline) + 1)
    elif match := re.fullmatch(r"(?:heading|titre)\s*([1-9])", name, re.IGNORECASE):
        return Paragraph("", "heading", int(match[1]))
    if listing is not None and value(listing, W + "numId") != "0":
        return Paragraph("", "list", int(value(listing, W + "ilvl") or "0") + 1)
    return Paragraph("")


def current(parent: Element, depth: int = 0) -> Iterator[Element]:
    if depth > 32:
        raise ValueError("parser_limit")
    for child in parent:
        if child.tag in {
            W + "hyperlink",
            W + "smartTag",
            W + "ins",
            W + "moveTo",
            W + "customXml",
            W + "sdtContent",
        }:
            yield from current(child, depth + 1)
        elif child.tag == W + "sdt":
            content = child.find(W + "sdtContent")
            if (
                content is not None
                and child.find(W + "sdtPr/" + W + "showingPlcHdr") is None
            ):
                yield from current(content, depth + 1)
        else:
            yield child


class Story:
    def __init__(self, archive: ZipFile):
        self.archive = archive
        self.supports_wps = False
        parts = related(archive)
        self.styles = Styles(parts.get("styles"))
        self.notes: dict[tuple[str, int], Element] = {}
        for name in ("footnote", "endnote"):
            group = parts.get(name + "s")
            if group is not None:
                for note in group.findall(W + name):
                    if note.get(W + "type", "normal") != "normal":
                        continue
                    key = (name, int(note.attrib[W + "id"]))
                    if key in self.notes:
                        raise ValueError("invalid_file")
                    self.notes[key] = note
        self.fields = 0

    def paragraph(
        self, para: Element, *, note: bool = False
    ) -> Iterator[Paragraph | Graphic]:
        name = value(para, W + "pPr/" + W + "pStyle") or ""
        styles = list(self.styles.chain(name, "paragraph"))
        private = any(hidden(style) for style in styles)
        kind_info = paragraph_type(para, styles, name)
        text: list[str] = []
        refs: list[tuple[str, int]] = []
        for run in current(para):
            if run.tag.endswith("}AlternateContent"):
                raise ValueError("invalid_file")
            if run.tag != W + "r":
                continue
            key = value(run, W + "rPr/" + W + "rStyle")
            invisible = (
                private
                or hidden(run)
                or any(hidden(s) for s in list(self.styles.chain(key, "character")))
            )
            for item in run:
                # A field's cached result can point to a different file.
                # Track boundaries even inside hidden runs and across paragraphs.
                if item.tag == W + "fldChar":
                    kind = item.attrib[W + "fldCharType"]
                    if kind == "begin":
                        self.fields += 1
                    elif not self.fields or kind not in ("separate", "end"):
                        raise ValueError("invalid_file")
                    elif kind == "end":
                        self.fields -= 1
                elif self.fields or invisible:
                    continue
                elif item.tag == word_drawing.MC + "AlternateContent":
                    if not self.supports_wps:
                        word_drawing.verify_choice(self.archive)
                        self.supports_wps = True
                    item = word_drawing.selected(item)
                if item.tag == W + "drawing":
                    graphic = word_drawing.word(self.archive, item)
                    if graphic:
                        if note or kind_info.role == "heading":
                            raise ValueError("invalid_file")
                        if text:
                            yield Paragraph(
                                "".join(text), kind_info.role, kind_info.level
                            )
                            text = []
                        yield graphic
                elif item.tag in {W + "object", W + "pict"} or item.tag.endswith(
                    "}AlternateContent"
                ):
                    raise ValueError("invalid_file")
                elif item.tag == W + "t":
                    text.append(item.text or "")
                elif item.tag in {W + "br", W + "cr", W + "tab", W + "noBreakHyphen"}:
                    text.append(
                        {W + "tab": "\t", W + "noBreakHyphen": "‑"}.get(item.tag, "\n")
                    )
                elif item.tag in {W + "footnoteReference", W + "endnoteReference"}:
                    if note:
                        raise ValueError("invalid_file")
                    refs.append(
                        (
                            "footnote"
                            if item.tag == W + "footnoteReference"
                            else "endnote",
                            int(item.attrib[W + "id"]),
                        )
                    )
        yield Paragraph("".join(text), kind_info.role, kind_info.level)
        for ref in refs:
            if ref not in self.notes or self.fields:
                raise ValueError("invalid_file")
            for child in current(self.notes[ref]):
                if child.tag == W + "p":
                    for line in self.paragraph(child, note=True):
                        if isinstance(line, Graphic):
                            raise TypeError("invalid_file")
                        yield Paragraph(
                            line.text, "footnote" if ref[0] == "footnote" else "endnote"
                        )
            if self.fields:
                raise ValueError("invalid_file")

    def rows(self, table: Element) -> Iterator[Row]:
        key = value(table, W + "tblPr/" + W + "tblStyle")
        if any(
            hidden(s) or any(hidden(c) for c in s.findall(W + "tblStylePr"))
            for s in self.styles.chain(key, "table")
        ):
            raise ValueError("invalid_file")
        number = 0
        for row in current(table):
            if row.tag != W + "tr":
                continue
            number += 1
            if (
                enabled(row, W + "trPr/" + W + "hidden")
                or row.find(W + "trPr/" + W + "del") is not None
            ):
                continue
            values: dict[int, str] = {}
            col = 1 + int(value(row, W + "trPr/" + W + "gridBefore") or "0")
            for cell in current(row):
                if cell.tag != W + "tc":
                    continue
                width = int(value(cell, W + "tcPr/" + W + "gridSpan") or "1")
                if col < 1 or width < 1 or col + width > MAX_COL + 1:
                    raise ValueError("parser_limit")
                if cell.find(W + "tcPr/" + W + "cellDel") is None and all(
                    merge.get(W + "val") == "restart"
                    for tag in ("hMerge", "vMerge")
                    for merge in cell.findall(W + "tcPr/" + W + tag)
                ):
                    lines: list[str] = []
                    for child in current(cell):
                        if child.tag == W + "tbl":
                            raise ValueError("invalid_file")
                        if child.tag == W + "p":
                            for p in self.paragraph(child):
                                if isinstance(p, Graphic):
                                    raise TypeError("invalid_file")
                                lines.append(p.text)
                    values[col] = "\n".join(lines)
                col += width
            yield number, values

    def read(self, root: Element) -> Iterator[Part]:
        bodies = root.findall(W + "body")
        if len(bodies) != 1:
            raise ValueError("invalid_file")
        for child in current(bodies[0]):
            if child.tag == W + "p":
                yield from self.paragraph(child)
            elif child.tag == W + "tbl":
                yield Table(self.rows(child))
        if self.fields:
            raise ValueError("invalid_file")
