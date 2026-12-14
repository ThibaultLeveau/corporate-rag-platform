"""Synthetic workbook made with scripts/make-xlsb.cjs, never a customer file."""

from io import BytesIO
from pathlib import Path
from struct import pack, unpack_from
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

SOURCE = Path(__file__).with_name("data") / "atlas.xlsb"


def package(parts: dict[str, bytes]) -> bytes:
    output = BytesIO()
    with ZipFile(output, "w") as archive:
        for name, data in parts.items():
            archive.writestr(ZipInfo(name), data, compress_type=ZIP_DEFLATED)
    return output.getvalue()


def standard_cells(sheet: bytes, price: int) -> bytes:
    # SheetJS writes compact implicit columns. Also exercise full MS-XLSB cell
    # headers, a stored numeric result and an expression that must never run.
    start = b"\x91\x01\x00"
    end = b"\x92\x01\x00"
    prefix, data = sheet.split(start)
    data, suffix = data.split(end)
    output = bytearray()
    column = row = -1
    while data:
        kind, length = data[:2]
        body = data[2 : length + 2]
        data = data[length + 2 :]
        if kind == 0:
            row = int.from_bytes(body[:4], "little")
            column = -1
        elif 12 <= kind <= 18:
            column += 1
            kind -= 11
            body = pack("<I", column) + body
            if kind == 3:
                body = body[:9]
        else:
            column = int.from_bytes(body[:4], "little")
        if (row, column) == (11, 3):
            assert kind == 2 and unpack_from("<I", body, 8)[0] >> 2 == price
            kind = 9
            # 100 + 200, with an intentionally stale cached result.
            tokens = bytes.fromhex("1e64001ec80003")
            body = body[:8] + pack("<dHI", price, 0, len(tokens)) + tokens + bytes(4)
        output.extend(bytes([kind, len(body)]) + body)
    return prefix + start + output + end + suffix


def parts() -> dict[str, bytes]:
    with ZipFile(SOURCE) as archive:
        values = {name: archive.read(name) for name in archive.namelist()}
    for i, amount in enumerate((119, 149, 999), 1):
        path = f"xl/worksheets/sheet{i}.bin"
        values[path] = standard_cells(values[path], amount)
    return values


def workbook() -> bytes:
    return package(parts())
