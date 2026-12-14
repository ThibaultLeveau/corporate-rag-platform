"""Pictures reached from active Word character runs, never from a stream scan."""

import struct
from functools import cached_property

from service.doc_binary import File, integer, plex, short, take
from service.ppt_pictures import bitmap, one
from service.ppt_records import Record, record
from service.ppt_shapes import PROPERTIES, Shape
from service.slide_images import Picture
from service.word_blocks import Graphic
from service.word_drawing import fitted


def identifier(shape: Record) -> int:
    return one(shape, 0xF00A).uint(0)


def drawing(
    shape: Record, slots: list[Record], word: bytes, size: tuple[int, int]
) -> Graphic | None:
    flags = one(shape, 0xF00A)
    if flags.instance != 75 or flags.uint(4) & 0x18:
        raise ValueError("invalid_file")
    properties = Shape()
    for control in shape.children():
        if control.kind in PROPERTIES:
            properties.options(control)
    if properties.hidden:
        return None
    props = properties.picture
    if properties.rotated or any(
        k not in (0x100, 0x101, 0x102, 0x103, 0x4104) and (k not in (0x106, 0x13F) or v)
        for k, v in props.items()
    ):
        raise ValueError("invalid_file")
    index = props.get(0x4104, 0)
    if not 1 <= index <= len(slots):
        raise ValueError("invalid_file")
    slot = slots[index - 1]
    if slot.kind != 0xF007 or len(slot.data) < 36 or not slot.uint(24):
        raise ValueError("invalid_file")
    at = 36 + slot.data[33]
    if slot.data[33] % 2 or at > len(slot.data):
        raise ValueError("invalid_file")
    if len(slot.data) > at:
        blip = record(slot.data, at)
        if at + 8 + len(blip.data) != len(slot.data):
            raise ValueError("invalid_file")
    else:
        # A Word delay offset is in WordDocument, not the Data stream.
        blip = record(memoryview(word), slot.uint(28))
    data = bitmap(blip, slot)
    top, bottom, left, right = (props.get(k, 0) / 65536 for k in range(0x100, 0x104))
    if left + right >= 1 or top + bottom >= 1:
        raise ValueError("invalid_file")
    mirror = flags.uint(4)
    return Graphic(
        Picture(
            lambda: data,
            (left, top, 1 - right, 1 - bottom),
            bool(mirror & 0x40),
            bool(mirror & 0x80),
            ("PNG", "JPEG"),
        ),
        size,
    )


class Drawings:
    def __init__(self, file: File):
        self.file = file
        self.used: set[int] = set()

    def header(self, offset: int) -> tuple[Record, memoryview, tuple[int, int]]:
        source = self.file.data
        image = take(source, offset, integer(source, offset))
        if short(image, 4) != 68 or short(image, 6) != 100:
            raise ValueError("invalid_file")
        width, height, x, y = struct.unpack_from("<hhHH", image, 28)
        size = fitted(width * x, height * y)
        shape = record(memoryview(image), 68, 0xF004)
        return shape, memoryview(image)[76 + len(shape.data) :], size

    def inline(self, offset: int) -> Graphic | None:
        shape, rest, size = self.header(offset)
        slot = record(rest, 0, 0xF007)
        if len(rest) != 8 + len(slot.data):
            raise ValueError("invalid_file")
        return drawing(shape, [slot], b"", size)

    @cached_property
    def placements(self) -> dict[int, tuple[int, int, int]]:
        data = self.file.item(40)
        if not data:
            return {}
        positions, entries = plex(data, 26)
        if len(positions) > 101:
            raise ValueError("parser_limit")
        result = {}
        for i, cp in enumerate(positions[:-1]):
            ident, x, y, right, bottom, flags, _ = struct.unpack_from(
                "<IiiiiHI", entries, i * 26
            )
            if cp >= self.file.text or x or y or flags & 1:
                raise ValueError("invalid_file")
            result[cp] = (ident, right, bottom)
        return result

    @cached_property
    def objects(self) -> tuple[list[Record], dict[int, Record], dict[int, Record]]:
        stream = memoryview(self.file.item(50))
        group = record(stream, 0, 0xF000)
        catalog = one(group, 0xF001)
        slots = list(catalog.children())
        at = 8 + len(group.data)
        if len(slots) != catalog.instance or at >= len(stream) or stream[at] != 0:
            raise ValueError("invalid_file")
        sheet = record(stream, at + 1, 0xF002)
        if at + 9 + len(sheet.data) != len(stream):
            raise ValueError("invalid_file")
        anchors = list(one(sheet, 0xF003).children())
        if not anchors or not one(anchors[0], 0xF00A).uint(4) & 1:
            raise ValueError("invalid_file")
        fixed: dict[int, Record] = {}
        placeholders: dict[int, Record] = {}
        for collection, shapes in [
            (fixed, anchors[1:]),
            (placeholders, [v for v in sheet.children() if v.kind == 0xF004]),
        ]:
            for shape in shapes:
                if shape.kind != 0xF004:
                    raise ValueError("invalid_file")
                ident = identifier(shape)
                if ident in fixed or ident in placeholders:
                    raise ValueError("invalid_file")
                collection[ident] = shape
        if set(fixed) != {v[0] for v in self.placements.values()} or len(fixed) != len(
            self.placements
        ):
            raise ValueError("invalid_file")
        return slots, fixed, placeholders

    def anchored(self, cp: int, offset: int) -> Graphic | None:
        # Only the inline SHAPE field pattern is handled. Match both the
        # floating picture ID and the following inline layout placeholder.
        if cp not in self.placements:
            raise ValueError("invalid_file")
        ident, w, h = self.placements[cp]
        shape, rest, _ = self.header(offset)
        slots, fixed, placeholders = self.objects
        marker = identifier(shape)
        if rest or marker not in placeholders or marker in self.used:
            raise ValueError("invalid_file")
        self.used.add(marker)
        return drawing(fixed[ident], slots, self.file.word, fitted(w, h))
