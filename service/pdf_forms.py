"""Read normal appearances without starting an interactive form environment."""

import io
from dataclasses import dataclass
from typing import Any

import pypdfium2 as pdfium  # type: ignore[import-untyped]
from PIL import Image, ImageDraw
from pypdf import PdfReader, PdfWriter
from pypdf.generic import ContentStream, DictionaryObject, NameObject

from service import pdf_regions
from service.blocks import Chunk, FormField, Fragment, Region
from service.pdf_widgets import Expected, box, intersect, resolve, sequence, widgets
from service.scans import MAX_EDGE, Box, pixels


@dataclass
class Control:
    expected: Expected
    area: Box
    visual: Image.Image


def appearance(expected: Expected) -> bytes | None:
    stream = expected.normal
    if stream.get("/Subtype") != "/Form" or any(
        k in stream for k in ("/F", "/Ref", "/Group", "/OC")
    ):
        return None
    if "/Matrix" in stream and sequence(stream.get("/Matrix"), 6) != [1, 0, 0, 1, 0, 0]:
        return None
    x, y, width, height = box(stream.get("/BBox"))
    if x != 0 or y != 0 or min(width, height) < 1 or max(width, height) > 2000:
        return None
    resources = resolve(stream.get("/Resources"))
    if resources is not None and (
        not isinstance(resources, DictionaryObject)
        or set(resources) - {"/ProcSet", "/Font"}
    ):
        return None
    filters = resolve(stream.get("/Filter"))
    if (
        filters is not None
        and filters != "/FlateDecode"
        and filters != ["/FlateDecode"]
    ):
        return None
    # Copy only this object's drawing commands and local fonts to a blank
    # surface. Never load a catalog, annotation actions or other field states.
    data = stream.get_data()
    if len(data) > 256 * 1024:
        raise ValueError("parser_limit")
    writer = PdfWriter()
    page = writer.add_blank_page(width, height)
    drawing = ContentStream(None, writer)
    drawing.set_data(data)
    page.replace_contents(drawing)
    if isinstance(resources, DictionaryObject):
        page[NameObject("/Resources")] = resources.clone(writer)
    buf = io.BytesIO()
    writer.write(buf)
    if buf.tell() > 4 * 1024**2:
        raise ValueError("parser_limit")
    return buf.getvalue()


def read(expected: Expected) -> Image.Image | None:
    content = appearance(expected)
    if not content:
        return None
    with pdfium.PdfDocument(content) as document:
        page = document[0]
        try:
            image = pdf_regions.render(page)
            if expected.checked is not None:
                # The selected state must also be visible within the border.
                if min(image.size) < 12:
                    return None
                w, h = image.size
                core = image.crop((w // 4, h // 4, w - w // 4, h - h // 4))
                marked = sum(core.histogram()[:140])
                if expected.checked:
                    if not max(4, core.width * core.height // 40) <= marked:
                        return None
                elif marked:
                    return None
            else:
                layer = pdf_regions.Layer(pdf_regions.text_difference(page, image))
                lines = list(pdf_regions.native(page, 1, layer))
                text = " ".join(" ".join(line.body for line in lines).split())
                if layer.warning or text != expected.value:
                    return None
                for line in lines:
                    loc = line.location
                    if (
                        not isinstance(loc, Region)
                        or min(loc.left, loc.top, 1 - loc.bottom, 1 - loc.right) <= 0
                    ):
                        return None
            return image
        finally:
            page.close()


def prepare(
    reader: PdfReader, number: int, page: Any, image: Image.Image, visible: Image.Image
) -> list[Control]:
    controls = []
    budget = MAX_EDGE**2 * 2
    coverage = ImageDraw.Draw(visible)
    for widget in widgets(reader, number):
        area = pdf_regions.rectangle(page, widget.area)
        if not area:
            continue
        coords = pixels(area, *image.size)
        image.paste(255, coords)
        coverage.rectangle(coords, fill=0)
        expected = widget.expected
        if not expected or page.get_rotation():
            continue
        left, bottom, right, top = page.get_bbox()
        x0, y0, x1, y1 = widget.area
        if not left <= x0 < x1 <= right or not bottom <= y0 < y1 <= top:
            continue
        if min(x1 - x0, y1 - y0) < 5:
            continue
        _, _, w, h = box(expected.normal.get("/BBox"))
        budget -= int(9 * abs(w * h)) + (coords[2] - coords[0]) * (
            coords[3] - coords[1]
        )
        if budget < 0:
            raise ValueError("parser_limit")
        visual = read(expected)
        if visual:
            controls.append(Control(expected, area, visual))
    return controls


def caption(texts: list[Chunk], area: Box) -> int | None:
    left, top, right, bottom = area
    before = []
    above = []
    for i, chunk in enumerate(texts):
        loc = chunk.location
        if (
            not isinstance(loc, Region)
            or not chunk.fragment
            or chunk.fragment.text != chunk.body
            or len(chunk.body) > 160
        ):
            continue
        middle = (loc.top + loc.bottom) / 2
        if top <= middle <= bottom and 0 <= left - loc.right <= 0.3:
            before.append(i)
        elif (
            0 <= top - loc.bottom <= 0.036
            and abs(loc.left - left) <= 0.025
            and left < loc.right
        ):
            above.append(i)
        elif top <= middle <= bottom and 0 <= loc.left - right <= 0.055:
            before.append(i)
    choices = before or above
    return choices[0] if len(choices) == 1 else None


def bind(
    texts: list[Chunk], controls: list[Control], image: Image.Image
) -> list[Chunk]:
    candidates = [caption(texts, c.area) for c in controls]
    result = list(texts)
    for i, c in zip(candidates, controls, strict=True):
        if i is None or candidates.count(i) != 1:
            continue
        label = texts[i]
        loc = label.location
        if not isinstance(loc, Region):
            continue
        area = (
            min(loc.left, c.area[0]),
            min(loc.top, c.area[1]),
            max(loc.right, c.area[2]),
            max(loc.bottom, c.area[3]),
        )
        if any(other is not c and intersect(area, other.area) for other in controls):
            continue
        expected = c.expected
        control = FormField(
            type=expected.kind,
            label=label.body,
            value=expected.value,
            checked=expected.checked,
        )
        body = control.label + "\n" + control.value
        result[i] = Chunk(
            body=body,
            fragment=Fragment(text=body, start=0),
            page=label.page,
            location=Region(
                left=area[0], top=area[1], right=area[2], bottom=area[3], field=control
            ),
        )
        x, y, right, bottom = pixels(c.area, *image.size)
        image.paste(c.visual.resize((right - x, bottom - y)), (x, y))
    return result
