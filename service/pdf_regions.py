"""PDF text rectangles and selective OCR of embedded raster areas."""

import io
import math
import re
from collections.abc import Iterable, Iterator
from typing import Any, BinaryIO

import pypdfium2 as pdfium  # type: ignore[import-untyped]
from PIL import Image, ImageDraw
from pypdf import PdfReader

from service.blocks import CaptureSettings, Chunk, Region
from service.scans import MAX_EDGE, Box, pixels, scan
from service.segments import Block, split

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


def read_pdf(data: bytes | BinaryIO, settings: CaptureSettings) -> Iterator[Chunk]:
    reader = PdfReader(
        io.BytesIO(data) if isinstance(data, bytes) else data, strict=False
    )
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
                images = page.get_objects(filter=[pdfium.raw.FPDF_PAGEOBJ_IMAGE])
                if not settings.enabled and (texts or next(images, None) is not None):
                    yield from texts
                    continue
                regions = raster_regions(
                    rectangle(page, obj.get_bounds()) for obj in images
                )
                if not texts and not regions:
                    # Compatibility for older PDFs with recoverable inline streams.
                    yield from split(
                        Block(reader.pages[number - 1].extract_text(), page=number)
                    )
                    continue
                yield from texts
                if not regions:
                    continue
                scanned += 1
                if scanned > settings.page_limit:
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
                for zone in regions:
                    crop = pixels(zone, *image.size)
                    yield from scan(image, number, settings, crop)
                    mask.rectangle(crop, fill=255)
            finally:
                page.close()
