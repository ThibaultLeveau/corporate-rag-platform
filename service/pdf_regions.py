"""PDF text rectangles and selective OCR of embedded raster areas."""

import ctypes
import io
import math
import re
import unicodedata
from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from typing import Any, BinaryIO, Literal

import pypdfium2 as pdfium  # type: ignore[import-untyped]
from PIL import Image, ImageChops, ImageDraw
from pypdf import PdfReader

from service import pdf_grids, pdf_layout, pdf_tables
from service.blocks import (
    CaptureSettings,
    Chunk,
    ExtractedPage,
    LayerWarning,
    PageSettings,
    PageStatus,
    Region,
)
from service.scan_quality import has_ink
from service.scans import MAX_EDGE, Box, pixels, scan

MAX_IMAGES = 1024
MAX_REGIONS = 10
MIN_AREA = 0.015


def render(page: Any) -> Image.Image:
    width, height = page.get_size()
    edge = max(width, height)
    if not 1 <= edge <= 60000:
        raise ValueError("parser_limit")
    bitmap = page.render(
        scale=min(3.0, MAX_EDGE / edge),
        grayscale=True,
        may_draw_forms=False,
        draw_annots=False,
    )
    try:
        image = bitmap.to_pil()
        if not isinstance(image, Image.Image):
            raise TypeError("invalid_file")
        return image.copy()
    finally:
        bitmap.close()


def rectangle(page: Any, box: Box) -> Box | None:
    x0, y0, x1, y1 = page.get_bbox()
    if x0 >= x1 or y0 >= y1 or not all(map(math.isfinite, box)):
        return None
    rotation = page.get_rotation()

    def point(x: float, y: float) -> tuple[float, float]:
        x = max(0.0, min(1.0, (x - x0) / (x1 - x0)))
        y = max(0.0, min(1.0, (y - y0) / (y1 - y0)))
        return {0: (x, 1 - y), 90: (y, x), 180: (1 - x, y), 270: (1 - y, 1 - x)}[
            rotation
        ]

    a, b = point(*box[:2])
    c, d = point(*box[2:])
    if a == c or b == d:
        return None
    return min(a, c), min(b, d), max(a, c), max(b, d)


def text_difference(page: Any, image: Image.Image) -> Image.Image:
    # Render the same page without text objects. A hidden OCR layer, a
    # white-on-white line or a line covered by a later drawing has no ink
    # of its own. Restore object state even for nested, shared form objects.
    inactive: list[Any] = []
    try:
        for i, obj in enumerate(
            page.get_objects(filter=[pdfium.raw.FPDF_PAGEOBJ_TEXT])
        ):
            if i >= 16000:
                raise ValueError("parser_limit")
            enabled = ctypes.c_int()
            if not pdfium.raw.FPDFPageObj_GetIsActive(obj, enabled):
                raise ValueError("invalid_file")
            if enabled.value:
                if not pdfium.raw.FPDFPageObj_SetIsActive(obj, False):
                    raise ValueError("invalid_file")
                inactive.append(obj)
        if not inactive:
            return Image.new("L", image.size)
        return ImageChops.difference(image, render(page)).point(
            lambda x: 255 if x >= 8 else 0
        )
    finally:
        for obj in inactive:
            if not pdfium.raw.FPDFPageObj_SetIsActive(obj, True):
                raise ValueError("invalid_file")


@dataclass
class Layer:
    visible: Image.Image
    warning: LayerWarning | None = None
    reread: list[Box] = field(default_factory=list)
    checked: int = 0
    glyphs: list[tuple[int, Box]] = field(default_factory=list)

    def reliable(
        self, page: Any, text: Any, start: int, raw: str, boxes: list[Box]
    ) -> bool:
        self.glyphs.clear()
        letters = sum(not ch.isspace() for ch in raw)
        area = marked = 0
        for box in boxes:
            left, top, right, bottom = pixels(box, *self.visible.size)
            size = (bottom - top) * (right - left)
            self.checked += size
            if self.checked > MAX_EDGE**2 * 16:
                raise ValueError("parser_limit")
            area += size
            marked += self.visible.crop((left, top, right, bottom)).histogram()[255]
        # Check each glyph's render mode as a visible word can share a
        # line with invisible digits. PDFium maps text and glyph indices
        # separately for generated whitespace and ligatures.
        hidden = not marked
        if not hidden:
            for index in range(start, start + len(raw)):
                char = pdfium.raw.FPDFText_GetCharIndexFromTextIndex(text, index)
                if raw[index - start].isspace():
                    continue
                if char < 0:
                    hidden = True
                    break
                # A line can have visible ink and still contain a white or
                # overpainted amount. Require ink within each glyph as well.
                bounds = rectangle(page, text.get_charbox(char))
                if not bounds:
                    hidden = True
                    break
                x, y, right, bottom = pixels(bounds, *self.visible.size)
                self.checked += (right - x) * (bottom - y)
                if self.checked > MAX_EDGE**2 * 16:
                    raise ValueError("parser_limit")
                if not self.visible.crop((x, y, right, bottom)).getbbox():
                    hidden = True
                    break
                self.glyphs.append((index - start, bounds))
                obj = pdfium.raw.FPDFText_GetTextObject(text, char)
                if obj and pdfium.raw.FPDFTextObj_GetTextRenderMode(obj) in (
                    pdfium.raw.FPDF_TEXTRENDERMODE_INVISIBLE,
                    pdfium.raw.FPDF_TEXTRENDERMODE_CLIP,
                ):
                    hidden = True
                    break
        suspect = bool(re.search(r"[\ufffd\ue000-\uf8ff]|\(cid:\d+\)", raw)) or (
            letters >= 4 and (marked < letters or area < 4 * letters)
        )
        if not hidden and not suspect:
            return True
        self.warning = "hidden" if hidden or self.warning == "hidden" else "incoherent"
        if marked:
            self.reread.extend(boxes)
        return False


def native(page: Any, number: int, layer: Layer) -> Iterator[Chunk]:
    text = page.get_textpage()
    try:
        count = text.count_chars()
        if count > 160000:
            raise ValueError("parser_limit")
        if not count:
            return
        content = str(text.get_text_range())
        for match in re.finditer(r"[^\r\n]+", content):
            line = match[0].strip()
            if not line:
                continue
            current = []
            for index in range(text.count_rects(match.start(), len(match[0]))):
                rect = rectangle(page, text.get_rect(index))
                if rect:
                    current.append(rect)
            if layer.reliable(page, text, match.start(), match[0], current):
                yield from pdf_layout.portions(match[0], layer.glyphs, number)
    finally:
        text.close()


def join_and_transpose(boxes: set[Box]) -> set[Box]:
    # Combine only complete adjacent edges, never an L shape or a wide gap.
    # Account for PDF coordinate rounding (less than half a rendered pixel).
    bands: dict[tuple[float, float], list[Box]] = {}
    for left, top, right, bottom in sorted(
        boxes, key=lambda b: (b[1], b[0], b[3], b[2])
    ):
        column = bands.setdefault((round(left, 4), round(right, 4)), [])
        if column and abs(top - column[-1][3]) <= 0.5 / MAX_EDGE:
            x0, y0, x1, y1 = column.pop()
            left, top = min(x0, left), y0
            right, bottom = max(x1, right), max(y1, bottom)
        column.append((left, top, right, bottom))
    # Swap axes. A second pass joins the other direction and restores the
    # original coordinate system for native text masking and citation previews.
    return {(y, x, b, r) for column in bands.values() for x, y, r, b in column}


def raster_regions(placements: Iterable[Box | None]) -> list[Box]:
    boxes: set[Box] = set()
    for count, rect in enumerate(placements, 1):
        if count > MAX_IMAGES:
            raise ValueError("parser_limit")
        if rect:
            boxes.add(rect)
    if len(boxes) > 1:
        boxes = join_and_transpose(join_and_transpose(boxes))
    regions = [
        box for box in boxes if (box[2] - box[0]) * (box[3] - box[1]) >= MIN_AREA
    ]
    if len(regions) > MAX_REGIONS:
        raise ValueError("parser_limit")
    return sorted(regions, key=lambda b: (b[1], b[0], b[3], b[2]))


@contextmanager
def open_pdf(data: bytes | BinaryIO) -> Iterator[tuple[Any, PdfReader]]:
    reader = PdfReader(
        io.BytesIO(data) if isinstance(data, bytes) else data, strict=False
    )
    if reader.is_encrypted:
        raise ValueError("encrypted")
    if len(reader.pages) > 300:
        raise ValueError("parser_limit")
    with pdfium.PdfDocument(data) as document:
        if len(document) != len(reader.pages):
            raise ValueError("invalid_file")
        yield document, reader


def merge(texts: list[Chunk], recognized: list[Chunk]) -> list[Chunk]:
    # Identical labels can occur several times. Suppress only the same
    # transcription at the same place. Never fold distinct technical IDs.
    def key(c: Chunk) -> str:
        return " ".join(c.body.split())

    locations: dict[str, list[Region]] = {}
    for chunk in texts:
        if isinstance(chunk.location, Region):
            locations.setdefault(key(chunk), []).append(chunk.location)

    def overlaps(a: Region, b: Region) -> bool:
        width = max(0.0, min(a.right, b.right) - max(a.left, b.left))
        height = max(0.0, min(a.bottom, b.bottom) - max(a.top, b.top))
        smaller = min((r.right - r.left) * (r.bottom - r.top) for r in (a, b))
        return width * height >= 0.7 * smaller

    result = list(texts)
    for chunk in recognized:
        region = chunk.location
        if isinstance(region, Region):
            seen = locations.setdefault(key(chunk), [])
            if any(overlaps(existing, region) for existing in seen):
                continue
            seen.append(region)
        result.append(chunk)
    return result


def page_label(document: Any, index: int) -> str | None:
    # Query the length first. get_page_label allocates its UTF-16 buffer
    # directly from the file's page label tree. Ignore unsafe display hints.
    size = pdfium.raw.FPDF_GetPageLabel(document, index, None, 0)
    if not 2 < size <= 194 or size % 2:
        return None
    try:
        label = str(document.get_page_label(index))
    except UnicodeError:
        return None
    if "\ufffd" in label or any(
        unicodedata.category(c).startswith("C")
        or unicodedata.category(c) in {"Zl", "Zp"}
        for c in label
    ):
        return None
    return label.strip() or None


def surface(
    page: Any, reader: PdfReader, number: int
) -> tuple[Image.Image, Layer, list[Chunk]]:
    from service import pdf_forms

    image = render(page)
    layer = Layer(text_difference(page, image))
    controls = pdf_forms.prepare(reader, number, page, image, layer.visible)
    texts = list(native(page, number, layer))
    if controls:
        texts = pdf_forms.bind(texts, controls, image)
    return image, layer, texts


def preview(data: bytes | BinaryIO, number: int) -> Image.Image:
    with open_pdf(data) as (document, reader):
        page = document[number - 1]
        try:
            if "/Annots" in reader.pages[number - 1]:
                return surface(page, reader, number)[0]
            return render(page)
        finally:
            page.close()


def inspect_page(
    document: Any, reader: PdfReader, settings: CaptureSettings, number: int, used: int
) -> ExtractedPage:
    page = document[number - 1]
    try:
        image, layer, texts = surface(page, reader, number)
        regions = raster_regions(
            rectangle(page, obj.get_bounds())
            for obj in page.get_objects(filter=[pdfium.raw.FPDF_PAGEOBJ_IMAGE])
        )
        if isinstance(settings, PageSettings) and settings.force:
            # The rendered page is the only evidence for a forced read.
            texts.clear()
        has_scan = settings.enabled and (regions or not texts)
        grids = (
            pdf_grids.detect(image)
            if (len(texts) >= 4 or has_scan) and not layer.warning
            else []
        )
        ruled: set[pdf_grids.Grid] = set()
        if layer.reread and texts:
            # Text regions that failed validation remain unmasked. A full
            # pass covers suspect lines outside image objects, too.
            regions = [(0.0, 0.0, 1.0, 1.0)]

        def report(
            status: PageStatus,
            scanned: bool = False,
            error: Literal["ocr_missing", "ocr_failed"] | None = None,
        ) -> ExtractedPage:
            return ExtractedPage(
                layer_warning=layer.warning,
                number=number,
                total=len(document),
                status=status,
                chunks=pdf_tables.order(
                    texts, page_label(document, number - 1), grids, ruled
                ),
                scanned=scanned,
                error=error,
            )

        if not regions and texts:
            return report("native")
        if not texts:
            # One pass also handles scans split into multiple tiles.
            areas = [(0, 0, image.width, image.height)]
        else:
            mask = ImageDraw.Draw(image)
            for chunk in texts:
                loc = chunk.location
                if isinstance(loc, Region):
                    mask.rectangle(
                        pixels((loc.left, loc.top, loc.right, loc.bottom), *image.size),
                        fill=255,
                    )
            areas = [pixels(zone, *image.size) for zone in regions]

        had_native = bool(texts)
        scanned = missing = False
        for crop in areas:
            if not has_ink(image.crop(crop)):
                continue
            if not settings.enabled:
                return report("disabled")
            if used >= settings.page_limit:
                raise ValueError("parser_limit")
            scanned = True
            for grid in grids:
                if grid not in ruled and pdf_grids.clear_rules(image, grid, crop):
                    ruled.add(grid)
            try:
                recognized = list(
                    scan(image, number, settings, crop, separate_columns=True)
                )
            except ValueError as exc:
                if str(exc) == "ocr_missing":
                    return report("failed", True, "ocr_missing")
                if str(exc) == "ocr_failed":
                    return report("failed", True, "ocr_failed")
                raise
            if not recognized:
                missing = True
            texts = merge(texts, recognized)
            ImageDraw.Draw(image).rectangle(crop, fill=255)

        if missing:
            return report("unreadable", True)
        if scanned:
            return report("mixed" if had_native else "ocr", True)
        return report("native" if had_native else "blank")
    finally:
        page.close()


def pdf_page(
    data: bytes | BinaryIO, settings: CaptureSettings, number: int, used: int
) -> ExtractedPage:
    with open_pdf(data) as (document, reader):
        if not 1 <= number <= len(document):
            raise ValueError("invalid_file")
        return inspect_page(document, reader, settings, number, used)


def read_pdf(
    data: bytes | BinaryIO, settings: CaptureSettings, *, complete: bool = False
) -> Iterator[Chunk]:
    scanned = 0
    with open_pdf(data) as (document, reader):
        for number in range(1, len(document) + 1):
            result = inspect_page(document, reader, settings, number, scanned)
            if result.error:
                raise ValueError(result.error)
            if complete and result.status in {"unreadable", "failed", "disabled"}:
                raise ValueError(
                    "ocr_disabled" if result.status == "disabled" else "ocr_failed"
                )
            scanned += result.scanned
            yield from result.chunks
