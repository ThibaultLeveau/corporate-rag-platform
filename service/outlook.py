"""Read the top-level MAPI message body, never attachments or embedded messages."""

import io
import struct
from collections.abc import Iterator

import olefile  # type: ignore[import-untyped]

from service.blocks import Chunk
from service.markup import html
from service.segments import Block, clean, split

CHARSETS = {
    65001: "utf-8-sig",
    1252: "cp1252",
    28591: "latin1",
    1200: "utf-16-le",
    20127: "ascii",
}


def message(data: bytes) -> Iterator[Chunk]:
    with olefile.OleFileIO(
        io.BytesIO(data), raise_defects=olefile.DEFECT_INCORRECT
    ) as ole:
        streams = ole.listdir()
        if len(streams) > 2048:
            raise ValueError("parser_limit")
        root = {path[0].upper() for path in streams if len(path) == 1}
        if "__PROPERTIES_VERSION1.0" not in root:
            raise ValueError("invalid_file")
        props = ole.openstream("__properties_version1.0").read()
        if len(props) < 48 or (len(props) - 32) % 16 or len(props) > 65536:
            raise ValueError("invalid_file")
        table = {}
        for tag, _, value in struct.iter_unpack("<II8s", props[32:]):
            if tag in table:
                raise ValueError("invalid_file")
            table[tag] = int.from_bytes(value[:4], "little")

        def read(tag: int) -> bytes:
            key = f"__substg1.0_{tag:08X}"
            if tag not in table:
                return b""
            if key.upper() not in root:
                raise ValueError("invalid_file")
            raw = ole.openstream([key]).read()
            if len(raw) > 1024 * 1024:
                raise ValueError("parser_limit")
            extra = {0x1F: 2, 0x1E: 1}.get(tag & 0xFFFF, 0)
            if table[tag] not in {len(raw), len(raw) + extra}:
                raise ValueError("invalid_file")
            return bytes(raw)

        def field(number: int) -> str:
            wide = read((number << 16) | 0x1F)
            if wide:
                return clean(wide.decode("utf-16-le").rstrip("\x00"))
            narrow = read((number << 16) | 0x1E)
            if not narrow:
                return ""
            return clean(
                narrow.decode(CHARSETS[table.get(0x3FFD0003, 1252)]).rstrip("\x00")
            )

        kind = field(0x001A).casefold()
        if kind.startswith("ipm.note.smime"):
            raise ValueError("encrypted")
        if kind != "ipm.note" and not kind.startswith("ipm.note."):
            raise ValueError("invalid_file")
        subject = field(0x0037).strip()[:160]
        plain = field(0x1000)
        if plain.strip():
            yield from split(
                Block((subject + "\n" if subject else "") + plain, subject or None)
            )
            return
        markup = field(0x1013)
        if not markup:
            raw = read(0x10130102)
            if not raw:
                raise ValueError("no_text")
            markup = clean(
                raw.decode(CHARSETS[table.get(0x3FDE0003, 65001)]).rstrip("\x00")
            )
        yield from html(markup, subject)
