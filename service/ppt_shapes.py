"""Visible OfficeArt shapes only. Do not collect text from unrelated record types."""

import struct
from collections.abc import Iterator
from dataclasses import dataclass, field
from functools import partial
from itertools import pairwise

from service import slide_images, slides
from service.ppt_pictures import Pictures
from service.ppt_records import Record
from service.segments import Row

GROUP, SHAPE, FLAGS = 0xF003, 0xF004, 0xF00A
TEXTBOX, CHILD_ANCHOR, ANCHOR = 0xF00D, 0xF00F, 0xF010
PROPERTIES = (0xF00B, 0xF121, 0xF122)
TEXT_HEADER, CHARS, TEXT_BYTES, OUTLINE = 3999, 4000, 4008, 3998


def decode(item: Record) -> str:
    # Compressed strings store the low byte of each UTF-16 code unit.
    encoding = "utf-16le" if item.kind == CHARS else "latin-1"
    return bytes(item.data).decode(encoding).replace("\x0b", "\n")


def textbox(box: Record, outlines: list[str]) -> str:
    value = ""
    mode = 0
    for item in box.children():
        if item.kind in (TEXT_HEADER, OUTLINE):
            if mode:
                raise ValueError("invalid_file")
            mode = item.kind
            if mode == OUTLINE:
                index = item.uint(0)
                if index >= len(outlines):
                    raise ValueError("invalid_file")
                value = outlines[index]
        elif item.kind in (CHARS, TEXT_BYTES):
            if mode != TEXT_HEADER:
                raise ValueError("invalid_file")
            mode = item.kind
            value = decode(item)
    return value


type Box = tuple[int, int, int, int]


def bounds(item: Record) -> Box:
    if item.kind == ANCHOR and len(item.data) == 8:
        top, left, right, bottom = struct.unpack("<hhhh", item.data)
    elif len(item.data) == 16:
        left, top, right, bottom = struct.unpack("<iiii", item.data)
    else:
        raise ValueError("invalid_file")
    return left, top, right, bottom


@dataclass
class Shape:
    kind: int = -1
    hidden: bool = False
    table: bool = False
    rtl: bool = False
    rows: int | None = None
    box: Box | None = None
    text: str = ""
    flags: int = 0
    coordinate_space: Box | None = None
    picture: dict[int, int] = field(default_factory=dict)
    rotated: bool = False

    def options(self, item: Record) -> None:
        # Simple properties occupy six bytes each. Complex arrays follow
        # the entire property table, including fields we never render.
        start = 6 * item.instance
        if start > len(item.data):
            raise ValueError("invalid_file")
        for code, value in struct.iter_unpack("<HI", item.data[:start]):
            prop = code & 0x3FFF
            if 0x0100 <= prop <= 0x013F:
                if code in self.picture:
                    raise ValueError("invalid_file")
                self.picture[code] = value
            if prop == 4 and value:
                self.rotated = True
            if prop == 0x03BF and value & 0x0102:
                self.hidden = True
            if prop == 0x039F and value & 1:
                self.table = True
                self.rtl = bool(value & 4)
            if code & 0x8000:
                if prop == 0x03A0:
                    if value < 6 or start + value > len(item.data):
                        raise ValueError("invalid_file")
                    count, _, size = struct.unpack_from("<HHH", item.data, start)
                    if size != 4 or 6 + 4 * count != value:
                        raise ValueError("invalid_file")
                    self.rows = count
                start += value


def shape(item: Record, outlines: list[str]) -> Shape:
    result = Shape()
    if item.kind != SHAPE:
        raise ValueError("invalid_file")
    box: Record | None = None
    for entry in item.children():
        if entry.kind == FLAGS:
            if result.kind >= 0:
                raise ValueError("invalid_file")
            result.kind = entry.instance
            result.flags = entry.uint(4)
            if result.flags & 0x18:  # deleted or embedded OLE object
                result.hidden = True
        elif entry.kind == 0xF009:
            if result.coordinate_space is not None:
                raise ValueError("invalid_file")
            result.coordinate_space = bounds(entry)
        elif entry.kind in PROPERTIES:
            result.options(entry)
        elif entry.kind in (ANCHOR, CHILD_ANCHOR):
            if result.box is not None:
                raise ValueError("invalid_file")
            result.box = bounds(entry)
            left, top, right, bottom = result.box
            if left >= right or top >= bottom:
                result.hidden = True
        elif entry.kind == TEXTBOX:
            if box:
                raise ValueError("invalid_file")
            box = entry
    if result.kind < 0:
        raise ValueError("invalid_file")
    if box and not result.hidden:
        result.text = textbox(box, outlines)
    return result


def grid(table: Shape, cells: list[Shape], _: int) -> Iterator[Row]:
    edges: set[int] = set()
    heights: set[int] = set()
    places: dict[Box, str] = {}
    for entry in cells:
        if entry.kind in (20, 32, 33, 34, 35, 36, 37, 38, 39, 40):
            continue  # line or connector used as a table border
        if entry.box is None or entry.box in places:
            raise ValueError("invalid_file")
        left, top, right, bottom = entry.box
        if left >= right or top >= bottom:
            raise ValueError("invalid_file")
        edges.update((left, right))
        heights.update((top, bottom))
        places[entry.box] = entry.text
    xs, ys = sorted(edges), sorted(heights)
    if not places or (table.rows is not None and table.rows != len(ys) - 1):
        raise ValueError("invalid_file")
    # Require a full rectangular grid. Do not invent coordinates for
    # overlapping shapes, missing cells or ambiguous merged layouts.
    if (len(xs) - 1) * (len(ys) - 1) != len(places):
        raise ValueError("invalid_file")
    columns = list(pairwise(xs))
    if table.rtl:
        columns.reverse()
    for row, (top, bottom) in enumerate(pairwise(ys), 1):
        values: dict[int, str] = {}
        for column, (left, right) in enumerate(columns, 1):
            box = (left, top, right, bottom)
            if box not in places:
                raise ValueError("invalid_file")
            values[column] = places[box]
        yield row, values


def project(box: Box, space: Box, frame: slide_images.Bounds) -> slide_images.Bounds:
    left, top, right, bottom = frame
    x, y, r, d = slide_images.clip(box, space)
    return (
        left + x * (right - left),
        top + y * (bottom - top),
        left + r * (right - left),
        top + d * (bottom - top),
    )


def group(
    item: Record,
    outlines: list[str],
    pictures: Pictures,
    space: Box,
    frame: slide_images.Bounds = slide_images.FULL,
    depth: int = 0,
) -> Iterator[slide_images.Shape]:
    if depth > 24:
        raise ValueError("parser_limit")
    children = item.children()
    first = next(children, None)
    if not first:
        raise ValueError("invalid_file")
    parent = shape(first, outlines)
    if parent.hidden:
        return
    if depth:
        if parent.box is None:
            raise ValueError("invalid_file")
        frame = project(parent.box, space, frame)
        if not slide_images.intersection(frame, slide_images.FULL):
            return
        if parent.rotated or parent.flags & 0xC0:
            raise ValueError("invalid_file")
    if parent.table:
        cells = [shape(cell, outlines) for cell in children]
        if any(cell.kind == 75 and not cell.hidden for cell in cells):
            raise ValueError("invalid_file")
        yield slide_images.Shape(frame, slides.Table(partial(grid, parent, cells)))
        return
    if depth:
        local = parent.coordinate_space
        if local is None or local[2] <= local[0] or local[3] <= local[1]:
            raise ValueError("invalid_file")
        space = local
    for child in children:
        if child.kind == GROUP:
            yield from group(child, outlines, pictures, space, frame, depth + 1)
        elif child.kind == SHAPE:
            block = shape(child, outlines)
            if block.hidden:
                continue
            bounds = project(block.box, space, frame) if block.box else None
            if bounds and not slide_images.intersection(bounds, slide_images.FULL):
                continue
            if block.kind == 75:
                if bounds is None or block.rotated or block.text:
                    raise ValueError("invalid_file")
                yield slide_images.Shape(
                    bounds, pictures.picture(block.picture, block.flags)
                )
            else:
                if any(k & 0x3FFF == 0x104 for k in block.picture):
                    raise ValueError("invalid_file")
                # Unknown foreground geometry cannot safely uncover an image.
                yield slide_images.Shape(
                    None if block.rotated else bounds, block.text if block.box else None
                )
