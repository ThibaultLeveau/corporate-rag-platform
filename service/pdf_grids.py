"""Identify rectangular ruled tables from the same pixels displayed to the reader."""

import re
from collections.abc import Iterator
from dataclasses import dataclass
from itertools import pairwise

from PIL import Image

MAX_LINES = 512
MAX_GRIDS = 32


@dataclass(frozen=True)
class Stroke:
    at: int
    start: int
    end: int


@dataclass(frozen=True)
class Grid:
    xs: tuple[float, ...]
    ys: tuple[float, ...]


def strokes(image: Image.Image, minimum: int) -> list[Stroke]:
    # The binary mask uses a byte per pixel. Match spans in C, and collapse
    # the thickness of a rule before comparing intersections.
    width = image.width
    raw = image.tobytes()
    run = b"\x01" * minimum
    pattern = re.compile(b"\x01{" + str(minimum).encode() + b",}")
    lines: list[Stroke] = []
    opened: dict[tuple[int, int], int] = {}
    for y in range(image.height + 1):
        row = raw[width * y : width * (y + 1)]
        current = {m.span() for m in pattern.finditer(row)} if run in row else set()
        for edge in opened.keys() - current:
            first = opened.pop(edge)
            if y - first <= max(4, image.height // 100):
                lines.append(Stroke((first + y) // 2, *edge))
                if len(lines) > MAX_LINES:
                    raise ValueError("parser_limit")
        for edge in current:
            opened.setdefault(edge, y)
    # A crossing line can extend the antialiased edge by a few pixels.
    # Coalesce both parts of the same visible stroke, not parallel cells.
    merged: list[Stroke] = []
    for line in sorted(lines, key=lambda s: (s.start, s.end, s.at)):
        for i, existing in enumerate(merged):
            if (
                abs(existing.start - line.start) <= 3
                and abs(existing.end - line.end) <= 3
                and abs(existing.at - line.at) <= 3
            ):
                merged[i] = Stroke(
                    (existing.at + line.at) // 2,
                    min(existing.start, line.start),
                    max(existing.end, line.end),
                )
                break
        else:
            merged.append(line)
    return sorted(merged, key=lambda s: (s.at, s.start))


def parallel(
    strokes: list[Stroke], start: int, end: int, low: int, high: int, tolerance: int
) -> list[int]:
    axis = []
    for rule in strokes:
        if not low - tolerance <= rule.at <= high + tolerance:
            continue
        if rule.end <= start + tolerance or rule.start >= end - tolerance:
            continue
        # A partial separator can be a merged cell. Do not join around it.
        if abs(rule.start - start) > tolerance or abs(rule.end - end) > tolerance:
            return []
        axis.append(rule.at)
    if (
        len(axis) < 3
        or abs(axis[0] - low) > tolerance
        or abs(axis[-1] - high) > tolerance
        or any(b - a <= 2 * tolerance for a, b in pairwise(axis))
    ):
        return []
    return axis


def candidates(image: Image.Image) -> Iterator[Grid]:
    mask = image.point(lambda v: 1 if v <= 210 else 0)
    horizontal = strokes(mask, max(24, image.width // 10))
    if len(horizontal) < 3:
        return
    vertical = strokes(
        mask.transpose(Image.Transpose.TRANSPOSE), max(14, image.height // 25)
    )
    tolerance = max(2, round(max(image.size) / 550))
    for top in horizontal:
        # A complete left side fixes the vertical extent. Tables above and
        # below can have exactly the same x coordinates and cell addresses.
        side = next(
            (
                v
                for v in vertical
                if abs(v.start - top.at) <= tolerance
                and abs(v.at - top.start) <= tolerance
            ),
            None,
        )
        if side is None:
            continue
        xs = parallel(vertical, top.at, side.end, top.start, top.end, tolerance)
        if not xs:
            continue
        ys = parallel(horizontal, top.start, top.end, top.at, side.end, tolerance)
        if not ys:
            continue
        if (len(xs) - 1) * (len(ys) - 1) > 1200:
            raise ValueError("parser_limit")
        yield Grid(
            tuple(x / image.width for x in xs), tuple(y / image.height for y in ys)
        )


def detect(image: Image.Image) -> list[Grid]:
    grids: list[Grid] = []
    for grid in candidates(image):
        if len(grids) >= MAX_GRIDS:
            raise ValueError("parser_limit")
        if any(
            other.ys[-1] > grid.ys[0]
            and other.xs[-1] > grid.xs[0]
            and other.xs[0] < grid.xs[-1]
            for other in grids
        ):
            return []
        grids.append(grid)
    return grids
