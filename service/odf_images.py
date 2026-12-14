"""Read the current OpenDocument page, with drawing order distinct from navigation."""

from collections.abc import Iterator
from dataclasses import dataclass
from functools import partial
from xml.etree.ElementTree import Element
from zipfile import ZipFile

from service import odf, slides
from service import odf_drawing as drawing
from service.odf import DRAW, OFFICE, PRES, TABLE, TEXT
from service.packages import part
from service.sheet_issues import SheetIssues
from service.slide_images import FULL, Layout, Shape, intersection


def hide(roots: list[Element], page: Element) -> bool:
    styles = odf.hidden_styles(roots)
    layers = {
        layer.get(DRAW + "name")
        for tree in roots
        for layer in tree.iter(DRAW + "layer")
        if layer.get(DRAW + "name")
        and layer.get(DRAW + "display") in ("none", "printer")
    }

    def hidden(child: Element) -> bool:
        return (
            child.get(DRAW + "layer") in layers
            or child.get(PRES + "visibility", "visible") != "visible"
            or child.get(DRAW + "display") in ("none", "printer")
            or any(
                child.get(key + "style-name") in styles
                for key in (PRES, DRAW, TABLE, TEXT)
            )
        )

    if hidden(page):
        return True
    # Impress stores a drawing preview after each native table. Remove it
    # before visibility filtering so a hidden table cannot expose a fallback.
    for frame in page.iter(DRAW + "frame"):
        tables = frame.findall(TABLE + "table")
        if not tables:
            continue
        if len(tables) != 1:
            raise ValueError("invalid_file")
        for picture in frame.findall(DRAW + "image"):
            if list(frame).index(picture) < list(frame).index(tables[0]):
                raise ValueError("invalid_file")
            frame.remove(picture)
    odf.visible(page)
    for parent in page.iter():
        for child in list(parent):
            if hidden(child):
                if child.tag in (TABLE + "table-column", TABLE + "table-row"):
                    child.set(TABLE + "visibility", "collapse")
                elif child.tag == TABLE + "table-cell":
                    child.tag = TABLE + "covered-table-cell"
                else:
                    parent.remove(child)
    return False


@dataclass
class Drawing:
    archive: ZipFile
    styles: drawing.Styles
    number: int
    issues: SheetIssues
    extent: tuple[float, float] | None
    pictures: bool

    def shapes(
        self, container: Element, parent: tuple[int, ...] = ()
    ) -> Iterator[Shape]:
        if len(parent) > 32:
            raise ValueError("parser_limit")
        order = odf.navigation(container)
        if len(order) > 1200:
            raise ValueError("parser_limit")
        indices = {
            node: int(node.get(DRAW + "z-index", str(i)))
            for i, node in enumerate(container)
        }
        if self.pictures:
            explicit = sum(DRAW + "z-index" in node.attrib for node in order)
            selected = {indices[node] for node in order}
            if (
                explicit not in (0, len(order))
                or len(selected) != len(order)
                or any(index < 0 for index in selected)
            ):
                raise ValueError("invalid_file")
        for node in order:
            layer = parent + (indices[node],)
            if DRAW + "transform" in node.attrib and self.pictures:
                raise ValueError("invalid_file")
            if node.tag == DRAW + "g":
                yield from self.shapes(node, layer)
                continue
            bounds = (
                drawing.position(node, self.extent)
                if self.extent and DRAW + "transform" not in node.attrib
                else None
            )
            if bounds is not None and not intersection(FULL, bounds):
                continue
            if node.find(DRAW + "image") is not None:
                props = drawing.properties(self.styles, node)
                yield Shape(bounds, drawing.embedded(self.archive, node, props), layer)
                continue
            if (
                node.find(".//" + DRAW + "image") is not None
                or node.tag == DRAW + "image"
            ):
                raise ValueError("invalid_file")
            if node.tag in (TEXT + "p", TEXT + "h"):
                yield Shape(bounds, "".join(node.itertext()), layer)
                continue
            for table in (
                [node] if node.tag == TABLE + "table" else node.findall(TABLE + "table")
            ):
                if table.get(TABLE + "display", "true") == "true":
                    yield Shape(
                        bounds,
                        slides.Table(
                            partial(odf.rows, table, self.issues, self.number)
                        ),
                        layer,
                    )
            if node.tag.startswith(DRAW):
                text = node.find(DRAW + "text-box")
                # Keep empty drawings too. Their bounds can cover a picture.
                yield Shape(
                    bounds, odf.slide_text(text if text is not None else node), layer
                )


def layout(archive: ZipFile, number: int) -> Layout:
    root, body = odf.checked_document(archive, "odp")
    pages = body.findall(DRAW + "page")
    total = len(pages)
    if total > 300:
        raise ValueError("parser_limit")
    if not 1 <= number <= total:
        raise ValueError("invalid_file")
    page = pages[number - 1]
    roots = [root]
    if "styles.xml" in archive.namelist():
        roots.append(part(archive, "styles.xml", OFFICE + "document-styles"))
    if hide(roots, page):
        return Layout(number, total, (1, 1), [])
    pictures = page.find(".//" + DRAW + "image") is not None
    size = (1, 1)
    extent = None
    if pictures or DRAW + "master-page-name" in page.attrib and len(roots) > 1:
        extent = drawing.dimensions(roots, page)
        w, h = extent
        scale = 2600 / max(w, h)
        size = (max(1, round(w * scale)), max(1, round(h * scale)))
    styles = (
        drawing.style_index(x for tree in roots for x in tree.iter())
        if pictures
        else {}
    )
    drawing_page = Drawing(archive, styles, number, SheetIssues(), extent, pictures)
    shown: list[Shape] = []
    for shape in drawing_page.shapes(page):
        if len(shown) >= 1200:
            raise ValueError("parser_limit")
        shown.append(shape)
    return Layout(number, total, size, shown, drawing_page.issues)
