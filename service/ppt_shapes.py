"""Visible OfficeArt shapes only. Do not collect text from unrelated record types."""

import struct
from collections.abc import Iterator
from dataclasses import dataclass
from functools import partial
from itertools import pairwise

from service import slides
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

    def options(self, item: Record) -> None:
        # Simple properties occupy six bytes each. Complex arrays follow
        # the entire property table, including fields we never render.
        start = 6 * item.instance
        if start > len(item.data):
            raise ValueError("invalid_file")
        for code, value in struct.iter_unpack("<HI", item.data[:start]):
            prop = code & 0x3FFF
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
    for field in item.children():
        if field.kind == FLAGS:
            if result.kind >= 0:
                raise ValueError("invalid_file")
            result.kind = field.instance
            if field.uint(4) & 0x18:  # deleted or embedded OLE object
                result.hidden = True
        elif field.kind in PROPERTIES:
            result.options(field)
        elif field.kind in (ANCHOR, CHILD_ANCHOR):
            if result.box is not None:
                raise ValueError("invalid_file")
            result.box = bounds(field)
            left, top, right, bottom = result.box
            if left >= right or top >= bottom:
                result.hidden = True
        elif field.kind == TEXTBOX:
            if box:
                raise ValueError("invalid_file")
            box = field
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


def group(
    item: Record, outlines: list[str], depth: int = 0
) -> Iterator[str | slides.Table]:
    if depth > 24:
        raise ValueError("parser_limit")
    children = item.children()
    first = next(children, None)
    if not first:
        raise ValueError("invalid_file")
    parent = shape(first, outlines)
    if parent.hidden:
        return
    if parent.table:
        cells = [shape(cell, outlines) for cell in children]
        yield slides.Table(partial(grid, parent, cells))
        return
    for child in children:
        if child.kind == GROUP:
            yield from group(child, outlines, depth + 1)
        elif child.kind == SHAPE:
            block = shape(child, outlines)
            if block.text and block.box:
                yield block.text
