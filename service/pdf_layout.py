"""Reading order for bounded native lines and independent, editable OCR regions."""

from collections.abc import Iterator
from dataclasses import dataclass

from service.blocks import Chunk, Region
from service.scans import Box
from service.segments import MAX_PASSAGES, Block, split

# PDFium sometimes emits a single string for two text frames on one baseline.
# A gap between glyphs is a possible boundary. It is not proof of a column.
GAP = 0.024
MAX_LINES = MAX_PASSAGES * 10


def portions(raw: str, glyphs: list[tuple[int, Box]], number: int) -> Iterator[Chunk]:
    start = 0
    boxes: list[Box] = []

    def emit(end: int) -> Iterator[Chunk]:
        if not boxes:
            return
        loc = Region(
            left=min(b[0] for b in boxes),
            top=min(b[1] for b in boxes),
            right=max(b[2] for b in boxes),
            bottom=max(b[3] for b in boxes),
        )
        for chunk in split(Block(raw[start:end].strip(), page=number)):
            yield chunk.model_copy(update={"location": loc})

    for offset, box in glyphs:
        if boxes:
            last = boxes[-1]
            distance = max(box[0] - last[2], last[0] - box[2])
            if distance >= 0.032:
                yield from emit(offset)
                boxes.clear()
                start = offset
        boxes.append(box)
    yield from emit(len(raw))


@dataclass(frozen=True)
class Line:
    chunk: Chunk
    region: Region


@dataclass
class Band:
    left: list[Line]
    right: list[Line]

    def score(self) -> int:
        # A heading on one side and footer on the other do not make columns.
        if min(len(self.left), len(self.right)) < 2:
            return 0
        if (
            self.left[-1].region.top <= self.right[0].region.top
            or self.right[-1].region.top <= self.left[0].region.top
        ):
            return 0
        return len(self.left) + len(self.right)


def bands(lines: list[Line], x: float) -> Iterator[Band | Line]:
    """Break at every line that crosses a possible gutter, including titles."""
    current = Band([], [])
    for line in lines:
        if line.region.right <= x - GAP / 2:
            current.left.append(line)
        elif line.region.left >= x + GAP / 2:
            current.right.append(line)
        else:
            if current.left or current.right:
                yield current
                current = Band([], [])
            yield line
    if current.left or current.right:
        yield current


def divide(lines: list[Line], start: int = 1, depth: int = 0) -> tuple[list[Line], int]:
    best_score = 0
    gutter = 0.0
    if len(lines) >= 4 and depth < 3:
        # A fixed grid bounds work even when every line starts at a different x.
        lower = min(line.region.left for line in lines)
        upper = max(line.region.right for line in lines)
        for step in range(1, 100):
            x = step / 100
            if not lower + GAP < x < upper - GAP:
                continue
            score = sum(
                part.score() for part in bands(lines, x) if isinstance(part, Band)
            )
            if score > best_score:
                gutter, best_score = x, score
    if not best_score:
        if depth:
            return [
                Line(line.chunk, line.region.model_copy(update={"column": start}))
                for line in lines
            ], 1
        return lines, 1

    ordered: list[Line] = []
    width = 1
    for part in bands(lines, gutter):
        if isinstance(part, Line):
            ordered.append(part)
        elif not part.score():
            ordered.extend(sorted(part.left + part.right, key=position))
        else:
            left, n = divide(part.left, start, depth + 1)
            right, m = divide(part.right, start + n, depth + 1)
            width = max(width, n + m)
            ordered.extend(left)
            ordered.extend(right)
    return ordered, width


def position(line: Line) -> tuple[float, float]:
    return line.region.top, line.region.left


def paragraph(lines: list[Line]) -> Iterator[Chunk]:
    first = lines[0]
    loc = first.region.model_copy(
        update={
            "left": min(line.region.left for line in lines),
            "top": min(line.region.top for line in lines),
            "right": max(line.region.right for line in lines),
            "bottom": max(line.region.bottom for line in lines),
        }
    )
    for chunk in split(
        Block("\n".join(line.chunk.body for line in lines), page=first.chunk.page)
    ):
        yield chunk.model_copy(update={"location": loc})


def can_join(previous: Region, current: Region) -> bool:
    return (
        current.column == previous.column
        and current.top > previous.top
        and current.top - previous.bottom <= (0.04 if current.column else 0.025)
        and current.left < previous.right
        and current.right > previous.left
    )


def combine(lines: list[Line]) -> Iterator[Chunk]:
    pending: list[Line] = []
    length = 0
    for line in lines:
        fragment = line.chunk.fragment
        # Preserve edit boundaries and offsets of any already-split source.
        single = (
            line.region.field is not None
            or line.region.confidence is not None
            or not fragment
            or fragment.text != line.chunk.body
        )
        if pending and (
            single
            or length + len(line.chunk.body) > 490
            or not can_join(pending[-1].region, line.region)
        ):
            yield from paragraph(pending)
            pending.clear()
            length = 0
        if single:
            yield line.chunk.model_copy(update={"location": line.region})
        else:
            pending.append(line)
            length += len(line.chunk.body) + 1
    if pending:
        yield from paragraph(pending)


def order(chunks: list[Chunk], label: str | None) -> list[Chunk]:
    lines: list[Line] = []
    if len(chunks) > MAX_LINES:
        raise ValueError("parser_limit")
    for chunk in chunks:
        if not isinstance(chunk.location, Region):
            raise TypeError("invalid_file")
        region = chunk.location.model_copy(update={"page_label": label})
        lines.append(Line(chunk, region))
    ordered, _ = divide(sorted(lines, key=position))
    result = list(combine(ordered))
    if len(result) > MAX_PASSAGES:
        raise ValueError("parser_limit")
    return result
