"""Constrained image decoding and local OCR. No file paths come from a document."""

import csv
import io
import itertools
import math
import subprocess
from collections.abc import Iterator
from dataclasses import dataclass
from typing import BinaryIO

from PIL import Image, ImageDraw, ImageOps

from service.blocks import IMAGE_TYPES, CaptureSettings, Chunk, ExtractedPage, Region
from service.segments import MAX_CHARS, clean, windows

BINARY = "/usr/bin/tesseract"
LANGUAGES = {"fr": "fra", "en": "eng", "fr+en": "fra+eng"}

MAX_PIXELS = 24_000_000
MAX_EDGE = 2600

type Box = tuple[float, float, float, float]
type Pixels = tuple[int, int, int, int]


def frames(
    fmt: str, data: bytes | BinaryIO, limit: int, *, only: int | None = None
) -> Iterator[tuple[int, int, Image.Image]]:
    with Image.open(
        io.BytesIO(data) if isinstance(data, bytes) else data,
        formats=[IMAGE_TYPES[fmt]],
    ) as source:
        count = getattr(source, "n_frames", 1)
        if count > limit or (count > 1 and IMAGE_TYPES[fmt] != "TIFF"):
            raise ValueError("parser_limit")
        for index in range(count) if only is None else [only - 1]:
            source.seek(index)
            if source.width * source.height > MAX_PIXELS or max(source.size) > 16000:
                raise ValueError("parser_limit")
            image = ImageOps.exif_transpose(source)
            if "A" in image.getbands() or "transparency" in image.info:
                opaque = Image.new("RGB", image.size, "white")
                rgba = image.convert("RGBA")
                opaque.paste(rgba, mask=rgba.getchannel("A"))
                image = opaque
            image.thumbnail((MAX_EDGE, MAX_EDGE), Image.Resampling.LANCZOS)
            yield index + 1, count, image.convert("L")


def image_page(
    fmt: str, raw: bytes | BinaryIO, settings: CaptureSettings, number: int
) -> ExtractedPage:
    if not 1 <= number <= settings.page_limit:
        raise ValueError("parser_limit")
    _, total, image = next(frames(fmt, raw, settings.page_limit, only=number))
    return read_frame(image, number, total, settings)


def read_frame(
    image: Image.Image, number: int, total: int, settings: CaptureSettings
) -> ExtractedPage:
    if not has_ink(image):
        return ExtractedPage(number=number, total=total, status="blank", chunks=[])
    if not settings.enabled:
        return ExtractedPage(number=number, total=total, status="disabled", chunks=[])
    try:
        lines = list(scan(image, number, settings))
    except ValueError as exc:
        if str(exc) not in {"ocr_failed", "ocr_missing"}:
            raise
        return ExtractedPage(
            number=number,
            total=total,
            status="failed",
            scanned=True,
            chunks=[],
            error="ocr_failed" if str(exc) == "ocr_failed" else "ocr_missing",
        )
    return ExtractedPage(
        number=number,
        total=total,
        status="ocr" if lines else "unreadable",
        scanned=True,
        chunks=lines,
    )


def has_ink(image: Image.Image) -> bool:
    darkest = image.getextrema()[0]
    if isinstance(darkest, tuple):
        raise TypeError("invalid_file")
    return darkest < 235


def pixels(box: Box, width: int, height: int) -> Pixels:
    left, top, right, bottom = box
    return (
        math.floor(left * width),
        math.floor(top * height),
        math.ceil(right * width),
        math.ceil(bottom * height),
    )


def straighten(image: Image.Image) -> float:
    # Maximize the contrast of the horizontal projection. Work on a small
    # grayscale copy so a full page needs only a few million sample points.
    sample = image.copy()
    sample.thumbnail((600, 600))
    ink = sample.point(lambda v: 255 if v < 145 else 0)

    def score(angle: float) -> int:
        rotated = ink.rotate(angle, fillcolor=0)
        profile = rotated.resize((1, rotated.height), Image.Resampling.BOX).tobytes()
        return sum((a - b) ** 2 for a, b in itertools.pairwise(profile))

    baseline = score(0)
    best = max(range(-5, 6), key=score)
    return float(best) if score(best) > baseline * 1.12 else 0.0


@dataclass(frozen=True)
class Line:
    content: str
    bounds: Pixels
    confidence: int


def ocr_command(languages: str) -> list[str]:
    return [
        BINARY,
        "stdin",
        "stdout",
        "-l",
        LANGUAGES[languages],
        "--dpi",
        "250",
        "--psm",
        "6",
        "tsv",
    ]


def recognize(image: Image.Image, languages: str) -> list[Line]:
    data = f"P5\n{image.width} {image.height}\n255\n".encode() + image.tobytes()
    try:
        job = subprocess.run(
            ocr_command(languages),
            input=data,
            stderr=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            timeout=10,
            env={"OMP_THREAD_LIMIT": "1", "LC_ALL": "C"},
            check=True,
        )
    except FileNotFoundError:
        raise ValueError("ocr_missing") from None
    except subprocess.TimeoutExpired:
        raise ValueError("parser_limit") from None
    except subprocess.CalledProcessError:
        raise ValueError("ocr_failed") from None
    words: dict[tuple[str, ...], list[tuple[str, Pixels, float]]] = {}
    for row in csv.reader(
        io.StringIO(job.stdout.decode("utf-8")), delimiter="\t", quoting=csv.QUOTE_NONE
    ):
        if len(row) != 12 or row[0] != "5" or not row[11].strip():
            continue
        x, y, w, h = map(int, row[6:10])
        words.setdefault(tuple(row[1:5]), []).append(
            (row[11], (x, y, x + w, y + h), float(row[10]))
        )
    lines: list[Line] = []
    for group in words.values():
        content = " ".join(word for word, _, _ in group)
        boxes = [box for _, box, _ in group]
        conf = round(sum(c for _, _, c in group) / len(group))
        if conf < 12 or not any(c.isalnum() for c in content):
            continue
        lines.append(
            Line(
                content,
                (
                    min(b[0] for b in boxes),
                    min(b[1] for b in boxes),
                    max(b[2] for b in boxes),
                    max(b[3] for b in boxes),
                ),
                conf,
            )
        )
    return lines


def orient(
    image: Image.Image, settings: CaptureSettings
) -> tuple[list[Line], float, tuple[int, int]]:
    best: tuple[list[Line], float, tuple[int, int]] = ([], 0, image.size)
    score = 0.0
    for right_angle in (0, 90, 270, 180):
        aligned = image.rotate(right_angle, expand=True, fillcolor=255)
        skew = straighten(aligned)
        if skew:
            aligned = aligned.rotate(
                skew, expand=True, fillcolor=255, resample=Image.Resampling.BICUBIC
            )
        lines = recognize(aligned, settings.languages)
        count = sum(len(line.content) for line in lines)
        if count:
            confidence = (
                sum(line.confidence * len(line.content) for line in lines) / count
            )
            quality = confidence**2 * math.sqrt(count)
            if quality > score:
                score = quality
                best = lines, right_angle + skew, aligned.size
            if confidence >= 85 and count >= 8:
                break
    return best


def page_region(
    line: Line, angle: float, size: tuple[int, int], zone: Pixels, page: tuple[int, int]
) -> Region:
    # Map the corners back to the unrotated original, including the offset of
    # a scanned figure inside a PDF. Store normalized, top-left coordinates.
    theta = math.radians(angle)
    c, s = math.cos(theta), math.sin(theta)
    x0, y0, x1, y1 = zone
    left, top, right, bottom = line.bounds
    points = [
        (x - size[0] / 2, y - size[1] / 2) for x in (left, right) for y in (top, bottom)
    ]
    xs = [
        max(0.0, min(1.0, ((x0 + x1) / 2 + c * x - s * y) / page[0])) for x, y in points
    ]
    ys = [
        max(0.0, min(1.0, ((y0 + y1) / 2 + s * x + c * y) / page[1])) for x, y in points
    ]
    return Region(
        left=min(xs),
        right=max(xs),
        top=min(ys),
        bottom=max(ys),
        confidence=line.confidence,
        rotation=angle,
    )


def scan(
    image: Image.Image,
    number: int,
    settings: CaptureSettings,
    zone: Pixels | None = None,
) -> Iterator[Chunk]:
    zone = zone or (0, 0, image.width, image.height)
    crop = image.crop(zone)
    if not has_ink(crop):
        return
    lines, angle, size = orient(crop, settings)
    for line in lines:
        region = page_region(line, angle, size, zone, image.size)
        # A reviewer can replace one OCR passage. Keep editable pieces
        # independent so a neighbor cannot repeat the superseded text.
        text = clean(line.content)
        if len(text) > MAX_CHARS:
            raise ValueError("parser_limit")
        for _, piece in windows(text, 550, allow_overlap=False):
            yield Chunk(page=number, body=piece, location=region)


def highlight(image: Image.Image, region: Region) -> bytes:
    left, top, right, bottom = pixels(
        (region.left, region.top, region.right, region.bottom), *image.size
    )
    padding = max(20, min(100, (bottom - top) // 2))
    bounds = (
        max(0, left - padding),
        max(0, top - padding),
        min(image.width, right + padding),
        min(image.height, bottom + padding),
    )
    crop = image.crop(bounds).convert("RGB")
    draw = ImageDraw.Draw(crop)
    draw.rectangle(
        (
            max(0, left - bounds[0] - 5),
            max(0, top - bounds[1] - 5),
            min(crop.width - 1, right - bounds[0] + 5),
            min(crop.height - 1, bottom - bounds[1] + 5),
        ),
        outline="#00786d",
        width=2,
    )
    if region.rotation:
        crop = crop.rotate(
            region.rotation,
            expand=True,
            fillcolor="white",
            resample=Image.Resampling.BICUBIC,
        )
    crop.thumbnail((1600, 1800))
    buffer = io.BytesIO()
    crop.save(buffer, format="PNG")
    return buffer.getvalue()
