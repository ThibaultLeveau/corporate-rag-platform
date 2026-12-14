"""Translate a small passive subset of Draw.io styles and label markup."""

import re
from html.parser import HTMLParser

from service import svg

COLORS = {"fillColor", "strokeColor", "fontColor", "labelBackgroundColor"}
SHAPES = {"rectangle", "text", "ellipse", "rhombus", "group"}
ARROWS = {"none", "classic", "block", "open", "classicThin", "blockThin", "openThin"}
OPTIONS = {
    "align": {"left", "center", "right"},
    "verticalAlign": {"top", "middle", "bottom"},
    "whiteSpace": {"wrap", "nowrap"},
    "overflow": {"visible"},
    "shape": SHAPES,
    "edgeStyle": {"orthogonalEdgeStyle", "none"},
    "startArrow": ARROWS,
    "endArrow": ARROWS,
    "jettySize": {"auto"},
    "fontStyle": {"0", "1", "2", "3"},
}
BINARY = {
    "html",
    "rounded",
    "noLabel",
    "dashed",
    "connectable",
    "resizable",
    "movable",
    "editable",
    "deletable",
    "rotatable",
    "orthogonalLoop",
    "startFill",
    "endFill",
    "pointerEvents",
    "locked",
    "container",
    "collapsible",
    "recursiveResize",
}


def color(value: str) -> str:
    if value != "none" and not re.fullmatch(r"#[a-fA-F0-9]{6}", value):
        raise ValueError("invalid_file")
    return value


def style(raw: str) -> dict[str, str]:
    if len(raw) > 4096:
        raise ValueError("parser_limit")
    values: dict[str, str] = {}
    for i, part in enumerate(raw.split(";")):
        if not part:
            continue
        key, sep, value = part.partition("=")
        if not sep and i == 0 and key in SHAPES:
            values["shape"] = key
            continue
        if not sep or not value or key in values:
            raise ValueError("invalid_file")
        if key in COLORS:
            color(value)
        elif key in BINARY:
            if value not in {"0", "1"}:
                raise ValueError("invalid_file")
        elif key in {
            "opacity",
            "textOpacity",
            "fillOpacity",
            "strokeOpacity",
            "fontSize",
            "strokeWidth",
            "spacing",
        }:
            if (
                not re.fullmatch(r"[0-9]{1,3}(?:\.[0-9]{1,3})?", value)
                or not 0 <= float(value) <= 100
            ):
                raise ValueError("invalid_file")
            if key == "fontSize" and float(value) < 1:
                raise ValueError("invalid_file")
        elif key == "fontFamily":
            if not re.fullmatch(r"[-a-zA-Z0-9 ,]{1,80}", value):
                raise ValueError("invalid_file")
        elif key == "curved" and value == "0":
            pass
        elif value not in OPTIONS.get(key, set()):
            raise ValueError("invalid_file")
        values[key] = value
    return values


class LabelParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.stack: list[str] = []
        self.parts: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if attrs or tag not in {
            "br",
            "b",
            "strong",
            "i",
            "em",
            "span",
            "div",
            "p",
            "u",
        }:
            raise ValueError("invalid_file")
        if tag in {"br", "div", "p"}:
            self.parts.append("\n")
        if tag != "br":
            self.stack.append(tag)
            if len(self.stack) > 16:
                raise ValueError("parser_limit")

    def handle_endtag(self, tag: str) -> None:
        if not self.stack or tag != self.stack.pop():
            raise ValueError("invalid_file")
        if tag in {"div", "p"}:
            self.parts.append("\n")

    def handle_data(self, data: str) -> None:
        self.parts.append(data.replace("\n", " "))

    def handle_pi(self, data: str) -> None:
        raise ValueError("invalid_file")

    def handle_decl(self, decl: str) -> None:
        raise ValueError("invalid_file")


def lines(value: str, markup: bool) -> list[str]:
    if len(value) > 4096:
        raise ValueError("parser_limit")
    if markup:
        parser = LabelParser()
        parser.feed(value)
        parser.close()
        if parser.stack:
            raise ValueError("invalid_file")
        value = "".join(parser.parts)
    parts = [svg.label_text(line) for line in value.splitlines() if line.strip()]
    if len(parts) > 32:
        raise ValueError("parser_limit")
    return parts
