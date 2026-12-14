"""Resolve page-local layers and cell ancestry before painting visible shapes."""

from dataclasses import dataclass
from xml.etree import ElementTree as ET

from service import diagrams, drawio_styles, svg, svg_styles
from service.drawing import Box, Painter


@dataclass(frozen=True)
class Cell:
    key: str
    node: ET.Element
    props: dict[str, str]
    text: list[str]

    @property
    def vertex(self) -> bool:
        return self.node.get("vertex") == "1"

    @property
    def edge(self) -> bool:
        return self.node.get("edge") == "1"

    @property
    def parent(self) -> str | None:
        return self.node.get("parent")

    @property
    def visible(self) -> bool:
        return (
            self.node.get("visible", "1") == "1"
            and float(self.props.get("opacity", "100")) > 0
        )


def cell(wrapper: ET.Element) -> Cell:
    key = wrapper.get("id", "")
    if not svg.ID.fullmatch(key):
        raise ValueError("invalid_file")
    if wrapper.tag in {"UserObject", "object"}:
        if (
            len(wrapper) != 1
            or "id" in wrapper[0].attrib
            or "value" in wrapper[0].attrib
        ):
            raise ValueError("invalid_file")
        node = wrapper[0]
        value = wrapper.get("label", "")
    else:
        node = wrapper
        value = node.get("value", "")
    if node.tag != "mxCell" or any(
        node.get(k, "0") not in {"0", "1"}
        for k in ("visible", "collapsed", "vertex", "edge")
    ):
        raise ValueError("invalid_file")
    props = drawio_styles.style(node.get("style", ""))
    result = Cell(
        key, node, props, drawio_styles.lines(value, props.get("html") == "1")
    )
    if result.vertex and result.edge:
        raise ValueError("invalid_file")
    if result.vertex or result.edge:
        if (
            len(node) != 1
            or node[0].tag != "mxGeometry"
            or node[0].get("as") != "geometry"
        ):
            raise ValueError("invalid_file")
        if result.vertex and (node[0].get("relative", "0") != "0" or len(node[0])):
            raise ValueError("invalid_file")
    elif len(node):
        raise ValueError("invalid_file")
    if not result.edge and ({"source", "target"} & node.attrib.keys()):
        raise ValueError("invalid_file")
    return result


def read(model: ET.Element) -> diagrams.Scene:
    if (
        model.get("math", "0") != "0"
        or model.get("pageScale", "1") != "1"
        or model.get("shadow", "0") != "0"
    ):
        raise ValueError("invalid_file")
    w = int(model.get("pageWidth", "850"))
    h = int(model.get("pageHeight", "1100"))
    if min(w, h) < 1 or max(w, h) > diagrams.MAX_EDGE or w * h > diagrams.MAX_AREA:
        raise ValueError("parser_limit")
    paint = Painter(w, h, drawio_styles.color(model.get("background", "#ffffff")))
    cells: dict[str, Cell] = {}
    children: dict[str | None, list[Cell]] = {}
    for part in model[0]:
        item = cell(part)
        if item.key in cells:
            raise ValueError("invalid_file")
        cells[item.key] = item
        children.setdefault(item.parent, []).append(item)
    roots = children.get(None, [])
    if (
        len(roots) != 1
        or roots[0].edge
        or roots[0].vertex
        or not children.get(roots[0].key)
    ):
        raise ValueError("invalid_file")
    root = roots[0]
    boxes: dict[str, Box] = {}
    order: list[Cell] = []
    shown: set[str] = set()

    def visit(parent: Cell, x: float, y: float, visible: bool, depth: int) -> None:
        if depth > 16:
            raise ValueError("parser_limit")
        for item in children.get(parent.key, []):
            order.append(item)
            active = visible and item.visible
            if depth == 0:
                if item.vertex or item.edge:
                    raise ValueError("invalid_file")
            elif not (item.vertex or item.edge):
                raise ValueError("invalid_file")
            if active:
                shown.add(item.key)
            dx, dy = x, y
            if item.vertex:
                geom = item.node[0]
                dx += svg_styles.length(geom.get("x", "0"))
                dy += svg_styles.length(geom.get("y", "0"))
                width = svg_styles.length(geom.get("width", "0"))
                height = svg_styles.length(geom.get("height", "0"))
                if min(width, height) <= 0:
                    raise ValueError("invalid_file")
                boxes[item.key] = Box(dx, dy, width, height)
            if item.key in children:
                if depth and (not item.vertex or item.props.get("shape") != "group"):
                    raise ValueError("invalid_file")
                visit(
                    item,
                    dx,
                    dy,
                    active and item.node.get("collapsed", "0") != "1",
                    depth + 1,
                )

    visit(root, 0, 0, root.visible, 0)
    # Disconnected cycles and broken parents must not disappear as hidden layers.
    if len(order) != len(cells) - 1:
        raise ValueError("invalid_file")
    for item in order:
        if item.edge:
            src = item.node.get("source", "")
            dst = item.node.get("target", "")
            if src == dst or src not in boxes or dst not in boxes:
                raise ValueError("invalid_file")
            geometry = item.node[0]
            if (
                len(geometry)
                or geometry.get("relative") != "1"
                or any(geometry.get(k, "0") != "0" for k in ("x", "y"))
            ):
                raise ValueError("invalid_file")
            if {src, dst, item.key} <= shown:
                paint.connector(item.key, item.props, item.text, boxes[src], boxes[dst])
        elif item.vertex and item.key in shown:
            paint.vertex(item.key, item.props, item.text, boxes[item.key])
    return paint.scene
