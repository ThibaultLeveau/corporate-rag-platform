"""Bounded MS-XLSB records and cached scalar values. Never decode formula tokens."""

from collections.abc import Iterator
from dataclasses import dataclass
from math import isfinite
from struct import pack, unpack_from

from service import excel


def unsigned(data: bytes, offset: int = 0, size: int = 4) -> int:
    if offset + size > len(data):
        raise ValueError("invalid_file")
    return int.from_bytes(data[offset : offset + size], "little")


def wide(data: bytes, start: int, maximum: int = 32767) -> tuple[str, int]:
    length = unsigned(data, start)
    if length > maximum:
        raise ValueError("parser_limit")
    stop = start + 4 + 2 * length
    if stop > len(data):
        raise ValueError("invalid_file")
    return data[start + 4 : stop].decode("utf-16le"), stop


def records(data: bytes, start: int, end: int) -> Iterator[tuple[int, bytes]]:
    """One or two bytes for type, up to four for length, each low bits first."""
    cursor = 0
    count = 0
    while cursor < len(data):
        count += 1
        if count > 250000:
            raise ValueError("parser_limit")
        kind = data[cursor]
        cursor += 1
        if kind & 128:
            if cursor >= len(data) or not 1 <= data[cursor] < 128:
                raise ValueError("invalid_file")
            kind = (kind & 127) | (data[cursor] << 7)
            cursor += 1
        size = 0
        for shift in range(0, 28, 7):
            if cursor >= len(data):
                raise ValueError("invalid_file")
            current = data[cursor]
            cursor += 1
            size |= (current & 127) << shift
            if current < 128:
                break
        else:
            raise ValueError("invalid_file")
        stop = cursor + size
        if stop > len(data) or (count == 1) != (kind == start):
            raise ValueError("invalid_file")
        if kind == end:
            if stop != len(data) or size:
                raise ValueError("invalid_file")
            return
        yield kind, data[cursor:stop]
        cursor = stop
    raise ValueError("invalid_file")


def strings(data: bytes) -> list[str]:
    result: list[str] = []
    count = 0
    for kind, body in records(data, 159, 160):  # BrtBeginSst / BrtEndSst
        if kind == 159:
            count = unsigned(body, 4)
            if count > 100000:
                raise ValueError("parser_limit")
        elif kind == 19:  # BrtSSTItem, ignore formatting and phonetic annotations
            if len(result) >= count:
                raise ValueError("invalid_file")
            result.append(wide(body, 1)[0])
    if len(result) != count:
        raise ValueError("invalid_file")
    return result


def formats(data: bytes) -> list[str]:
    codes: dict[int, str] = {}
    result: list[str] = []
    expected: int | None = None
    for kind, body in records(data, 278, 279):  # BrtBeginStyleSheet / BrtEndStyleSheet
        if kind == 44:  # BrtFmt
            index = unsigned(body, 0, 2)
            if index in codes or expected is not None or result:
                raise ValueError("invalid_file")
            codes[index] = wide(body, 2, 512)[0]
        elif kind == 617:  # Only cell XFs use the indexes found on a cell.
            if expected is not None or result:
                raise ValueError("invalid_file")
            expected = unsigned(body)
            if expected > 65536:
                raise ValueError("parser_limit")
        elif kind == 47 and expected is not None:
            index = unsigned(body, 2, 2)
            if len(body) < 16 or (index >= 164 and index not in codes):
                raise ValueError("invalid_file")
            result.append(codes.get(index, excel.BUILTIN.get(index, "")))
        elif kind == 618:
            if not expected or len(result) != expected:
                raise ValueError("invalid_file")
            expected = None
    if not result or expected is not None:
        raise ValueError("invalid_file")
    return result


def number(data: bytes, compact: bool) -> str:
    # RK stores a signed 30-bit integer or the high bits of a double.
    scale = False
    if compact:
        raw = unsigned(data)
        scale = bool(raw & 1)
        if raw & 2:
            amount = float(int.from_bytes(data[:4], "little", signed=True) >> 2)
        else:
            amount = float(unpack_from("<d", pack("<II", 0, raw & ~3))[0])
    else:
        amount = float(unpack_from("<d", data)[0])
    if not isfinite(amount):
        raise ValueError("invalid_file")
    if scale:
        amount /= 100
    return str(int(amount)) if amount.is_integer() else str(amount)


def check_formula(body: bytes, offset: int) -> None:
    # Two flags bytes, a counted expression and counted auxiliary data.
    tokens = unsigned(body, offset + 2)
    extra = offset + 6 + tokens
    if not tokens or extra + 4 + unsigned(body, extra) != len(body):
        raise ValueError("invalid_file")


@dataclass(frozen=True)
class Values:
    styles: list[str]
    shared: list[str]
    mac: bool

    def read(self, kind: int, style: int, body: bytes) -> str | None:
        """Return None only for a visible cell error, never its text."""
        code = self.styles[style]
        if 8 <= kind <= 11:
            size = wide(body, 0)[1] if kind == 8 else 8 if kind == 9 else 1
            check_formula(body, size)
        if kind == 1:
            return ""
        if kind in (3, 11):
            unsigned(body, 0, 1)
            return None if excel.visible_text("error", code) else ""
        if kind in (2, 5, 9):
            return excel.formatted(number(body, kind == 2), code, self.mac)
        if kind in (4, 10):
            if body[0] not in (0, 1):
                raise ValueError("invalid_file")
            text = "TRUE" if body[0] else "FALSE"
        elif kind == 7:
            text = self.shared[unsigned(body)]
        elif kind in (6, 8, 62):
            text = wide(body, 1 if kind == 62 else 0)[0]
        else:
            raise ValueError("invalid_file")
        return excel.visible_text(text, code)
