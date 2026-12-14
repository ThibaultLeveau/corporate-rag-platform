"""Resolve ODF drawing properties before decoding a single picture."""

import re
from collections.abc import Iterator
from functools import partial
from xml.etree.ElementTree import Element
from zipfile import ZipFile

from PIL import Image

from service.odf import DRAW, PRES, STYLE, ns
from service.packages import valid_path
from service.slide_images import FULL, Bounds, Picture

SVG = ns("svg-compatible")
FO = ns("xsl-fo-compatible")
LINK = "{http://www.w3.org/1999/xlink}"
UNITS = {"cm": 2.54, "mm": 25.4, "in": 1.0, "pt": 72.0, "pc": 6.0}


def inches(raw: str) -> float:
    match = re.fullmatch(
        r"([-+]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+))(mm|cm|in|pt|pc)", raw
    )
    if not match:
        raise ValueError("invalid_file")
    length = float(match[1]) / UNITS[match[2]]
    if not -10000 <= length <= 10000:
        raise ValueError("invalid_file")
    return length


def select(roots: list[Element], tag: str, key: str, name: str) -> Element:
    matches = [
        node for root in roots for node in root.iter(tag) if node.get(key) == name
    ]
    if len(matches) != 1:
        raise ValueError("invalid_file")
    return matches[0]


def dimensions(roots: list[Element], page: Element) -> tuple[float, float]:
    master = select(
        roots,
        STYLE + "master-page",
        STYLE + "name",
        page.attrib[DRAW + "master-page-name"],
    )
    layout = select(
        roots,
        STYLE + "page-layout",
        STYLE + "name",
        master.attrib[STYLE + "page-layout-name"],
    )
    properties = layout.find(STYLE + "page-layout-properties")
    if properties is None:
        raise ValueError("invalid_file")
    w = inches(properties.attrib[FO + "page-width"])
    h = inches(properties.attrib[FO + "page-height"])
    if min(w, h) < 0.01:
        raise ValueError("invalid_file")
    return w, h


def position(node: Element, dimensions: tuple[float, float]) -> Bounds | None:
    if SVG + "width" not in node.attrib or SVG + "height" not in node.attrib:
        return None
    w, h = dimensions
    x = inches(node.get(SVG + "x", "0cm"))
    y = inches(node.get(SVG + "y", "0cm"))
    width = inches(node.attrib[SVG + "width"])
    height = inches(node.attrib[SVG + "height"])
    return x / w, y / h, (x + width) / w, (y + height) / h


type Styles = dict[tuple[str, str], Element]


def style_index(nodes: Iterator[Element]) -> Styles:
    found: Styles = {}
    for node in nodes:
        if node.tag not in (STYLE + "style", STYLE + "default-style"):
            continue
        family = node.get(STYLE + "family")
        if family not in ("graphic", "presentation"):
            continue
        target = (family, node.get(STYLE + "name", ""))
        if target in found:
            raise ValueError("invalid_file")
        found[target] = node
    return found


def properties(found: Styles, frame: Element) -> dict[str, str]:
    if DRAW + "style-name" in frame.attrib and PRES + "style-name" in frame.attrib:
        raise ValueError("invalid_file")
    key = DRAW if DRAW + "style-name" in frame.attrib else PRES
    family = "graphic" if key == DRAW else "presentation"
    name = frame.get(key + "style-name")
    chain: list[Element] = []
    visited: set[str] = set()
    while name:
        if name in visited or (family, name) not in found:
            raise ValueError("invalid_file")
        if len(visited) >= 32:
            raise ValueError("parser_limit")
        visited.add(name)
        chain.append(found[family, name])
        name = found[family, name].get(STYLE + "parent-style-name")
    if (family, "") in found:
        chain.append(found[family, ""])
    out: dict[str, str] = {}
    for owner in reversed(chain):
        attrs = owner.findall(STYLE + "graphic-properties")
        if len(attrs) > 1:
            raise ValueError("invalid_file")
        if attrs:
            out.update(attrs[0].attrib)
    return out


def crop_pixels(values: list[float], image: Image.Image) -> Bounds:
    # fo:clip is a physical distance on the source image, before fitting
    # to the frame. Never guess its DPI or use the page rendering scale.
    dpi = image.info.get("dpi")
    if (
        not isinstance(dpi, tuple)
        or len(dpi) != 2
        or any(not isinstance(d, (int, float)) or not 1 <= d <= 9600 for d in dpi)
        or image.getexif().get(274, 1) != 1
    ):
        raise ValueError("invalid_file")
    top, right, bottom, left = values
    dx, dy = dpi[0] / image.width, dpi[1] / image.height
    return left * dx, top * dy, 1 - right * dx, 1 - bottom * dy


def embedded(archive: ZipFile, frame: Element, props: dict[str, str]) -> Picture:
    images = frame.findall(DRAW + "image")
    if (
        len(images) != 1
        or frame.tag != DRAW + "frame"
        or any(
            child.tag.startswith(DRAW) and child.tag != DRAW + "image"
            for child in frame
        )
        or DRAW + "corner-radius" in frame.attrib
        or props.get(DRAW + "opacity", "100%") != "100%"
        or props.get(DRAW + "image-opacity", "100%") != "100%"
        or props.get(DRAW + "color-mode", "standard") != "standard"
        or props.get(DRAW + "transparency", "0%") != "0%"
        or props.get(STYLE + "mirror", "none") != "none"
        or DRAW + "opacity-name" in props
        or props.get(STYLE + "repeat", "stretch") != "stretch"
    ):
        raise ValueError("invalid_file")
    image = images[0]
    href = image.get(LINK + "href", "").removeprefix("./")
    if (
        image.get(LINK + "type", "simple") != "simple"
        or image.get(LINK + "show", "embed") != "embed"
        or not href.startswith("Pictures/")
        or not valid_path(href)
        or any(char in href for char in "%?#")
        or href not in archive.namelist()
        or len(image)
    ):
        raise ValueError("invalid_file")
    read = partial(archive.read, href)
    raw = props.get(FO + "clip", "auto")
    if raw == "auto":
        return Picture(read)
    match = re.fullmatch(r"rect\(([^()]*)\)", raw)
    if not match:
        raise ValueError("invalid_file")
    fields = match[1].replace(",", " ").split()
    if len(fields) != 4:
        raise ValueError("invalid_file")
    offsets = [0.0 if value == "auto" else inches(value) for value in fields]
    if min(offsets) < 0:
        raise ValueError("invalid_file")
    return Picture(read, partial(crop_pixels, offsets) if any(offsets) else FULL)
