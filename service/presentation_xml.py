"""Read native PowerPoint text only from visible shapes and cell text bodies."""

from collections.abc import Iterator
from functools import partial
from xml.etree.ElementTree import Element
from zipfile import ZipFile

from service import slides
from service.blocks import Chunk
from service.packages import part
from service.segments import MAX_COL, Row

NS = "http://schemas.openxmlformats.org/"
P = "{" + NS + "presentationml/2006/main}"
A = "{" + NS + "drawingml/2006/main}"
REL = "{" + NS + "officeDocument/2006/relationships}"


def flag(value: str) -> bool:
    if value not in ("0", "1", "false", "true"):
        raise ValueError("invalid_file")
    return value in ("1", "true")


def content(body: Element) -> str:
    lines: list[str] = []
    for paragraph in body.findall(A + "p"):
        words: list[str] = []
        for child in paragraph:
            if child.tag == A + "br":
                words.append("\n")
            elif child.tag in (A + "r", A + "fld"):
                words.append(child.findtext(A + "t") or "")
        lines.append("".join(words))
    return "\n".join(lines)


def grid(table: Element, block: int) -> Iterator[Row]:
    hidden = {
        index
        for index, col in enumerate(table.findall(A + "tblGrid/" + A + "gridCol"), 1)
        if int(col.attrib["w"]) <= 0
    }
    for row_index, row in enumerate(table.findall(A + "tr"), 1):
        values: dict[int, str] = {}
        if int(row.get("h", "1")) <= 0:
            continue
        for column, cell in enumerate(row.findall(A + "tc"), 1):
            if column > MAX_COL:
                raise ValueError("parser_limit")
            if column in hidden or any(
                flag(cell.get(key, "0")) for key in ("hMerge", "vMerge")
            ):
                continue
            body = cell.find(A + "txBody")
            if body is not None:
                values[column] = content(body)
        yield row_index, values


def shapes(tree: Element, depth: int = 0) -> Iterator[str | slides.Table]:
    if depth > 32:
        raise ValueError("parser_limit")
    for item in tree:
        if any(
            flag(prop.get("hidden", "0"))
            for meta in item
            if meta.tag.startswith(P + "nv")
            for prop in meta.findall(P + "cNvPr")
        ):
            continue
        if item.tag == P + "grpSp":
            yield from shapes(item, depth + 1)
        elif item.tag in (P + "sp", P + "cxnSp"):
            body = item.find(P + "txBody")
            if body is not None:
                yield content(body)
        elif item.tag == P + "graphicFrame":
            table = item.find(A + "graphic/" + A + "graphicData/" + A + "tbl")
            if table is not None:
                yield slides.Table(partial(grid, table))


def presentation(
    archive: ZipFile, root: Element, references: dict[str, str]
) -> Iterator[Chunk]:
    seen: set[str] = set()
    for number, slide in enumerate(root.findall(P + "sldIdLst/" + P + "sldId"), 1):
        if number > 300:
            raise ValueError("parser_limit")
        path = references[slide.attrib[REL + "id"]]
        if path in seen:
            raise ValueError("invalid_file")
        seen.add(path)
        page = part(archive, path, P + "sld")
        if not flag(page.get("show", "1")):
            continue
        tree = page.find(P + "cSld/" + P + "spTree")
        if tree is None:
            raise ValueError("invalid_file")
        yield from slides.ordered(number, shapes(tree))
