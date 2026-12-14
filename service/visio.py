"""Read active Visio tabs and draw only the visible page-local scene."""

from collections.abc import Iterator
from xml.etree.ElementTree import Element
from zipfile import ZipFile

from service import diagrams, visio_geometry
from service.blocks import Chunk, Region
from service.drawing import Painter
from service.packages import office_package
from service.visio_parts import Package, V, ident, one
from service.visio_styles import SCALE, Sheet, cells, flag, number, rows, visible


def scene(current: Package, page: Element, path: str) -> diagrams.Scene | None:
    base = one(page, "PageSheet")
    page_cells = cells(base)
    if flag(page.get("Background", "0")) or flag(page_cells.get("UIVisibility", "0")):
        return None
    if "BackPage" in page.attrib:
        raise ValueError("invalid_file")
    w = round(number(page_cells["PageWidth"]) * SCALE)
    h = round(number(page_cells["PageHeight"]) * SCALE)
    if min(w, h) < 1 or max(w, h) > diagrams.MAX_EDGE or w * h > diagrams.MAX_AREA:
        raise ValueError("parser_limit")
    layers = rows(base, "Layer")
    painter = Painter(w, h, "#ffffff")
    seen = set()
    contents = current.read(path, "page", "PageContents")

    def visit(owner: Element, origin: tuple[float, float], depth: int) -> None:
        if depth > 16:
            raise ValueError("parser_limit")
        if not owner.findall(V + "Shapes"):
            return
        for shape in one(owner, "Shapes"):
            key = ident(shape)
            if shape.tag != V + "Shape" or key in seen:
                raise ValueError("invalid_file")
            seen.add(key)
            if len(seen) > 1200:
                raise ValueError("parser_limit")
            if flag(shape.get("Del", "0")):
                continue
            if shape.get("Type") not in {"Shape", "Group"}:
                raise ValueError("invalid_file")
            sheet = Sheet(current, path, base, shape)
            if not visible(sheet.values.get("LayerMember", ""), layers):
                continue
            frame = visio_geometry.frame(sheet, origin)
            visio_geometry.paint(sheet, key, painter, frame)
            if shape.get("Type") == "Group":
                visit(shape, (frame.x, frame.y + frame.h), depth + 1)
            elif shape.find(V + "Shapes") is not None:
                raise ValueError("invalid_file")

    visit(contents, (0, h), 0)
    return painter.scene


def chunks(archive: ZipFile) -> Iterator[Chunk]:
    doc = Package(archive)
    work = 0
    for physical, (page, path) in enumerate(doc.pages.values(), 1):
        active = scene(doc, page, path)
        if active:
            work += active.cost()
            if work > diagrams.MAX_WORK:
                raise ValueError("parser_limit")
            yield from active.chunks(physical)


def preview(data: bytes, number: int, region: Region) -> bytes:
    with office_package(data) as archive:
        doc = Package(archive)
        if 1 <= number <= len(doc.pages):
            page, path = list(doc.pages.values())[number - 1]
            active = scene(doc, page, path)
            if active:
                return active.preview(region)
    raise ValueError("invalid_file")
