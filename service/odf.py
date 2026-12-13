"""OpenDocument text, spreadsheets and slides. Empty repetitions cost O(1)."""

from collections.abc import Iterator
from xml.etree.ElementTree import Element
from zipfile import ZipFile

from service.blocks import Chunk
from service.packages import part
from service.segments import MAX_COL, MAX_ROW, Block, Row, cells, sheet_name, split


def ns(kind: str) -> str:
    return "{urn:oasis:names:tc:opendocument:xmlns:" + kind + ":1.0}"


OFFICE = ns("office")
TABLE = ns("table")
DRAW = ns("drawing")
STYLE = ns("style")
TEXT = ns("text")
PRES = ns("presentation")
MEDIA = {"odt": "text", "odp": "presentation", "ods": "spreadsheet"}


def count(element: Element, attribute: str, limit: int) -> int:
    value = int(element.get(attribute, "1"))
    if not 1 <= value <= limit:
        raise ValueError("parser_limit")
    return value


def rows(table: Element) -> Iterator[Row]:
    hidden: set[int] = set()
    start = 1
    for col in table.iter(TABLE + "table-column"):
        end = start + count(col, TABLE + "number-columns-repeated", MAX_COL)
        if end > MAX_COL + 1:
            raise ValueError("parser_limit")
        if col.get(TABLE + "visibility", "visible") != "visible":
            hidden.update(range(start, end))
        start = end
    number = 1
    for row in table.iter(TABLE + "table-row"):
        stop = number + count(row, TABLE + "number-rows-repeated", MAX_ROW)
        if stop > MAX_ROW + 1:
            raise ValueError("parser_limit")
        if row.get(TABLE + "visibility", "visible") == "visible":
            values: dict[int, str] = {}
            start = 1
            for cell in row:
                if cell.tag not in (TABLE + "table-cell", TABLE + "covered-table-cell"):
                    continue
                end = start + count(cell, TABLE + "number-columns-repeated", MAX_COL)
                if end > MAX_COL + 1:
                    raise ValueError("parser_limit")
                if cell.tag == TABLE + "table-cell":
                    value = "\n".join(
                        "".join(p.itertext()) for p in cell.findall(TEXT + "p")
                    )
                    if not value:
                        value = cell.get(OFFICE + "value", "") or cell.get(
                            OFFICE + "date-value", ""
                        )
                    if value.strip():
                        values.update(
                            (c, value) for c in range(start, end) if c not in hidden
                        )
                start = end
            if values:
                for index in range(number, stop):
                    yield index, values
        number = stop


def visible(body: Element) -> None:
    excluded = {
        OFFICE + "annotation",
        PRES + "notes",
        TEXT + "tracked-changes",
        TEXT + "hidden-text",
        TEXT + "hidden-paragraph",
        OFFICE + "scripts",
    }
    for parent in body.iter():
        for child in list(parent):
            if (
                child.tag in excluded
                or child.get(TEXT + "display") == "none"
                or child.get(DRAW + "display") in ("none", "printer")
            ):
                parent.remove(child)
            elif child.tag == TEXT + "s":
                child.text = " " * count(child, TEXT + "c", 1024)
            elif child.tag == TEXT + "tab":
                child.text = "\t"
            elif child.tag == TEXT + "line-break":
                child.text = "\n"


def open_document(archive: ZipFile, fmt: str) -> Iterator[Chunk]:
    media = MEDIA[fmt]
    if (
        archive.read("mimetype")
        != ("application/vnd.oasis.opendocument." + media).encode()
    ):
        raise ValueError("invalid_file")
    if "META-INF/manifest.xml" in archive.namelist():
        manifest = part(archive, "META-INF/manifest.xml")
        if any(node.tag.endswith("}encryption-data") for node in manifest.iter()):
            raise ValueError("encrypted")
    root = part(archive, "content.xml", OFFICE + "document-content")
    body = root.find(OFFICE + "body/" + OFFICE + media)
    if body is None:
        raise ValueError("invalid_file")
    visible(body)
    if fmt == "ods":
        hidden = {
            s.get(STYLE + "name")
            for s in root.iter(STYLE + "style")
            if any(
                prop.get(TABLE + "display") == "false"
                for prop in s.findall(STYLE + "table-properties")
            )
        }
        names: set[str] = set()
        for table in body.findall(TABLE + "table"):
            sheet_name(table.attrib[TABLE + "name"], names)
            if (
                table.get(TABLE + "display") != "false"
                and table.get(TABLE + "style-name") not in hidden
            ):
                yield from cells(rows(table), table.attrib[TABLE + "name"])
    elif fmt == "odp":
        for number, page in enumerate(body.findall(DRAW + "page"), 1):
            if number > 300:
                raise ValueError("parser_limit")
            if page.get(PRES + "visibility") == "hidden":
                continue
            content = "\n".join("".join(p.itertext()) for p in page.iter(TEXT + "p"))
            yield from split(Block(content, page.get(DRAW + "name"), slide=number))
    else:
        section = None
        paragraphs: list[str] = []
        for p in body.iter():
            if p.tag in (TEXT + "p", TEXT + "h"):
                paragraph = "".join(p.itertext())
                if p.tag == TEXT + "h":
                    yield from split(Block("\n".join(paragraphs), section))
                    section = paragraph
                    paragraphs = []
                paragraphs.append(paragraph)
        yield from split(Block("\n".join(paragraphs), section))
