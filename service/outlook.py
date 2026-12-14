"""Read stored MAPI values from their owning object. Never open an external reference."""

import io
import struct
from datetime import UTC, datetime, timedelta
from typing import BinaryIO, Protocol

import olefile  # type: ignore[import-untyped]

from service.blocks import INLINE_SIZE
from service.correspondence import Enclosure, Envelope, visible
from service.segments import clean

CHARSETS = {
    65001: "utf-8-sig",
    1252: "cp1252",
    28591: "latin1",
    1200: "utf-16-le",
    20127: "ascii",
}
ATTACHMENT = "__ATTACH_VERSION1.0_#"
PROPERTIES = "__properties_version1.0"


class Storage(Protocol):
    def openstream(self, name: list[str]) -> BinaryIO: ...


class Properties:
    def __init__(self, storage: Storage, path: list[str], charset: int = 1252):
        self.storage = storage
        self.path = path
        props = storage.openstream([*path, PROPERTIES]).read(65537)
        start = 8 if path else 32
        if not start + 16 <= len(props) <= 65536 or (len(props) - start) % 16:
            raise ValueError("invalid_file")
        self.count = 0 if path else int.from_bytes(props[20:24], "little")
        self.table: dict[int, int] = {}
        self.ids: set[int] = set()
        for tag, _, value in struct.iter_unpack("<IIQ", props[start:]):
            if tag >> 16 in self.ids:
                raise ValueError("invalid_file")
            self.ids.add(tag >> 16)
            self.table[tag] = value
        self.charset = self.number(0x3FFD0003, charset)

    def number(self, tag: int, default: int = 0) -> int:
        # A mistyped visibility or method flag must not become a permissive default.
        if tag >> 16 in self.ids and tag not in self.table:
            raise ValueError("invalid_file")
        if tag not in self.table:
            return default
        return self.table[tag] & (0xFFFF if tag & 0xFFFF == 0xB else 0xFFFFFFFF)

    def read(self, tag: int, limit: int = 1024**2) -> bytes:
        if tag not in self.table:
            return b""
        raw = self.storage.openstream([*self.path, f"__substg1.0_{tag:08X}"]).read(
            limit + 1
        )
        if len(raw) > limit:
            raise ValueError("parser_limit")
        extra = {0x1F: 2, 0x1E: 1}.get(tag & 0xFFFF, 0)
        if self.number(tag) not in {len(raw), len(raw) + extra}:
            raise ValueError("invalid_file")
        return raw

    def text(self, number: int) -> str:
        wide = self.read((number << 16) | 0x1F)
        if wide:
            return clean(wide.decode("utf-16-le").rstrip("\x00"))
        narrow = self.read((number << 16) | 0x1E)
        return (
            clean(narrow.decode(CHARSETS[self.charset]).rstrip("\x00"))
            if narrow
            else ""
        )

    def attachment(self, ordinal: int) -> Enclosure:
        if self.number(0x0E210003, ordinal) != ordinal:
            raise ValueError("invalid_file")
        if self.number(0x7FFE000B) or self.number(0x37140003):
            return Enclosure(None, None, "attachment_hidden")
        if self.number(0x37050003) != 1:
            return Enclosure(None, None, "unsupported_format")
        name = self.text(0x3707) or self.text(0x3704)
        return Enclosure(name, self.read(0x37010102, INLINE_SIZE))

    def sender(self) -> str | None:
        name = self.text(0x0C1A)
        address = self.text(0x5D01)
        if not address and self.text(0x0C1E).casefold() == "smtp":
            address = self.text(0x0C1F)
        if name and address and name != address:
            return visible(f"{name} <{address}>", 320)
        return visible(name or address, 320) if name or address else None

    def sent(self) -> str | None:
        # PidTagClientSubmitTime is a UTC FILETIME. Receipt and last edit
        # describe different events and are never substituted for sending.
        value = self.table.get(0x00390040)
        if not value:
            return None
        return (
            datetime(1601, 1, 1, tzinfo=UTC) + timedelta(microseconds=value // 10)
        ).isoformat()

    def body(self) -> tuple[str, bool]:
        plain = self.text(0x1000)
        if plain.strip():
            return plain, False
        markup = self.text(0x1013)
        if not markup:
            raw = self.read(0x10130102)
            if raw:
                markup = clean(
                    raw.decode(CHARSETS[self.number(0x3FDE0003, 65001)]).rstrip("\x00")
                )
        return markup, True


def read(data: bytes) -> Envelope:
    with olefile.OleFileIO(
        io.BytesIO(data), raise_defects=olefile.DEFECT_INCORRECT
    ) as storage:
        paths: list[list[str]] = storage.listdir(streams=True, storages=True)
        if len(paths) > 2048:
            raise ValueError("parser_limit")
        if len({tuple(p.upper() for p in path) for path in paths}) != len(paths):
            raise ValueError("invalid_file")
        props = Properties(storage, [])
        kind = props.text(0x001A).casefold()
        if kind.startswith(("ipm.note.smime", "ipm.note.rpmsg")):
            raise ValueError("encrypted")
        if kind != "ipm.note" and not kind.startswith("ipm.note."):
            raise ValueError("invalid_file")
        if props.count > 24:
            raise ValueError("parser_limit")
        files: list[Enclosure] = []
        # Only direct, declared attachment storages count. A stale child
        # stream or an embedded message must never supply a top-level body.
        names = {
            p[0].upper()
            for p in paths
            if len(p) == 1 and p[0].upper().startswith(ATTACHMENT)
        }
        # A stray stream with no attachment table is never read. A complete
        # storage cannot vanish just because its parent declares zero files.
        described = any(
            len(p) == 2 and p[0].upper() in names and p[1].lower() == PROPERTIES
            for p in paths
        )
        if (props.count or described) and names != {
            f"{ATTACHMENT}{i:08X}" for i in range(props.count)
        }:
            raise ValueError("invalid_file")
        for i in range(props.count):
            try:
                child = Properties(storage, [f"{ATTACHMENT}{i:08X}"], props.charset)
                files.append(child.attachment(i))
            except (OSError, ValueError, KeyError) as error:
                files.append(
                    Enclosure(
                        None,
                        None,
                        "parser_limit"
                        if str(error) == "parser_limit"
                        else "invalid_file",
                    )
                )
        subject = props.text(0x0037)
        sent = props.sent()
        body, html = props.body()
        return Envelope(
            visible(subject, 160) if subject.strip() else None,
            props.sender(),
            sent,
            sent,
            body,
            html,
            files,
        )
