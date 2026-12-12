"""PDF text rectangles and selective OCR of embedded raster areas."""

import io
import math
import re
from collections.abc import Iterator
from typing import Any

import pypdfium2 as pdfium  # type: ignore[import-untyped]
from PIL import Image, ImageDraw
from pypdf import PdfReader

from service.blocks import CaptureSettings, Chunk, Region
from service.scans import MAX_EDGE, Box, pixels, scan
from service.segments import Block, split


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


def native(page: Any, number: int) -> Iterator[Chunk]:
    text = page.get_textpage()
    try:
        count = text.count_chars()
        if count > 160000:
            raise ValueError("parser_limit")
        if not count:
            return
        content = str(text.get_text_range())
        rows: list[str] = []
        boxes: list[Box] = []

        def flush() -> Iterator[Chunk]:
            if not rows:
                return
            location = (
                Region(
                    left=min(b[0] for b in boxes),
                    top=min(b[1] for b in boxes),
                    right=max(b[2] for b in boxes),
                    bottom=max(b[3] for b in boxes),
                )
                if boxes
                else None
            )
            for chunk in split(Block("\n".join(rows), page=number)):
                yield Chunk(page=number, body=chunk.body, location=location)
            rows.clear()
            boxes.clear()

        for match in re.finditer(r"[^\r\n]+", content):
            line = match[0].strip()
            if not line:
                continue
            current = []
            for index in range(text.count_rects(match.start(), len(match[0]))):
                rect = rectangle(page, text.get_rect(index))
                if rect:
                    current.append(rect)
            if sum(map(len, rows)) + len(line) > 490 or (
                current
                and boxes
                and (
                    current[0][1] - boxes[-1][3] > 0.025
                    or current[0][1] < boxes[-1][1] - 0.02
                )
            ):
                yield from flush()
            boxes.extend(current)
            rows.append(line)
        yield from flush()
    finally:
        text.close()


def read_pdf(data: bytes, settings: CaptureSettings) -> Iterator[Chunk]:
    reader = PdfReader(io.BytesIO(data), strict=False)
    if reader.is_encrypted:
        raise ValueError("encrypted")
    if len(reader.pages) > 300:
        raise ValueError("parser_limit")
    scanned = 0
    with pdfium.PdfDocument(data) as document:
        if len(document) != len(reader.pages):
            raise ValueError("invalid_file")
        for number, page in enumerate(document, 1):
            try:
                texts = list(native(page, number))
                regions: set[Box] = set()
                for obj in page.get_objects(filter=[pdfium.raw.FPDF_PAGEOBJ_IMAGE]):
                    rect = rectangle(page, obj.get_bounds())
                    if rect and (rect[2] - rect[0]) * (rect[3] - rect[1]) >= 0.015:
                        regions.add(rect)
                if not texts and not regions:
                    # Compatibility for older PDFs with recoverable inline streams.
                    yield from split(
                        Block(reader.pages[number - 1].extract_text(), page=number)
                    )
                    continue
                yield from texts
                if not settings.enabled or not regions:
                    continue
                scanned += 1
                if scanned > settings.page_limit or len(regions) > 10:
                    raise ValueError("parser_limit")
                image = render(page)
                if not texts:
                    # One pass also handles scans split into multiple tiles.
                    yield from scan(image, number, settings)
                    continue
                # Exclude native text and areas already read, including invisible
                # OCR layers over full-page image scans.
                mask = ImageDraw.Draw(image)
                for chunk in texts:
                    loc = chunk.location
                    if isinstance(loc, Region):
                        mask.rectangle(
                            pixels(
                                (loc.left, loc.top, loc.right, loc.bottom), *image.size
                            ),
                            fill=255,
                        )
                for zone in sorted(regions, key=lambda box: (box[1], box[0])):
                    crop = pixels(zone, *image.size)
                    yield from scan(image, number, settings, crop)
                    mask.rectangle(crop, fill=255)
            finally:
                page.close()
