"""Read stored ShapeSheet values, never formulas, data connections or macros."""

import math
import re
from collections.abc import Iterator
from xml.etree.ElementTree import Element

from service import svg
from service.visio_parts import Package, V, ident

type Values = dict[str, str]
SCALE = 96


def number(raw: str) -> float:
    val = float(raw)
    if not math.isfinite(val) or abs(val) > 100000:
        raise ValueError("invalid_file")
    return val


def flag(raw: str) -> bool:
    if raw not in {"0", "1"}:
        raise ValueError("invalid_file")
    return raw == "1"


def cells(element: Element) -> Values:
    values = {}
    for node in element.findall(V + "Cell"):
        name = node.attrib["N"]
        if name in values:
            raise ValueError("invalid_file")
        # A cached value is mandatory for each property the reader uses.
        # An absent cache must not trigger a permissive default.
        if name in {
            "LayerMember",
            "HideText",
            "Visible",
            "UIVisibility",
            "NoShow",
            "ColorTrans",
        }:
            if "V" not in node.attrib:
                raise ValueError("invalid_file")
            if node.get("F") == "Inh":
                # Discarding a cached restriction could expose a hidden shape.
                # Only inherit an unrestricted default from its parent.
                default = {"LayerMember": "", "Visible": "1"}.get(name, "0")
                if node.attrib["V"] != default:
                    raise ValueError("invalid_file")
        if node.get("F") != "Inh":
            values[name] = node.get("V", "")
    return values


def sections(element: Element, key: str) -> list[Element]:
    return [
        s
        for s in element.findall(V + "Section")
        if s.get("N") == key and not flag(s.get("Del", "0"))
    ]


def rows(element: Element, key: str) -> dict[str, Values]:
    found = sections(element, key)
    if len(found) > 1:
        raise ValueError("invalid_file")
    result: dict[str, Values] = {}
    for sec in found:
        for row in sec.findall(V + "Row"):
            if flag(row.get("Del", "0")):
                continue
            index = ident(row, "IX")
            if index in result:
                raise ValueError("invalid_file")
            result[index] = cells(row)
    return result


def visible(ids: str, layers: dict[str, Values]) -> bool:
    if not ids:
        return True
    if not re.fullmatch(r"[0-9]+(?:;[0-9]+)*", ids) or len(ids) > 512:
        raise ValueError("invalid_file")
    # Require every listed layer to be visible when membership overlaps.
    return all(flag(layers[key].get("Visible", "1")) for key in ids.split(";"))


def color(package: Package, raw: str) -> str:
    val = package.colors.get(raw, raw)
    if not re.fullmatch(r"#[a-fA-F0-9]{6}", val):
        raise ValueError("invalid_file")
    return val


def opacity(raw: str) -> str:
    amount = number(raw)
    if not 0 <= amount <= 1:
        raise ValueError("invalid_file")
    return str(1 - amount)


def styles(package: Package, key: str | None, kind: str) -> Iterator[Element]:
    seen: set[str] = set()
    while key is not None:
        if key in seen:
            raise ValueError("invalid_file")
        if len(seen) >= 32:
            raise ValueError("parser_limit")
        seen.add(key)
        node = package.styles[key]
        yield node
        key = node.get(kind)
        if key == "0" and node.get("ID") == "0":
            return


def merge(nodes: list[Element]) -> Values:
    result = {}
    for node in nodes:
        result.update(cells(node))
    return result


class Sheet:
    def __init__(self, package: Package, page: str, base: Element, shape: Element):
        self.package = package
        self.members = [shape]
        if "MasterShape" in shape.attrib:
            raise ValueError("invalid_file")
        if "Master" in shape.attrib:
            self.members.insert(0, package.master(page, ident(shape, "Master")))
        self.values = merge(self.members)
        self.base = base

    def sources(self, kind: str) -> list[Element]:
        key = self.base.get(kind, self.package.defaults.get("Default" + kind))
        if key is None and "0" in self.package.styles:
            key = "0"
        for node in self.members:
            key = node.get(kind, key)
        return list(reversed(list(styles(self.package, key, kind)))) + self.members

    def text(self) -> tuple[list[str], Values]:
        nodes = self.sources("TextStyle")
        settings = merge(nodes)
        if flag(settings.get("HideText", "0")):
            return [], {}
        texts: list[Element] = []
        for node in self.members:
            if node.findall(V + "Text"):
                texts = node.findall(V + "Text")
        if not texts:
            return [], {}
        if len(texts) != 1:
            raise ValueError("invalid_file")
        text = texts[0]
        parts = [text.text or ""]
        for child in text:
            if (
                child.tag not in (V + "cp", V + "pp", V + "tp")
                or len(child)
                or child.get("IX", "0") != "0"
            ):
                raise ValueError("invalid_file")
            parts.append(child.tail or "")
        body = "".join(parts)
        if len(body) > 4096:
            raise ValueError("parser_limit")
        lines = [svg.label_text(s) for s in body.splitlines() if s.strip()]
        char: Values = {}
        paragraph: Values = {}
        for node in nodes:
            char.update(rows(node, "Character").get("0", {}))
            paragraph.update(rows(node, "Paragraph").get("0", {}))
        size = number(char.get("Size", "0.16666667")) * SCALE
        if not 1 <= size <= 160 or len(lines) > 32:
            raise ValueError("parser_limit")
        return lines, {
            "fontColor": color(self.package, char.get("Color", "0")),
            "fontSize": str(size),
            "textOpacity": str(float(opacity(char.get("ColorTrans", "0"))) * 100),
            "fontStyle": str(int(char.get("Style", "0")) & 3),
            "align": {"0": "left", "1": "center", "2": "right"}[
                paragraph.get("HorzAlign", "1")
            ],
            "verticalAlign": {"0": "top", "1": "middle", "2": "bottom"}[
                settings.get("VerticalAlign", "1")
            ],
            "whiteSpace": "wrap",
        }

    def appearance(self) -> Values:
        fill = merge(self.sources("FillStyle"))
        line = merge(self.sources("LineStyle"))
        use_fill = flag(fill.get("FillPattern", "1"))
        width = number(line.get("LineWeight", "0.01")) * SCALE
        if not 0 <= width <= 128:
            raise ValueError("invalid_file")
        return {
            "fill": color(self.package, fill.get("FillForegnd", "1"))
            if use_fill
            else "none",
            "stroke": color(self.package, line.get("LineColor", "0"))
            if line.get("LinePattern", "1") != "0"
            else "none",
            "stroke-width": str(width),
            "stroke-opacity": opacity(line.get("LineColorTrans", "0")),
            "fill-opacity": opacity(fill.get("FillForegndTrans", "0")),
        }
