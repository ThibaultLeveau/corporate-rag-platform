"""Bounded PowerPoint 97–2003 records. Only the current edit can select slides."""

import io
import struct
from collections.abc import Iterator
from dataclasses import dataclass

import olefile  # type: ignore[import-untyped]


@dataclass(frozen=True)
class Record:
    kind: int
    instance: int
    data: memoryview

    def children(self) -> Iterator["Record"]:
        at = 0
        count = 0
        while at < len(self.data):
            count += 1
            if count > 20000:
                raise ValueError("parser_limit")
            child = record(self.data, at)
            yield child
            at += 8 + len(child.data)

    def uint(self, at: int) -> int:
        if at < 0 or at + 4 > len(self.data):
            raise ValueError("invalid_file")
        return int.from_bytes(self.data[at : at + 4], "little")


def record(stream: memoryview, at: int, expected: int | None = None) -> Record:
    if at < 0 or at + 8 > len(stream):
        raise ValueError("invalid_file")
    flags, kind, size = struct.unpack_from("<HHI", stream, at)
    end = at + 8 + size
    if end > len(stream) or (expected is not None and kind != expected):
        raise ValueError("invalid_file")
    return Record(kind, flags >> 4, stream[at + 8 : end])


def entries(directory: Record) -> Iterator[tuple[int, int]]:
    at = 0
    while at < len(directory.data):
        header = directory.uint(at)
        at += 4
        first, count = header & 0xFFFFF, header >> 20
        if not count or not first or first + count > 1 << 20:
            raise ValueError("invalid_file")
        for key in range(first, first + count):
            yield key, directory.uint(at)
            at += 4


def active(current: memoryview, stream: memoryview) -> tuple[Record, dict[int, int]]:
    user = record(current, 0, 4086)
    if user.uint(4) == 0xF3D1C4DF:
        raise ValueError("encrypted")
    if user.uint(4) != 0xE391C05F or user.uint(0) != 20:
        raise ValueError("invalid_file")
    at = user.uint(8)
    offsets: dict[int, int] = {}
    root = 0
    total = 0
    # Persist IDs can reappear when a document is saved incrementally.
    # Work backwards and never replace a newer entry with historical bytes.
    for depth in range(256):
        edit = record(stream, at, 4085)
        if len(edit.data) == 32 and edit.uint(28):
            raise ValueError("encrypted")
        if len(edit.data) not in (28, 32):
            raise ValueError("invalid_file")
        if depth == 0:
            root = edit.uint(16)
        previous, pointer = edit.uint(8), edit.uint(12)
        if not previous < pointer < at:
            raise ValueError("invalid_file")
        directory = record(stream, pointer, 6002)
        if pointer + 8 + len(directory.data) > at:
            raise ValueError("invalid_file")
        seen: set[int] = set()
        for key, offset in entries(directory):
            total += 1
            if total > 50000:
                raise ValueError("parser_limit")
            if key in seen or offset >= pointer:
                raise ValueError("invalid_file")
            offsets.setdefault(key, offset)
            seen.add(key)
        if previous == 0:
            return record(stream, offsets.get(root, -1), 1000), offsets
        at = previous
    raise ValueError("parser_limit")


def streams(data: bytes) -> tuple[memoryview, memoryview]:
    with olefile.OleFileIO(
        io.BytesIO(data), raise_defects=olefile.DEFECT_INCORRECT
    ) as ole:
        if ole.exists("EncryptedPackage") and ole.exists("EncryptionInfo"):
            raise ValueError("encrypted")

        # Never enumerate text, macros or embedded objects from other storages.
        def read(name: str) -> memoryview:
            if not ole.exists(name):
                raise ValueError("invalid_file")
            if ole.get_size(name) > len(data):
                raise ValueError("parser_limit")
            return memoryview(ole.openstream(name).read())

        return read("Current User"), read("PowerPoint Document")
