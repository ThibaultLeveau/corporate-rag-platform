"""Constrained image decoding and local OCR. No file paths come from a document."""

import csv
import io
import itertools
import math
import re
import subprocess
from collections.abc import Iterator
from dataclasses import dataclass, replace
from typing import BinaryIO

from PIL import Image, ImageDraw, ImageOps

from service import image_containers
from service.blocks import (
    IMAGE_TYPES,
    CaptureSettings,
    Chunk,
    ExtractedPage,
    OcrLanguage,
    Region,
    UncertainValue,
    ValueKind,
)
from service.scan_quality import apply, has_ink, prepare
from service.segments import MAX_CHARS, clean, windows

BINARY = "/usr/bin/tesseract"
LANGUAGES = {"fr": "fra", "en": "eng", "fr+en": "fra+eng"}

MAX_PIXELS = 24_000_000
MAX_EDGE = 2600

type Box = tuple[float, float, float, float]
type Pixels = tuple[int, int, int, int]
type Word = tuple[str, Pixels, float]


def frames(
    fmt: str, data: bytes | BinaryIO, limit: int, *, only: int | None = None
) -> Iterator[tuple[int, int, Image.Image]]:
    stream = io.BytesIO(data) if isinstance(data, bytes) else data
    codec = IMAGE_TYPES[fmt]
    expected = None
    if codec == "GIF":
        expected = image_containers.gif_count(stream, limit, MAX_PIXELS)
    elif codec == "HEIF":
        image_containers.prepare_heif(stream)
    with Image.open(stream, formats=[codec]) as source:
        count = getattr(source, "n_frames", 1)
        if expected is not None and count != expected:
            raise ValueError("invalid_file")
        if codec == "HEIF" and (count != 1 or not source.info.get("primary")):
            raise ValueError("image_sequence")
        if count > limit or (count > 1 and codec not in {"TIFF", "GIF"}):
            raise ValueError("parser_limit")
        for index in range(count) if only is None else [only - 1]:
            source.seek(index)
            if source.width * source.height > MAX_PIXELS or max(source.size) > 16000:
                raise ValueError("parser_limit")
            source.load()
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
class ScoredValue:
    kind: ValueKind
    start: int
    end: int
    confidence: int


@dataclass(frozen=True)
class Line:
    content: str
    bounds: Pixels
    confidence: int
    languages: OcrLanguage | None = None
    values: tuple[ScoredValue, ...] = ()
    words: tuple[Word, ...] = ()


CURRENCIES = frozenset(
    {"€", "$", "£", "¥", "EUR", "USD", "GBP", "CHF", "CAD", "JPY", "AUD"}
)


def value_kind(word: str, previous: str, following: str) -> ValueKind | None:
    token = word.strip("()[]{}.,;:")
    if not any(ch.isdigit() for ch in token):
        if "_" in token and token.isupper():
            return "reference"
        return None
    if re.fullmatch(r"\d{1,4}[-/.]\d{1,2}[-/.]\d{1,4}", token):
        return "date"
    if (
        re.search(r"[€$£¥]", token)
        or re.fullmatch(r"[-+\d.,]+", token)
        and (
            previous.upper() in CURRENCIES
            or following.upper().rstrip(".,;:") in CURRENCIES
        )
    ):
        return "amount"
    return "reference" if any(ch.isalpha() for ch in token) else "number"


def value_scores(tokens: list[str], scores: list[float]) -> Iterator[ScoredValue]:
    # The normalized content joins TSV words with single spaces. Track offsets while
    # assembling the line so repeated numbers point to their own occurrence.
    start = 0
    for i, (word, score) in enumerate(zip(tokens, scores, strict=True)):
        kind = value_kind(
            word,
            tokens[i - 1] if i else "",
            tokens[i + 1] if i + 1 < len(tokens) else "",
        )
        if word and kind and 0 <= score <= 100:
            yield ScoredValue(kind, start, start + len(word), round(score))
        start += len(word) + 1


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


def recognized_line(
    group: tuple[Word, ...], languages: OcrLanguage | None = None
) -> Line | None:
    tokens = [clean(word) for word, _, _ in group]
    content = " ".join(tokens)
    boxes = [box for _, box, _ in group]
    scores = [c for _, _, c in group]
    measured = [score for score in scores if 0 <= score <= 100]
    if not measured:
        return None
    conf = round(sum(measured) / len(measured))
    if conf < 12 or not any(c.isalnum() for c in content):
        return None
    return Line(
        content,
        (
            min(b[0] for b in boxes),
            min(b[1] for b in boxes),
            max(b[2] for b in boxes),
            max(b[3] for b in boxes),
        ),
        conf,
        languages=languages,
        values=tuple(value_scores(tokens, scores)),
        words=group,
    )


def separate(line: Line, width: int) -> Iterator[Line]:
    # Split before computing page coordinates. This is the coordinate
    # space of the selected orientation, including any deskew.
    breaks = [
        i
        for i, (previous, word) in enumerate(itertools.pairwise(line.words), 1)
        if word[1][0] - previous[1][2]
        >= max(0.032 * width, 1.5 * (line.bounds[3] - line.bounds[1]))
    ]
    if not breaks:
        yield line
        return
    parts: list[Line] = []
    for start, end in itertools.pairwise([0, *breaks, len(line.words)]):
        part = recognized_line(line.words[start:end], line.languages)
        if part is None:
            # Never silently discard a symbol or a low-confidence amount.
            yield line
            return
        parts.append(part)
    yield from parts


def recognize(image: Image.Image, languages: str) -> list[Line]:
    data = f"P5\n{image.width} {image.height}\n255\n".encode() + image.tobytes()
    try:
        job = subprocess.run(
            ocr_command(languages),
            input=data,
            capture_output=True,
            timeout=10,
            env={"OMP_THREAD_LIMIT": "1", "LC_ALL": "C"},
            check=False,
        )
    except FileNotFoundError:
        raise ValueError("ocr_missing") from None
    except subprocess.TimeoutExpired:
        raise ValueError("parser_limit") from None
    # The packaged engine exits successfully when just one of the two
    # languages loads. Classify its C-locale diagnosis before reading any TSV.
    # Never forward the engine output or paths to the application or logs.
    if (
        b"Failed loading language" in job.stderr
        or b"Error opening data file" in job.stderr
    ):
        raise ValueError("ocr_missing")
    if job.returncode:
        raise ValueError("ocr_failed")
    words: dict[tuple[str, ...], list[Word]] = {}
    for row in csv.reader(
        io.StringIO(job.stdout.decode("utf-8")), delimiter="\t", quoting=csv.QUOTE_NONE
    ):
        if len(row) != 12 or row[0] != "5" or not row[11].strip():
            continue
        x, y, w, h = map(int, row[6:10])
        words.setdefault(tuple(row[1:5]), []).append(
            (row[11], (x, y, x + w, y + h), float(row[10]))
        )
    return [
        line
        for group in words.values()
        if (line := recognized_line(tuple(group))) is not None
    ]


# Keep this choice conservative on acronyms, short labels and mixed tables.
# A second pass uses only the winning orientation of the bilingual reading.
FRENCH = frozenset(
    [
        "le",
        "la",
        "les",
        "un",
        "une",
        "des",
        "du",
        "de",
        "dans",
        "pour",
        "au",
        "aux",
        "sur",
        "avec",
        "sous",
        "sans",
        "par",
        "et",
        "ou",
        "à",
        "est",
        "sont",
        "cette",
        "ces",
        "ce",
        "délai",
        "jours",
        "heures",
        "lors",
        "mois",
        "entre",
        "doit",
        "après",
        "avant",
        "votre",
        "vous",
        "chaque",
        "plus",
    ]
)
ENGLISH = frozenset(
    [
        "the",
        "this",
        "these",
        "those",
        "for",
        "with",
        "without",
        "within",
        "before",
        "after",
        "of",
        "an",
        "from",
        "per",
        "and",
        "or",
        "in",
        "to",
        "by",
        "must",
        "shall",
        "is",
        "are",
        "was",
        "were",
        "on",
        "your",
        "you",
        "days",
        "day",
        "hours",
        "between",
        "each",
        "than",
    ]
)


def language_hint(lines: list[Line]) -> OcrLanguage:
    words = set(
        re.findall(
            r"[^\W\d_]+",
            " ".join(
                line.content for line in lines if line.confidence >= 60
            ).casefold(),
        )
    )
    fr, en = len(words & FRENCH), len(words & ENGLISH)
    if fr >= 2 and not en:
        return "fr"
    if en >= 2 and not fr:
        return "en"
    return "fr+en"


def critical(text: str) -> list[tuple[int, str]]:
    # Currency, sign and unit may be standalone OCR tokens. Preserve their
    # position as well as that of the digits in a language-specific retry.
    words = text.split()
    protected: set[int] = set()
    for i, word in enumerate(words):
        if any(ch.isdigit() for ch in word):
            protected.update((i - 1, i, i + 1))
        elif word.isupper() or "_" in word:
            protected.add(i)
    return [(i, word) for i, word in enumerate(words) if i in protected]


def compatible(before: Line, after: Line) -> bool:
    return (
        after.confidence >= before.confidence
        and len(after.content.split()) == len(before.content.split())
        and critical(before.content) == critical(after.content)
        and abs(len(after.content) - len(before.content))
        <= max(1, len(before.content) // 10)
    )


def select_language(image: Image.Image, lines: list[Line]) -> list[Line]:
    choice = language_hint(lines)
    if choice != "fr+en":
        candidate = recognize(image, choice)
        if len(candidate) == len(lines) and all(
            compatible(old, new) for old, new in zip(lines, candidate, strict=True)
        ):
            return [replace(line, languages=choice) for line in candidate]
    return [replace(line, languages="fr+en") for line in lines]


def orient(
    image: Image.Image, settings: CaptureSettings
) -> tuple[list[Line], float, tuple[int, int]]:
    best: tuple[list[Line], float, tuple[int, int]] = ([], 0, image.size)
    selected = image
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
                selected = aligned
            if confidence >= 85 and count >= 8:
                break
    if settings.automatic_language:
        return select_language(selected, best[0]), best[1], best[2]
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
        ocr_languages=line.languages,
        rotation=angle,
    )


def scan(
    image: Image.Image,
    number: int,
    settings: CaptureSettings,
    zone: Pixels | None = None,
    *,
    separate_columns: bool = False,
) -> Iterator[Chunk]:
    zone = zone or (0, 0, image.width, image.height)
    crop = image.crop(zone)
    if not has_ink(crop):
        return
    crop, adjustment = prepare(crop)
    lines, angle, size = orient(crop, settings)
    if separate_columns:
        lines = [part for item in lines for part in separate(item, size[0])]
    for line in lines:
        region = page_region(line, angle, size, zone, image.size).model_copy(
            update={"adjustment": adjustment}
        )
        # A reviewer can replace one OCR passage. Keep editable pieces
        # independent so a neighbor cannot repeat the superseded text.
        text = clean(line.content)
        if len(text) > MAX_CHARS:
            raise ValueError("parser_limit")
        pending = iter(
            value for value in line.values if value.confidence < settings.threshold
        )
        word = next(pending, None)
        for start, piece in windows(text, 550, allow_overlap=False):
            end = start + len(piece)
            uncertain = []
            # An exceptionally long identifier may span a forced cut.
            while word and word.start < end:
                if word.end > start:
                    uncertain.append(
                        UncertainValue(
                            kind=word.kind,
                            start=max(word.start, start) - start,
                            end=min(word.end, end) - start,
                            confidence=word.confidence,
                        )
                    )
                if word.end > end:
                    break
                word = next(pending, None)
            yield Chunk(
                page=number, body=piece, location=region, uncertain_values=uncertain
            )


def highlight(image: Image.Image, region: Region, *, enhanced: bool = False) -> bytes:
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
    sample = image.crop(bounds)
    if enhanced:
        if not region.adjustment:
            raise ValueError("invalid_file")
        sample = apply(sample, region.adjustment)
    crop = sample.convert("RGB")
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
