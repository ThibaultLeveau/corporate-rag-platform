"""OpenDocument text, spreadsheets and slides. Empty repetitions cost O(1)."""

from collections.abc import Iterator
from functools import partial
from xml.etree.ElementTree import Element
from zipfile import ZipFile

from service import slides
from service.blocks import CellIssueKind, Chunk
from service.packages import part
from service.segments import MAX_COL, MAX_ROW, Block, Row, cells, sheet_name, split
from service.sheet_issues import SheetIssues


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


def slide_text(body: Element) -> str:
    return "\n".join(
        "".join(p.itertext())
        for child in body
        if child.tag in (TEXT + "p", TEXT + "h", TEXT + "list")
        for p in child.iter()
        if p.tag in (TEXT + "p", TEXT + "h")
    )


def rows(
    table: Element,
    issues: SheetIssues,
    slide: int | None = None,
    block: int | None = None,
) -> Iterator[Row]:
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
            absent: dict[int, CellIssueKind] = {}
            start = 1
            for cell in row:
                if cell.tag not in (TABLE + "table-cell", TABLE + "covered-table-cell"):
                    continue
                end = start + count(cell, TABLE + "number-columns-repeated", MAX_COL)
                if end > MAX_COL + 1:
                    raise ValueError("parser_limit")
                if cell.tag == TABLE + "table-cell":
                    value = (
                        slide_text(cell)
                        if slide
                        else "\n".join(
                            "".join(p.itertext()) for p in cell.findall(TEXT + "p")
                        )
                    )
                    if not value.strip():
                        value = next(
                            (
                                cell.get(OFFICE + key, "")
                                for key in (
                                    "value",
                                    "date-value",
                                    "boolean-value",
                                    "time-value",
                                    "string-value",
                                )
                                if OFFICE + key in cell.attrib
                            ),
                            "",
                        )
                    formula = TABLE + "formula" in cell.attrib
                    failed = (
                        cell.get(OFFICE + "value-type") == "error"
                        or cell.get(
                            "{urn:org:documentfoundation:names:experimental:calc:xmlns:calcext:1.0}value-type"
                        )
                        == "error"
                        or formula
                        and value.strip().upper()
                        in {
                            "#DIV/0!",
                            "#REF!",
                            "#VALUE!",
                            "#NAME?",
                            "#NUM!",
                            "#N/A",
                            "#NULL!",
                        }
                    )
                    if failed or formula and not value.strip():
                        for c in range(start, end):
                            if c not in hidden:
                                absent[c] = "error" if failed else "missing"
                    elif value.strip():
                        values.update(
                            (c, value) for c in range(start, end) if c not in hidden
                        )
                start = end
            issues.record(
                str(slide) if slide else table.attrib[TABLE + "name"],
                number,
                absent,
                repeats=stop - number,
                slide=slide,
                block=block,
            )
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


def sheets(
    body: Element, hidden: set[str | None], issues: SheetIssues
) -> Iterator[Chunk]:
    names: set[str] = set()
    for table in body.findall(TABLE + "table"):
        sheet_name(table.attrib[TABLE + "name"], names)
        if (
            table.get(TABLE + "display") != "false"
            and table.get(TABLE + "style-name") not in hidden
        ):
            yield from cells(rows(table, issues), table.attrib[TABLE + "name"])


def hidden_styles(roots: list[Element]) -> set[str]:
    hidden: set[str] = set()
    parents: dict[str, set[str]] = {}
    for root in roots:
        for style in root.iter(STYLE + "style"):
            name = style.get(STYLE + "name")
            if not name:
                continue
            parent = style.get(STYLE + "parent-style-name")
            if parent:
                parents.setdefault(parent, set()).add(name)
            if any(
                p.get(PRES + "visibility", "visible") != "visible"
                or p.get(TABLE + "display", "true") != "true"
                or p.get(DRAW + "display") in ("none", "printer")
                or p.get(TEXT + "display") == "none"
                for p in style
            ):
                hidden.add(name)
    pending = list(hidden)
    while pending:
        for name in parents.get(pending.pop(), set()):
            if name not in hidden:
                hidden.add(name)
                pending.append(name)
    return hidden


def navigation(group: Element) -> list[Element]:
    # The explicit keyboard sequence can differ from drawing order.
    items = [
        x
        for x in group
        if x.tag.startswith(DRAW) or x.tag in (TEXT + "p", TEXT + "h", TABLE + "table")
    ]
    raw = group.get(DRAW + "nav-order")
    if raw is None:
        return items
    by_id = {
        x.get("{http://www.w3.org/XML/1998/namespace}id") or x.get(DRAW + "id"): x
        for x in items
    }
    order = raw.split()
    if (
        None in by_id
        or len(by_id) != len(items)
        or len(order) != len(by_id)
        or set(order) != set(by_id)
    ):
        raise ValueError("invalid_file")
    return [by_id[key] for key in order]


def slide_items(
    container: Element, issues: SheetIssues, number: int, depth: int = 0
) -> Iterator[str | slides.Table]:
    if depth > 32:
        raise ValueError("parser_limit")
    for element in navigation(container):
        if element.tag == DRAW + "g":
            yield from slide_items(element, issues, number, depth + 1)
        elif (
            element.tag == TABLE + "table"
            and element.get(TABLE + "display", "true") == "true"
        ):
            yield slides.Table(partial(rows, element, issues, number))
        elif element.tag in (TEXT + "p", TEXT + "h"):
            yield "".join(element.itertext())
        elif element.tag.startswith(DRAW):
            for table in element.findall(TABLE + "table"):
                if table.get(TABLE + "display", "true") == "true":
                    yield slides.Table(partial(rows, table, issues, number))
            # Do not interpret text from annotations or image/diagram fallbacks.
            text = element.find(DRAW + "text-box")
            body = text if text is not None else element
            yield slide_text(body)


def presentation(
    archive: ZipFile, root: Element, body: Element, issues: SheetIssues
) -> Iterator[Chunk]:
    roots = [root]
    if "styles.xml" in archive.namelist():
        roots.append(part(archive, "styles.xml", OFFICE + "document-styles"))
    styles = hidden_styles(roots)
    layers = {
        layer.get(DRAW + "name")
        for tree in roots
        for layer in tree.iter(DRAW + "layer")
        if layer.get(DRAW + "name")
        and layer.get(DRAW + "display") in ("none", "printer")
    }
    for number, page in enumerate(body.findall(DRAW + "page"), 1):
        if number > 300:
            raise ValueError("parser_limit")
        if (
            page.get(PRES + "visibility", "visible") != "visible"
            or page.get(DRAW + "style-name") in styles
            or page.get(DRAW + "display") in ("none", "printer")
        ):
            continue
        visible(page)
        for parent in page.iter():
            for child in list(parent):
                if (
                    child.get(DRAW + "layer") in layers
                    or child.get(PRES + "visibility", "visible") != "visible"
                    or any(
                        child.get(key + "style-name") in styles
                        for key in (PRES, DRAW, TABLE, TEXT)
                    )
                ):
                    if child.tag in (TABLE + "table-column", TABLE + "table-row"):
                        child.set(TABLE + "visibility", "collapse")
                    elif child.tag == TABLE + "table-cell":
                        child.tag = TABLE + "covered-table-cell"
                    else:
                        parent.remove(child)
        yield from slides.ordered(number, slide_items(page, issues, number))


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
    if fmt == "odp":
        issues = SheetIssues()
        yield from issues.extract(presentation(archive, root, body, issues))
        return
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
        issues = SheetIssues()
        yield from issues.extract(sheets(body, hidden, issues))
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
