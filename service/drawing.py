"""Static primitives for diagram previews. Only verified labels become evidence."""

import math
from dataclasses import dataclass
from xml.etree import ElementTree as ET

from PIL import ImageFont

from service import diagrams, svg

type Style = dict[str, str]
type Point = tuple[float, float]


@dataclass(frozen=True)
class Box:
    x: float
    y: float
    w: float
    h: float

    @property
    def middle(self) -> Point:
        return self.x + self.w / 2, self.y + self.h / 2

    def endpoint(self, other: "Box") -> Point:
        x, y = self.middle
        x2, y2 = other.middle
        factor = max(abs(x2 - x) * 2 / self.w, abs(y2 - y) * 2 / self.h)
        if factor <= 1:
            raise ValueError("invalid_file")
        return x + (x2 - x) / factor, y + (y2 - y) / factor


def ratio(props: Style, name: str) -> float:
    return float(props.get(name, "100")) / 100


def wrapped(lines: list[str], size: int, width: float) -> list[str]:
    font = ImageFont.truetype(
        str(diagrams.FONT), size, layout_engine=ImageFont.Layout.BASIC
    )
    result = []
    space = font.getlength(" ")
    for line in lines:
        current = ""
        used = 0.0
        for word in line.split():
            length = font.getlength(word)
            if current and used + space + length > width:
                result.append(current)
                if len(result) > 32:
                    raise ValueError("parser_limit")
                current = ""
                used = 0.0
            if current:
                current += " "
                used += space
            current += word
            used += length
        result.append(current)
    return result


class Painter:
    def __init__(self, width: int, height: int, background: str):
        self.root = ET.Element(
            "svg", xmlns=svg.NS, width=str(width), height=str(height)
        )
        self.scene = diagrams.Scene(self.root, [])
        if background != "none":
            ET.SubElement(
                self.root, "rect", width=str(width), height=str(height), fill=background
            )

    def label(
        self, key: str, props: Style, lines: list[str], box: Box, *, edge: bool = False
    ) -> None:
        ink = props.get("fontColor", "#000000")
        opacity = ratio(props, "textOpacity") * ratio(props, "opacity")
        if not lines or props.get("noLabel") == "1" or not opacity or ink == "none":
            return
        size = round(float(props.get("fontSize", "12")))
        padding = 2 + float(props.get("spacing", "2"))
        if props.get("whiteSpace") == "wrap" and not edge:
            lines = wrapped(lines, size, box.w - 2 * padding)
        if len(lines) > 32 or len(self.scene.labels) + len(lines) > diagrams.MAX_LABELS:
            raise ValueError("parser_limit")
        align = props.get("align", "center")
        anchor = {"center": "middle", "left": "start", "right": "end"}[align]
        level = props.get("verticalAlign", "middle")
        x, y = box.middle
        step = size * 1.25
        height = step * len(lines)
        y -= height / 2
        if not edge:
            if align == "left":
                x = box.x + padding
            elif align == "right":
                x = box.x + box.w - padding
            if level == "top":
                y = box.y + padding
            elif level == "bottom":
                y = box.y + box.h - padding - height
        background = props.get("labelBackgroundColor", "#ffffff" if edge else "none")
        if background != "none":
            width = max(len(line) for line in lines) * size * 0.68 + 6
            self.rect(Box(x - width / 2, y, width, height), {"fill": background})
        for i, line in enumerate(lines):
            style = int(props.get("fontStyle", "0"))
            attrs = {
                "x": str(x),
                "y": str(y + step * (i + 0.5) + size * 0.35),
                "fill": ink,
                "opacity": str(opacity),
                "font-size": str(size),
                "font-weight": "700" if style & 1 else "400",
                "font-style": "italic" if style & 2 else "normal",
                "text-anchor": anchor,
            }
            item = ET.SubElement(self.root, "text", attrs)
            item.text = line
            self.scene.labels.append(diagrams.Label(item, (), line, key, i > 0))

    def rect(self, b: Box, attrs: Style) -> None:
        ET.SubElement(
            self.root,
            "rect",
            attrs,
            x=str(b.x),
            y=str(b.y),
            width=str(b.w),
            height=str(b.h),
        )

    def vertex(self, key: str, props: Style, lines: list[str], box: Box) -> None:
        shape = props.get("shape", "rectangle")
        if shape == "group":
            if lines:
                raise ValueError("invalid_file")
            return
        default = "none" if shape == "text" else "#ffffff"
        attrs = {
            "fill": props.get("fillColor", default),
            "stroke": props.get(
                "strokeColor", "none" if shape == "text" else "#000000"
            ),
            "stroke-width": props.get("strokeWidth", "1"),
            "fill-opacity": str(ratio(props, "fillOpacity")),
            "stroke-opacity": str(ratio(props, "strokeOpacity")),
            "opacity": str(ratio(props, "opacity")),
        }
        if props.get("dashed") == "1":
            attrs["stroke-dasharray"] = "4 4"
        x, y = box.middle
        if shape == "ellipse":
            ET.SubElement(
                self.root,
                "ellipse",
                attrs,
                cx=str(x),
                cy=str(y),
                rx=str(box.w / 2),
                ry=str(box.h / 2),
            )
        elif shape == "rhombus":
            points = f"{x},{box.y} {box.x + box.w},{y} {x},{box.y + box.h} {box.x},{y}"
            ET.SubElement(self.root, "polygon", attrs, points=points)
        elif shape in {"rectangle", "text"}:
            if props.get("rounded") == "1":
                attrs["rx"] = str(min(box.w, box.h) * 0.15)
            self.rect(box, attrs)
        else:
            raise ValueError("invalid_file")
        self.label(key, props, lines, box)

    def connector(
        self, key: str, props: Style, lines: list[str], source: Box, target: Box
    ) -> None:
        a, b = source.endpoint(target), target.endpoint(source)
        if (
            props.get("edgeStyle") == "orthogonalEdgeStyle"
            and a[0] != b[0]
            and a[1] != b[1]
        ) or math.dist(a, b) < 1:
            raise ValueError("invalid_file")
        ink = props.get("strokeColor", "#000000")
        attrs = {
            "stroke": ink,
            "stroke-width": props.get("strokeWidth", "1"),
            "fill": "none",
            "opacity": str(ratio(props, "strokeOpacity") * ratio(props, "opacity")),
        }
        if props.get("dashed") == "1":
            attrs["stroke-dasharray"] = "4 4"
        ET.SubElement(
            self.root,
            "line",
            attrs,
            x1=str(a[0]),
            y1=str(a[1]),
            x2=str(b[0]),
            y2=str(b[1]),
        )
        for side, tip, base, default in (
            ("start", a, b, "none"),
            ("end", b, a, "classic"),
        ):
            arrow = props.get(side + "Arrow", default)
            if arrow == "none":
                continue
            angle = math.degrees(math.atan2(tip[1] - base[1], tip[0] - base[0]))
            filled = (
                not arrow.startswith("open") and props.get(side + "Fill", "1") == "1"
            )
            ET.SubElement(
                self.root,
                "path",
                d="M-10 -5 L0 0 L-10 5" + (" Z" if filled else ""),
                transform=f"translate({tip[0]} {tip[1]}) rotate({angle})",
                fill=ink if filled else "none",
                stroke=ink,
                opacity=attrs["opacity"],
            )
        self.label(
            key,
            props,
            lines,
            Box((a[0] + b[0]) / 2, (a[1] + b[1]) / 2, 0, 0),
            edge=True,
        )
