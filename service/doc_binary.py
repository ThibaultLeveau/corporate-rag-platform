"""Word 97–2003 compound file, File Information Block and active piece table."""

from bisect import bisect_right
from collections.abc import Iterator
from dataclasses import dataclass
from io import BytesIO
from itertools import pairwise
from struct import iter_unpack

import olefile  # type: ignore[import-untyped]


def take(data: bytes, at: int, n: int) -> bytes:
    if min(at, n) < 0 or at + n > len(data):
        raise ValueError("invalid_file")
    return data[at : at + n]


def integer(data: bytes, at: int = 0, size: int = 4) -> int:
    return int.from_bytes(take(data, at, size), "little")


def short(data: bytes, at: int = 0) -> int:
    return integer(data, at, 2)


def plex(data: bytes, size: int) -> tuple[list[int], bytes]:
    """A PLC has n+1 positions followed by n fixed-size entries."""
    count, extra = divmod(len(data) - 4, size + 4)
    if extra or not count:
        raise ValueError("invalid_file")
    if count > 50000:
        raise ValueError("parser_limit")
    end = (count + 1) * 4
    offsets = [int(n) for (n,) in iter_unpack("<I", data[:end])]
    if any(a >= b for a, b in pairwise(offsets)):
        raise ValueError("invalid_file")
    return offsets, data[end:]


@dataclass(frozen=True)
class Piece:
    first: int
    last: int
    offset: int
    step: int


def streams(raw: bytes) -> tuple[bytes, bytes, bytes]:
    with olefile.OleFileIO(
        BytesIO(raw), raise_defects=olefile.DEFECT_INCORRECT
    ) as storage:
        paths = storage.listdir(streams=True, storages=True)
        if len(paths) > 2048:
            raise ValueError("parser_limit")
        names = {p[-1].casefold() for p in paths}
        if {"encryptedpackage", "encryptioninfo"} <= names:
            raise ValueError("encrypted")
        if names & {
            "macros",
            "vba",
            "_vba_project",
            "_vba_project_cur",
            "activex",
        } or any(p[0].casefold() == "objectpool" and len(p) > 1 for p in paths):
            raise ValueError("invalid_file")

        def read(name: str) -> bytes:
            if not storage.exists(name) or not 1 <= storage.get_size(name) <= len(raw):
                raise ValueError("invalid_file")
            return bytes(storage.openstream(name).read())

        word = read("WordDocument")
        if short(word) != 0xA5EC or short(word, 2) not in {
            0xC1,
            0xD9,
            0x101,
            0x10C,
            0x112,
        }:
            raise ValueError("invalid_file")
        flags = short(word, 10)
        if flags & 0x8100:
            raise ValueError("encrypted")
        table = read("1Table" if flags & 0x200 else "0Table")
        return word, table, read("Data") if storage.exists("Data") else b""


class File:
    def __init__(self, raw: bytes):
        self.word, self.table, self.data = streams(raw)
        w = self.word
        self.entries = short(w, 152)
        if (
            short(w, 32) != 14
            or short(w, 62) != 22
            or self.entries not in {93, 108, 136, 164, 183}
            or 154 + 8 * self.entries > integer(w, 24)
            or integer(w, 24) >= integer(w, 28)
            or not integer(w, 28) <= integer(w, 64) <= len(w)
        ):
            raise ValueError("invalid_file")
        self.start = integer(w, 24)
        self.stop = integer(w, 28)
        self.text = integer(w, 76)
        self.footnotes = integer(w, 80)
        self.endnotes = integer(w, 96)
        self.endnote_start = sum(integer(w, i) for i in (76, 80, 84, 92))
        self.total = sum(integer(w, i) for i in (76, 80, 84, 92, 96, 100, 104))
        if self.total > 500000:
            raise ValueError("parser_limit")
        if not self.text:
            raise ValueError("no_text")
        self.pieces = list(self.active())
        self.starts = [piece.first for piece in self.pieces]
        previous = self.start
        for piece in sorted(self.pieces, key=lambda p: p.offset):
            if piece.offset < previous:
                raise ValueError("invalid_file")
            previous = piece.offset + (piece.last - piece.first) * piece.step

    def item(self, index: int) -> bytes:
        if index >= self.entries:
            raise ValueError("invalid_file")
        off = 154 + 8 * index
        size = integer(self.word, off + 4)
        return take(self.table, integer(self.word, off), size) if size else b""

    def active(self) -> Iterator[Piece]:
        clx = self.item(33)
        offset = 0
        # The Pcdt, never the contiguous byte envelope, selects the live text.
        while clx[offset : offset + 1] == b"\x01":
            offset += 3 + short(clx, offset + 1)
        if (
            clx[offset : offset + 1] != b"\x02"
            or integer(clx, offset + 1) != len(clx) - offset - 5
        ):
            raise ValueError("invalid_file")
        cp, entries = plex(clx[offset + 5 :], 8)
        if cp[0] != 0 or cp[-1] != self.total + int(self.total != self.text):
            raise ValueError("invalid_file")
        for i, first in enumerate(cp[:-1]):
            encoded = integer(entries, i * 8 + 2)
            step = 1 if encoded & 0x40000000 else 2
            start = (encoded & 0x3FFFFFFF) // (2 if step == 1 else 1)
            last = cp[i + 1]
            # A non-neutral piece modifier could change the visibility inferred
            # from an FKP or a style. Reject rather than lose that information.
            if (
                encoded & 0x80000000
                or (step == 1 and encoded % 2)
                or short(entries, i * 8 + 6)
                or start < self.start
                or start + (last - first) * step > self.stop
            ):
                raise ValueError("invalid_file")
            yield Piece(first, last, start, step)

    def coordinates(self, first: int, last: int) -> Iterator[tuple[int, int, str]]:
        """Yield CP, file offset and code unit from a named story only."""
        if not 0 <= first < last <= self.total:
            raise ValueError("invalid_file")
        for idx in range(bisect_right(self.starts, first) - 1, len(self.pieces)):
            piece = self.pieces[idx]
            if piece.first >= last:
                break
            left = max(piece.first, first)
            right = min(piece.last, last)
            if right <= left:
                continue
            at = piece.offset + (left - piece.first) * piece.step
            data = take(self.word, at, (right - left) * piece.step)
            if piece.step == 1:
                yield from (
                    (left + i, at + i, c) for i, c in enumerate(data.decode("cp1252"))
                )
            else:
                # The two UTF-16 units of a supplementary character occupy
                # distinct CPs. Apply visibility to each before joining them.
                for i, (unit,) in enumerate(iter_unpack("<H", data)):
                    yield left + i, at + 2 * i, chr(unit)
