"""Parse a bounded set of presentation attributes without resolving any URLs."""

import math
import re
from xml.etree.ElementTree import Element

from PIL import ImageColor

from service import diagrams

LENGTH = re.compile(r"[-+]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][-+]?[0-9]{1,3})?")
LENGTHS = {
    "rect": {"x", "y", "width", "height", "rx", "ry"},
    "circle": {"cx", "cy", "r"},
    "ellipse": {"cx", "cy", "rx", "ry"},
    "line": {"x1", "x2", "y1", "y2"},
    "text": {"x", "y", "dx", "dy"},
    "tspan": {"x", "y", "dx", "dy"},
}
ENUMS = {
    "stroke-linecap": {"butt", "square", "round"},
    "stroke-linejoin": {"miter", "round", "bevel"},
    "text-anchor": {"start", "middle", "end"},
    "font-style": {"normal", "italic", "oblique"},
    "font-weight": {"normal", "bold", *(str(i * 100) for i in range(1, 10))},
    "fill-rule": {"evenodd", "nonzero"},
    "dominant-baseline": {
        "auto",
        "middle",
        "central",
        "hanging",
        "alphabetic",
        "text-before-edge",
        "text-after-edge",
    },
    "visibility": {"hidden", "collapse", "visible"},
    "display": {"none", "inline", "block"},
}
TRANSFORMS = {
    "translate": {1, 2},
    "rotate": {1, 3},
    "matrix": {6},
    "scale": {1, 2},
    "skewX": {1},
    "skewY": {1},
}


def length(value: str) -> float:
    raw = value.strip().removesuffix("px")
    if len(raw) > 40 or not LENGTH.fullmatch(raw):
        raise ValueError("invalid_file")
    result = float(raw)
    if not math.isfinite(result) or abs(result) > 100000:
        raise ValueError("parser_limit")
    return result


def sequence(raw: str) -> list[float]:
    return [length(value) for value in re.split(r"[\s,]+", raw.strip())]


def geometry(value: str) -> str:
    if len(value) > 1024:
        raise ValueError("parser_limit")
    pos = 0
    count = 0
    while pos < len(value):
        m = re.compile(r"[\s,]*([a-zA-Z]+)\(([^()]*)\)").match(value, pos)
        if not m or len(sequence(m[2])) not in TRANSFORMS.get(m[1], set()):
            raise ValueError("invalid_file")
        pos = m.end()
        count += 1
        if count > 24:
            raise ValueError("parser_limit")
    return value


def paint(value: str) -> str:
    if value in ("none", "currentColor", "transparent"):
        return value
    if not re.fullmatch(
        r"#[a-fA-F0-9]{3,8}|[a-zA-Z]{1,24}|rgba?\([0-9,.% ]{1,64}\)", value
    ):
        raise ValueError("invalid_file")
    if any(v > 255 for v in ImageColor.getrgb(value)):
        raise ValueError("invalid_file")
    return value


def attribute(tag: str, key: str, value: str) -> str:
    if key in LENGTHS.get(tag, set()) or key in (
        "font-size",
        "stroke-width",
        "letter-spacing",
    ):
        return str(length(value))
    if key in ("fill", "stroke", "color"):
        return paint(value)
    if key in ("opacity", "fill-opacity", "stroke-opacity") and 0 <= length(value) <= 1:
        return value
    if key in ENUMS and value in ENUMS[key]:
        return value
    if key == "font-family" and re.fullmatch(r"[-\w\s'\",.]{1,200}", value):
        return "Inter"
    if key == "transform":
        return geometry(value)
    if key == "stroke-dasharray" and (
        value == "none" or (len(value) <= 120 and min(sequence(value)) >= 0)
    ):
        return value
    if (
        tag == "path"
        and key == "d"
        and re.fullmatch(r"[MmLlHhVvCcSsQqTtAaZz0-9eE+.\s,-]+", value)
    ):
        return value
    if (
        tag in {"polygon", "polyline"}
        and key == "points"
        and len(sequence(value)) % 2 == 0
    ):
        return value
    raise ValueError("invalid_file")


def presentation(node: Element, tag: str) -> dict[str, str]:
    supplied = node.attrib.copy()
    style = supplied.pop("style", "")
    for decl in style.split(";"):
        if not decl.strip():
            continue
        name, sep, value = decl.partition(":")
        if not sep or name.strip() not in {
            *ENUMS,
            "font-size",
            "font-family",
            "letter-spacing",
            "fill",
            "stroke",
            "color",
            "stroke-width",
            "stroke-dasharray",
            "fill-opacity",
            "stroke-opacity",
            "opacity",
        }:
            raise ValueError("invalid_file")
        supplied[name.strip()] = value.strip()
    result = {}
    for key, value in supplied.items():
        if key in {
            "id",
            "role",
            "aria-label",
            "aria-hidden",
            "class",
        } or key.startswith("data-"):
            continue
        if tag == "svg" and key in (
            "height",
            "width",
            "viewBox",
            "version",
            "preserveAspectRatio",
        ):
            continue
        if len(value) > 32768:
            raise ValueError("parser_limit")
        result[key] = attribute(tag, key, value.strip())
    return result


def viewport(node: Element) -> tuple[int, int, str]:
    raw = node.get("viewBox")
    box = sequence(raw) if raw is not None else []
    if raw is not None and (len(box) != 4 or min(box[2:]) <= 0):
        raise ValueError("invalid_file")
    size = []
    for i, name in enumerate(("width", "height")):
        v = node.get(name)
        if box and (v is None or v == "100%"):
            size.append(round(box[i + 2]))
        else:
            size.append(round(length(v or ("300" if i == 0 else "150"))))
    w, h = size
    if min(w, h) < 1 or max(w, h) > diagrams.MAX_EDGE or w * h > diagrams.MAX_AREA:
        raise ValueError("parser_limit")
    if not box:
        return w, h, ""
    x, y, vw, vh = box
    sx, sy = w / vw, h / vh
    mode = node.get("preserveAspectRatio", "xMidYMid meet")
    if mode != "none":
        if mode not in ("xMidYMid", "xMidYMid meet", "xMidYMid slice"):
            raise ValueError("invalid_file")
        sx = sy = max(sx, sy) if mode.endswith("slice") else min(sx, sy)
    if max(sx, sy) > 10000:
        raise ValueError("parser_limit")
    return (
        w,
        h,
        f"translate({(w - sx * vw) / 2} {(h - sy * vh) / 2}) scale({sx} {sy}) translate({-x} {-y})",
    )
