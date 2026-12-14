"""Resolve inline picture frames without relying on a page layout engine."""

from dataclasses import replace
from io import BytesIO
from xml.etree.ElementTree import Element
from zipfile import ZipFile

from defusedxml.ElementTree import iterparse

from service import odf_drawing as odf
from service.odf import DRAW, TEXT
from service.presentation_xml import NS, A, flag, one, picture
from service.word_blocks import Graphic

WP = "{" + NS + "drawingml/2006/wordprocessingDrawing}"
URI = NS + "drawingml/2006/picture"
PIC = "{" + URI + "}"
FORMATS = ("PNG", "JPEG")


MC = "{" + NS + "markup-compatibility/2006}"
WPS = "http://schemas.microsoft.com/office/word/2010/wordprocessingShape"


def namespace(value: object) -> tuple[str, str]:
    if (
        not isinstance(value, tuple)
        or len(value) != 2
        or not isinstance(value[0], str)
        or not isinstance(value[1], str)
    ):
        raise ValueError("invalid_file")
    return value[0], value[1]


def verify_choice(archive: ZipFile) -> None:
    # ElementTree expands element names but leaves Requires prefixes as text.
    # Reject rebinding anywhere in the story, including on an inner Choice.
    root = False
    accepted = False
    for event, value in iterparse(
        BytesIO(archive.read("word/document.xml")),
        events=("start-ns", "start"),
        forbid_dtd=True,
    ):
        if event == "start":
            root = True
        else:
            prefix, uri = namespace(value)
            if prefix == "wps":
                if accepted or root or uri != WPS:
                    raise ValueError("invalid_file")
                accepted = True
    if not accepted:
        raise ValueError("invalid_file")


def selected(item: Element) -> Element:
    from service.ooxml import W

    # Writer stores a legacy VML fallback after the current inline drawing.
    # Never traverse the fallback or concatenate both representations.
    if (
        len(item) != 2
        or item[0].tag != MC + "Choice"
        or item[0].get("Requires") != "wps"
        or item[1].tag != MC + "Fallback"
        or len(item[0]) != 1
    ):
        raise ValueError("invalid_file")
    return one(item[0], W + "drawing")


def fitted(width: float, height: float) -> tuple[int, int]:
    if min(width, height) <= 0 or max(width, height) > 10**12:
        raise ValueError("invalid_file")
    scale = 2600 / max(width, height)
    return max(1, round(width * scale)), max(1, round(height * scale))


def word(archive: ZipFile, drawing: Element) -> Graphic | None:
    inline = one(drawing, WP + "inline")
    if len(drawing) != 1:
        raise ValueError("invalid_file")
    if flag(one(inline, WP + "docPr").get("hidden", "0")):
        return None
    content = one(inline, A + "graphic/" + A + "graphicData")
    if len(content) != 1 or content.get("uri") != URI:
        raise ValueError("invalid_file")
    frame = one(content, PIC + "pic")
    if flag(one(frame, PIC + "nvPicPr/" + PIC + "cNvPr").get("hidden", "0")):
        return None
    extent = one(inline, WP + "extent")
    width, height = int(extent.attrib["cx"]), int(extent.attrib["cy"])
    if width == 0 or height == 0:
        return None
    transform = one(frame, PIC + "spPr/" + A + "xfrm")
    if int(transform.get("rot", "0")) != 0 or any(
        c.tag in {A + "effectLst", A + "effectDag", A + "scene3d", A + "sp3d"}
        for c in frame.iter()
    ):
        raise ValueError("invalid_file")
    raster = picture(archive, "word/document.xml", frame, namespace=PIC)
    return Graphic(replace(raster, formats=FORMATS), fitted(width, height))


def writer(archive: ZipFile, styles: odf.Styles, frame: Element) -> Graphic | None:
    if frame.get(DRAW + "display") in {"none", "printer"}:
        return None
    if (
        frame.get(TEXT + "anchor-type") != "as-char"
        or DRAW + "transform" in frame.attrib
    ):
        raise ValueError("invalid_file")
    width = odf.inches(frame.attrib[odf.SVG + "width"])
    height = odf.inches(frame.attrib[odf.SVG + "height"])
    if width == 0 or height == 0:
        return None
    props = odf.properties(styles, frame)
    if props.get(DRAW + "display") in {"none", "printer"}:
        return None
    image = one(frame, DRAW + "image")
    # Writer exports a single empty paragraph even for a pure bitmap.
    # No visible caption, embedded replacement or linked object is stripped.
    if (
        len(image) == 1
        and image[0].tag == TEXT + "p"
        and not len(image[0])
        and not image[0].text
        and not image[0].attrib
    ):
        image.remove(image[0])
    raster = odf.embedded(archive, frame, props)
    return Graphic(replace(raster, formats=FORMATS), fitted(width, height))
