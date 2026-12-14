"""Translate stored Visio points into static drawing coordinates in pixels."""

from xml.etree import ElementTree as ET

from service.drawing import Box, Painter
from service.visio_parts import V, ident
from service.visio_styles import SCALE, Sheet, Values, cells, flag, number, sections


def frame(sheet: Sheet, origin: tuple[float, float]) -> Box:
    p = sheet.values
    if (
        number(p.get("Angle", "0"))
        or number(p.get("TxtAngle", "0"))
        or any(flag(p.get(k, "0")) for k in ("FlipX", "FlipY"))
    ):
        raise ValueError("invalid_file")
    w = number(p["Width"]) * SCALE
    h = number(p["Height"]) * SCALE
    if min(w, h) < 0:
        raise ValueError("invalid_file")
    dx = number(p["LocPinX"]) * SCALE if "LocPinX" in p else w / 2
    dy = number(p["LocPinY"]) * SCALE if "LocPinY" in p else h / 2
    # Visio measures from the bottom left. LocPin is local to the shape.
    x = origin[0] + number(p["PinX"]) * SCALE - dx
    y = origin[1] - number(p["PinY"]) * SCALE + dy - h
    return Box(x, y, w, h)


def text_frame(box: Box, values: Values) -> Box:
    def value(key: str, default: float) -> float:
        return number(values[key]) * SCALE if key in values else default

    w = value("TxtWidth", box.w)
    h = value("TxtHeight", box.h)
    if min(w, h) <= 0:
        raise ValueError("invalid_file")
    x = box.x + value("TxtPinX", box.w / 2) - value("TxtLocPinX", w / 2)
    y = box.y + box.h - value("TxtPinY", box.h / 2) + value("TxtLocPinY", h / 2) - h
    return Box(x, y, w, h)


def path(section: ET.Element, box: Box) -> str:
    commands: list[str] = []
    last = -1
    for row in section.findall(V + "Row"):
        index = int(ident(row, "IX"))
        if index <= last:
            raise ValueError("invalid_file")
        last = index
        if flag(row.get("Del", "0")):
            continue
        coords = cells(row)
        kind = row.attrib["T"]
        op = {
            "MoveTo": "M",
            "RelMoveTo": "M",
            "LineTo": "L",
            "RelLineTo": "L",
            "RelCubBezTo": "C",
            "RelQuadBezTo": "Q",
        }.get(kind)
        if not op or not commands and op != "M":
            raise ValueError("invalid_file")
        sx, sy = (box.w, box.h) if kind.startswith("Rel") else (SCALE, SCALE)
        fields = {"M": "XY", "L": "XY", "C": "ABCDXY", "Q": "ABXY"}[op]
        values = [
            box.x + number(coords[k]) * sx
            if i % 2 == 0
            else box.y + box.h - number(coords[k]) * sy
            for i, k in enumerate(fields)
        ]
        commands.append(op + " " + " ".join(str(n) for n in values))
        if len(commands) > 1024:
            raise ValueError("parser_limit")
    if len(commands) < 2:
        raise ValueError("invalid_file")
    return " ".join(commands)


def paint(sheet: Sheet, key: str, painter: Painter, box: Box) -> None:
    geometry: list[ET.Element] = []
    for member in sheet.members:
        local = sections(member, "Geometry")
        if local:
            if geometry:
                # A partially overridden stencil needs row-level inheritance.
                raise ValueError("invalid_file")
            geometry = local
    if len(geometry) > 32:
        raise ValueError("parser_limit")
    style = sheet.appearance()
    for part in geometry:
        values = cells(part)
        if flag(values.get("NoShow", "0")):
            continue
        props = style.copy()
        if flag(values.get("NoFill", "0")):
            props["fill"] = "none"
        if flag(values.get("NoLine", "0")):
            props["stroke"] = "none"
        ET.SubElement(painter.root, "path", props, d=path(part, box))
    lines, props = sheet.text()
    if lines:
        painter.label(key, props, lines, text_frame(box, sheet.values))
