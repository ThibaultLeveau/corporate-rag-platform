"""Reconstruct only the on-slide picture pixels that can be used as evidence."""

from collections.abc import Callable, Iterator
from dataclasses import dataclass
from functools import partial
from io import BytesIO
from math import ceil, floor

from PIL import Image, ImageOps

from service import scans, slides
from service.blocks import CaptureSettings, Chunk, ExtractedPage, Region
from service.scan_quality import has_ink
from service.segments import bounded
from service.sheet_issues import SheetIssues

type Bounds = tuple[float, float, float, float]
FULL: Bounds = (0, 0, 1, 1)


@dataclass(frozen=True)
class Picture:
    read: Callable[[], bytes]
    crop: Bounds | Callable[[Image.Image], Bounds] = FULL
    horizontal: bool = False
    vertical: bool = False
    formats: tuple[str, ...] = ("PNG", "JPEG", "BMP", "WEBP", "TIFF", "GIF")


@dataclass(frozen=True)
class Shape:
    bounds: Bounds | None
    content: str | slides.Table | Picture | None
    layer: tuple[int, ...] = ()


def intersection(a: Bounds, b: Bounds) -> Bounds | None:
    x, y, r, d = max(a[0], b[0]), max(a[1], b[1]), min(a[2], b[2]), min(a[3], b[3])
    return (x, y, r, d) if x < r and y < d else None


def clip(bounds: Bounds, frame: Bounds) -> Bounds:
    x, y, right, bottom = frame
    return (
        (bounds[0] - x) / (right - x),
        (bounds[1] - y) / (bottom - y),
        (bounds[2] - x) / (right - x),
        (bounds[3] - y) / (bottom - y),
    )


def inward(box: Bounds, size: tuple[int, int]) -> scans.Pixels:
    w, h = size
    return ceil(box[0] * w), ceil(box[1] * h), floor(box[2] * w), floor(box[3] * h)


def picture_pixels(
    pic: Picture, masks: list[Bounds], frame: Bounds, visible: Bounds
) -> tuple[Image.Image, int]:
    # Crop and cover before resampling. Pixels immediately outside a crop
    # must not bleed back through interpolation or the region preview.
    with Image.open(BytesIO(pic.read()), formats=pic.formats) as source:
        count = source.width * source.height
        if count > scans.MAX_PIXELS or max(source.size) > 16000:
            raise ValueError("parser_limit")
        if getattr(source, "n_frames", 1) != 1:
            raise ValueError("invalid_file")
        oriented = ImageOps.exif_transpose(source)
        crop = pic.crop(source) if callable(pic.crop) else pic.crop
        if intersection(crop, FULL) != crop:
            raise ValueError("invalid_file")
        cut = inward(crop, oriented.size)
        if cut[0] >= cut[2] or cut[1] >= cut[3]:
            raise ValueError("invalid_file")
        raster = oriented.crop(cut)
        if "A" in raster.getbands() or "transparency" in raster.info:
            rgba = raster.convert("RGBA")
            raster = Image.new("L", rgba.size, 255)
            raster.paste(rgba.convert("L"), mask=rgba.getchannel("A"))
        else:
            raster = raster.convert("L")
    if pic.horizontal:
        raster = ImageOps.mirror(raster)
    if pic.vertical:
        raster = ImageOps.flip(raster)
    w, h = raster.size
    for mask in masks:
        area = intersection(mask, visible)
        if area:
            l, t, r, d = clip(area, frame)
            raster.paste(255, (floor(l * w), floor(t * h), ceil(r * w), ceil(d * h)))
    cut = inward(clip(visible, frame), raster.size)
    if cut[0] >= cut[2] or cut[1] >= cut[3]:
        raise ValueError("invalid_file")
    return raster.crop(cut), count


@dataclass(frozen=True)
class Layout:
    number: int
    total: int
    size: tuple[int, int]
    shapes: list[Shape]
    issues: SheetIssues | None = None

    def pictures(self) -> Iterator[tuple[int, scans.Pixels, Image.Image]]:
        count = budget = 0
        # Navigation dictates reading order. Render in stable paint order so
        # a later keyboard stop never uncovers an earlier drawing layer.
        layers = sorted(enumerate(self.shapes), key=lambda pair: pair[1].layer)
        for pos, (index, shape) in enumerate(layers):
            if not isinstance(shape.content, Picture):
                continue
            if not shape.bounds:
                raise ValueError("invalid_file")
            visible = intersection(FULL, shape.bounds)
            if not visible:
                continue
            count += 1
            if count > 10:
                raise ValueError("parser_limit")
            masks = []
            for _, later in layers[pos + 1 :]:
                # An unknown foreground position could conceal a private part.
                if later.bounds is None:
                    raise ValueError("invalid_file")
                masks.append(later.bounds)
            zone = inward(visible, self.size)
            if zone[0] >= zone[2] or zone[1] >= zone[3]:
                continue
            image, pixels = picture_pixels(shape.content, masks, shape.bounds, visible)
            budget += pixels
            if budget > 48_000_000:
                raise ValueError("parser_limit")
            yield (
                index,
                zone,
                image.resize(
                    (zone[2] - zone[0], zone[3] - zone[1]), Image.Resampling.LANCZOS
                ),
            )

    def preview(self) -> Image.Image:
        canvas = Image.new("L", self.size, 255)
        for _, zone, image in self.pictures():
            canvas.paste(image, zone)
        return canvas

    def recognize(
        self, policy: CaptureSettings, used: int
    ) -> dict[int, list[Chunk]] | ExtractedPage:
        graphics: dict[int, list[Chunk]] = {}
        for index, zone, image in self.pictures():
            if not has_ink(image):
                continue
            if not policy.enabled:
                return ExtractedPage(
                    number=self.number, total=self.total, status="disabled", chunks=[]
                )
            if used >= policy.page_limit:
                raise ValueError("parser_limit")
            canvas = Image.new("L", self.size, 255)
            canvas.paste(image, zone)
            try:
                lines = list(scans.scan(canvas, self.number, policy, zone))
            except ValueError as exc:
                if str(exc) not in {"ocr_missing", "ocr_failed"}:
                    raise
                return ExtractedPage(
                    number=self.number,
                    total=self.total,
                    status="failed",
                    scanned=True,
                    chunks=[],
                    error="ocr_missing" if str(exc) == "ocr_missing" else "ocr_failed",
                )
            if not lines:
                return ExtractedPage(
                    number=self.number,
                    total=self.total,
                    status="unreadable",
                    scanned=True,
                    chunks=[],
                )
            graphics[index] = lines
        return graphics

    def read(self, policy: CaptureSettings, used: int) -> ExtractedPage:
        graphics = self.recognize(policy, used)
        if isinstance(graphics, ExtractedPage):
            return graphics
        scanned = bool(graphics)
        items: list[str | slides.Table | slides.Illustration] = []
        for index, shape in enumerate(self.shapes):
            if isinstance(shape.content, Picture):
                if index in graphics:
                    items.append(
                        slides.Illustration(
                            partial(annotate, graphics[index], self.number)
                        )
                    )
            elif shape.content is not None:
                items.append(shape.content)
        blocks = slides.ordered(self.number, items)
        if self.issues is not None:
            blocks = self.issues.extract(blocks)
        chunks = bounded(
            (c.model_copy(update={"page": self.number}) for c in blocks),
            allow_empty=True,
        )
        native = any(not isinstance(c.location, Region) for c in chunks)
        return ExtractedPage(
            number=self.number,
            total=self.total,
            status=(
                "mixed"
                if scanned and native
                else "ocr"
                if scanned
                else "native"
                if chunks
                else "blank"
            ),
            scanned=scanned,
            chunks=chunks,
        )


def annotate(
    lines: list[Chunk], number: int, block: int, section: str | None
) -> Iterator[Chunk]:
    for c in lines:
        if not isinstance(c.location, Region):
            raise TypeError("invalid_file")
        region = c.location.model_copy(update={"slide": number, "block": block})
        yield c.model_copy(update={"location": region, "section": section})
