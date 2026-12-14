"""Resolve saved v5 Numbers cell values without evaluating formulas or links."""

import math
import re
import struct
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal, localcontext

from service.blocks import CellIssueKind
from service.iwork import Archive, Message, Reader


def entries(archive: Archive, store: Message, key: int) -> dict[int, Message]:
    if key not in store.fields:
        return {}
    result: dict[int, Message] = {}
    for entry in archive.read(store.reference(key), 6005).children(3):
        ident = entry.number(1)
        if ident in result:
            raise ValueError("invalid_file")
        result[ident] = entry
    return result


def decimal128(bits: int) -> Decimal:
    # Numbers stores the binary integer coefficient in the low 113 bits.
    exponent = ((bits >> 113) & 16383) - 6176
    mantissa = bits & ((1 << 113) - 1)
    if abs(exponent) > 350 or mantissa >= 10**34:
        raise ValueError("invalid_file")
    with localcontext() as ctx:
        ctx.prec = 34
        return Decimal(-mantissa if bits >> 127 else mantissa).scaleb(exponent)


def double(reader: Reader) -> float:
    value = float(struct.unpack("<d", reader.take(8))[0])
    if not math.isfinite(value):
        raise ValueError("invalid_file")
    return value


def display(value: Decimal, style: Message | None) -> str:
    if abs(value.adjusted()) > 320:
        raise ValueError("invalid_file")
    kind = style.number(1) if style else 0
    unit = ""
    if style and kind == 257:
        currency = style.text(3)
        if not re.fullmatch("[A-Z]{3}", currency):
            raise ValueError("invalid_file")
        unit = " " + ("€" if currency == "EUR" else currency)
    elif kind == 258:
        unit = " %"
    places = style.number(2, 0xFFFFFFFF) if style else 0xFFFFFFFF
    with localcontext() as ctx:
        ctx.prec = 360
        if kind == 258:
            value *= 100
        if places <= 16 and (unit or kind == 256):
            result = value.quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP)
        else:
            result = value.normalize()
        return format(result, "f") + unit


def calendar(seconds: float, style: Message | None) -> str:
    moment = datetime(2001, 1, 1) + timedelta(seconds=seconds)
    code = style.text(14) if style and 14 in style.fields else ""
    if style and style.number(12, 0) or code and not re.search("[ydM]", code):
        return moment.time().isoformat()
    if style and style.number(13, 0) or code and not re.search("[hHms]", code):
        return moment.date().isoformat()
    return moment.isoformat(sep=" ")


@dataclass(frozen=True)
class Values:
    archive: Archive
    strings: dict[int, Message]
    rich: dict[int, Message]
    styles: dict[int, Message]

    @classmethod
    def load(cls, archive: Archive, store: Message) -> "Values":
        return cls(archive, *(entries(archive, store, key) for key in (4, 17, 22)))

    def rich_text(self, key: int) -> str:
        payload = self.archive.read(self.rich[key].reference(9), 6218)
        storage = self.archive.read(payload.reference(1), 2001)
        if 21 in storage.fields or 22 in storage.fields:
            raise ValueError("invalid_file")
        return storage.text(3).replace("\ufffc", "")

    def decode(self, raw: bytes) -> tuple[str, CellIssueKind | None]:
        reader = Reader(raw)
        if reader.integer(1) != 5:
            raise ValueError("invalid_file")
        kind = reader.integer(1)
        reader.take(6)
        flags = reader.integer(4)
        number = decimal128(reader.integer(16)) if flags & 1 else None
        floating = double(reader) if flags & 2 else None
        date = double(reader) if flags & 4 else None
        # The remaining set bits denote 32-bit slots in bit order. Ignore
        # formula IDs, annotations and style links outside the value format.
        slots = {1 << n: reader.integer(4) for n in range(3, 32) if flags & (1 << n)}
        if reader:
            raise ValueError("invalid_file")
        if kind == 8 or flags & 0x800:
            return "", "error"
        if not flags & 31:
            if flags & 0x200:
                return "", "missing"
            if kind in (0, 1):
                return "", None
            raise ValueError("invalid_file")
        style_key = {5: 0x8000, 7: 0x10000, 10: 0x4000}.get(kind, 0x2000)
        style = self.styles[slots[style_key]].child(6) if style_key in slots else None
        if kind == 3 and 8 in slots:
            return self.strings[slots[8]].text(3), None
        if kind == 9 and 16 in slots:
            return self.rich_text(slots[16]), None
        if kind == 5 and date is not None:
            return calendar(date, style), None
        if kind == 6 and floating in (0, 1):
            return ("TRUE" if floating else "FALSE"), None
        if kind == 7 and floating is not None:
            return display(Decimal(str(floating)), None) + " s", None
        if kind in (2, 10) and number is not None:
            return display(number, style), None
        raise ValueError("invalid_file")
