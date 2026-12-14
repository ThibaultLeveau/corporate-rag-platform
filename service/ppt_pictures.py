"""Resolve picture frames only through the active OfficeArt drawing store."""

import io
from functools import cached_property, partial

import olefile  # type: ignore[import-untyped]

from service.ppt_records import Record, record
from service.slide_images import Picture


def one(source: Record, kind: int) -> Record:
    items = [item for item in source.children() if item.kind == kind]
    if len(items) != 1:
        raise ValueError("invalid_file")
    return items[0]


def bitmap(item: Record, slot: Record) -> bytes:
    if item.kind == 0xF01E and item.instance in (0x6E0, 0x6E1):
        codec, signature = 6, b"\x89PNG\r\n\x1a\n"
    elif item.kind == 0xF01D and item.instance in (0x46A, 0x46B, 0x6E2, 0x6E3):
        codec, signature = 5, b"\xff\xd8\xff"
    else:
        raise ValueError("invalid_file")
    # When a second ID is present, OfficeArt uses the second one. Compare
    # stored identities only. They are not cryptographic integrity evidence.
    at = 16 if item.instance % 2 else 0
    if (
        slot.instance != codec
        or slot.data[0] != codec
        or slot.data[2:18] != item.data[at : at + 16]
        or slot.uint(20) != 8 + len(item.data)
    ):
        raise ValueError("invalid_file")
    data = bytes(item.data[at + 17 :])
    if not data.startswith(signature):
        raise ValueError("invalid_file")
    return data


class Pictures:
    def __init__(self, source: bytes, document: Record) -> None:
        self.source = source
        self.document = document

    @cached_property
    def slots(self) -> list[Record]:
        drawing = one(one(self.document, 1035), 0xF000)
        catalog = one(drawing, 0xF001)
        entries = list(catalog.children())
        if len(entries) != catalog.instance:
            raise ValueError("invalid_file")
        return entries

    @cached_property
    def stream(self) -> memoryview:
        with olefile.OleFileIO(
            io.BytesIO(self.source), raise_defects=olefile.DEFECT_INCORRECT
        ) as ole:
            if not ole.exists("Pictures"):
                raise ValueError("invalid_file")
            if ole.get_size("Pictures") > len(self.source):
                raise ValueError("parser_limit")
            return memoryview(ole.openstream("Pictures").read())

    def read(self, index: int) -> bytes:
        if not 1 <= index <= len(self.slots):
            raise ValueError("invalid_file")
        slot = self.slots[index - 1]
        if (
            slot.kind != 0xF007
            or len(slot.data) < 36
            or not slot.uint(24)
            or slot.data[33] % 2
            or len(slot.data) != 36 + slot.data[33]
        ):
            raise ValueError("invalid_file")
        # A PowerPoint delay offset is relative to the Pictures stream.
        # Never scan unrelated bytes to find a replacement for a broken slot.
        item = record(self.stream, slot.uint(28))
        return bitmap(item, slot)

    def picture(self, props: dict[int, int], flags: int) -> Picture:
        if 0x4104 not in props or any(
            k not in (0x100, 0x101, 0x102, 0x103, 0x4104) for k in props
        ):
            raise ValueError("invalid_file")
        top, bottom, left, right = (
            props.get(k, 0) / 65536 for k in range(0x100, 0x104)
        )
        if left + right >= 1 or top + bottom >= 1:
            raise ValueError("invalid_file")
        return Picture(
            partial(self.read, props[0x4104]),
            (left, top, 1 - right, 1 - bottom),
            bool(flags & 0x40),
            bool(flags & 0x80),
        )
