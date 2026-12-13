"""Office Open XML reading order comes from relationships, never ZIP entry names."""

import re
from collections.abc import Iterator
from xml.etree.ElementTree import Element
from zipfile import ZipFile

from service import excel
from service.blocks import CellIssueKind, Chunk
from service.packages import part, valid_path
from service.segments import MAX_COL, Block, Row, cells, sheet_name, split
from service.sheet_issues import SheetIssues

NS = "http://schemas.openxmlformats.org/"
W = "{" + NS + "wordprocessingml/2006/main}"
S = "{" + NS + "spreadsheetml/2006/main}"
P = "{" + NS + "presentationml/2006/main}"
A = "{" + NS + "drawingml/2006/main}"
REL = NS + "officeDocument/2006/relationships"
MAIN = {
    "docx": ("word/document.xml", "wordprocessingml.document"),
    "xlsx": ("xl/workbook.xml", "spreadsheetml.sheet"),
    "pptx": ("ppt/presentation.xml", "presentationml.presentation"),
}


def open_xml(archive: ZipFile, fmt: str) -> Iterator[Chunk]:
    name, media = MAIN[fmt]
    types = part(archive, "[Content_Types].xml")
    expected = "application/vnd.openxmlformats-officedocument." + media + ".main+xml"
    if any("macroenabled" in item.get("ContentType", "").lower() for item in types) or [
        item.get("PartName") for item in types if item.get("ContentType") == expected
    ] != ["/" + name]:
        raise ValueError("invalid_file")
    if fmt == "docx":
        yield from document(part(archive, name, W + "document"))
    elif fmt == "xlsx":
        issues = SheetIssues()
        yield from issues.extract(
            workbook(archive, part(archive, name, S + "workbook"), issues)
        )
    else:
        yield from presentation(archive, part(archive, name, P + "presentation"))


def relationships(archive: ZipFile, base: str, kind: str) -> dict[str, str]:
    folder, name = base.split("/")
    links = part(archive, folder + "/_rels/" + name + ".rels")
    targets: dict[str, str] = {}
    for rel in links:
        if rel.get("Type") != REL + "/" + kind:
            continue
        target = rel.attrib["Target"]
        key = rel.attrib["Id"]
        path = target[1:] if target.startswith("/") else folder + "/" + target
        if (
            key in targets
            or rel.get("TargetMode", "Internal") != "Internal"
            or not valid_path(path)
            or not path.startswith(folder + "/" + kind + "s/")
            or not path.endswith(".xml")
        ):
            raise ValueError("invalid_file")
        targets[key] = path
    return targets


def strip_nodes(root: Element, tags: set[str], hidden_tag: str) -> None:
    for container in root.iter():
        for child in list(container):
            if child.tag in tags or child.find(hidden_tag) is not None:
                container.remove(child)


def document(root: Element) -> Iterator[Chunk]:
    strip_nodes(root, {W + "del", W + "moveFrom"}, W + "rPr/" + W + "vanish")
    section = None
    paragraphs: list[str] = []
    for paragraph in root.iter(W + "p"):
        line = "".join(
            node.text or ""
            if node.tag == W + "t"
            else "\t"
            if node.tag == W + "tab"
            else "\n"
            for node in paragraph.iter()
            if node.tag in (W + "t", W + "tab", W + "br")
        )
        style = paragraph.find(W + "pPr/" + W + "pStyle")
        if style is not None and style.get(W + "val", "").lower().startswith(
            ("heading", "titre")
        ):
            yield from split(Block("\n".join(paragraphs), section))
            paragraphs = []
            section = line
        paragraphs.append(line)
    yield from split(Block("\n".join(paragraphs), section))


def rich_text(node: Element) -> str:
    return "".join(text.text or "" for text in node.iter(S + "t"))


def xlsx_value(cell: Element, shared: list[str], code: str, mac: bool) -> str:
    kind = cell.get("t", "n")
    value = cell.findtext(S + "v") or ""
    if kind == "inlineStr":
        return excel.visible_text(rich_text(cell), code)
    if kind == "s":
        if not value.isdecimal():
            raise ValueError("invalid_file")
        return excel.visible_text(shared[int(value)], code)
    if kind == "b" and value in ("0", "1"):
        return excel.visible_text("TRUE" if value == "1" else "FALSE", code)
    if kind == "n":
        return excel.formatted(value, code, mac)
    return excel.visible_text(value, code)


def cell_style(cell: Element, styles: list[str], fallback: str) -> str:
    index = cell.get("s", fallback)
    if not index.isdecimal() or int(index) >= len(styles):
        raise ValueError("invalid_file")
    return styles[int(index)]


def xlsx_rows(
    root: Element,
    shared: list[str],
    styles: list[str],
    mac: bool,
    name: str,
    issues: SheetIssues,
) -> Iterator[Row]:
    hidden: set[int] = set()
    columns: dict[int, str] = {}
    for col in root.iter(S + "col"):
        lower, upper = int(col.attrib["min"]), int(col.attrib["max"])
        if not 1 <= lower <= upper <= MAX_COL:
            raise ValueError("invalid_file")
        area = range(lower, upper + 1)
        if col.get("hidden") in ("1", "true") or float(col.get("width", "1")) <= 0:
            hidden.update(area)
        if "style" in col.attrib:
            columns.update(dict.fromkeys(area, col.attrib["style"]))
    row_number = 0
    for row in root.findall(S + "sheetData/" + S + "row"):
        previous = row_number
        row_number = int(row.get("r", str(previous + 1)))
        if row_number <= previous:
            raise ValueError("invalid_file")
        if row.get("hidden") in ("1", "true") or float(row.get("ht", "1")) <= 0:
            continue
        values: dict[int, str] = {}
        absent: dict[int, CellIssueKind] = {}
        index = 0
        for cell in row.findall(S + "c"):
            reference = cell.get("r")
            if reference is not None:
                match = re.fullmatch(r"([A-Z]{1,3})([1-9]\d{0,6})", reference)
                if not match or int(match[2]) != row_number:
                    raise ValueError("invalid_file")
                position = 0
                for letter in match[1]:
                    position = position * 26 + ord(letter) - 64
                if position <= index:
                    raise ValueError("invalid_file")
                index = position
            else:
                index += 1
            if index > MAX_COL:
                raise ValueError("parser_limit")
            if index not in hidden:
                fallback = row.get("s", columns.get(index, "0"))
                code = cell_style(cell, styles, fallback)
                if cell.get("t") == "e":
                    if excel.visible_text("error", code):
                        absent[index] = "error"
                elif cell.find(S + "f") is not None and not cell.findtext(S + "v"):
                    if excel.visible_text("missing", code):
                        absent[index] = "missing"
                else:
                    values[index] = xlsx_value(cell, shared, code, mac)
        issues.record(name, row_number, absent)
        yield row_number, values


def workbook(archive: ZipFile, root: Element, issues: SheetIssues) -> Iterator[Chunk]:
    references = relationships(archive, "xl/workbook.xml", "worksheet")
    props = root.find(S + "workbookPr")
    mac = props is not None and props.get("date1904") in ("1", "true")
    styles = [""]
    if "xl/styles.xml" in archive.namelist():
        content = part(archive, "xl/styles.xml", S + "styleSheet")
        codes = excel.BUILTIN.copy()
        for item in content.findall(S + "numFmts/" + S + "numFmt"):
            codes[int(item.attrib["numFmtId"])] = item.attrib["formatCode"]
        styles = [
            codes.get(int(xf.get("numFmtId", "0")), "")
            for xf in content.findall(S + "cellXfs/" + S + "xf")
        ] or [""]
    shared: list[str] = []
    if "xl/sharedStrings.xml" in archive.namelist():
        strings = part(archive, "xl/sharedStrings.xml", S + "sst")
        shared = [rich_text(node) for node in strings.findall(S + "si")]
    names: set[str] = set()
    for sheet in root.findall(S + "sheets/" + S + "sheet"):
        sheet_name(sheet.attrib["name"], names)
        if sheet.get("state", "visible") != "visible":
            continue
        key = sheet.attrib["{" + REL + "}id"]
        data = part(archive, references[key], S + "worksheet")
        name = sheet.attrib["name"]
        yield from cells(xlsx_rows(data, shared, styles, mac, name, issues), name)


def presentation(archive: ZipFile, root: Element) -> Iterator[Chunk]:
    references = relationships(archive, "ppt/presentation.xml", "slide")
    for number, slide in enumerate(root.findall(P + "sldIdLst/" + P + "sldId"), 1):
        if number > 300:
            raise ValueError("parser_limit")
        key = slide.attrib["{" + REL + "}id"]
        content = part(archive, references[key], P + "sld")
        if content.get("show") in ("0", "false"):
            continue
        for node in content.iter():
            for child in list(node):
                if any(
                    prop.get("hidden") in ("1", "true")
                    for meta in child
                    if meta.tag.startswith(P + "nv")
                    for prop in meta.findall(P + "cNvPr")
                ):
                    node.remove(child)
        lines = [
            "".join(t.text or "" for t in p.iter(A + "t"))
            for p in content.iter(A + "p")
        ]
        if lines:
            yield from split(Block("\n".join(lines), lines[0], slide=number))
