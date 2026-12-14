"""Read bounded iWork archives in memory. Resolve only referenced object IDs."""

from collections.abc import Iterator
from dataclasses import dataclass
from zipfile import ZipFile

from service.packages import office_package

MAX_BYTES = 32 * 1024**2
MAX_CHUNK = 65536


@dataclass
class Reader:
    raw: bytes
    cursor: int = 0

    def take(self, length: int) -> bytes:
        end = self.cursor + length
        if end > len(self.raw):
            raise ValueError("invalid_file")
        value = self.raw[self.cursor : end]
        self.cursor = end
        return value

    def integer(self, length: int) -> int:
        return int.from_bytes(self.take(length), "little")

    def varint(self) -> int:
        value = 0
        for shift in range(0, 64, 7):
            byte = self.raw[self.cursor]
            self.cursor += 1
            if shift == 63 and byte > 1:
                raise ValueError("invalid_file")
            value |= (byte & 127) << shift
            if byte < 128:
                return value
        raise ValueError("invalid_file")

    def __bool__(self) -> bool:
        return self.cursor < len(self.raw)


def snappy(raw: bytes, remaining: int) -> bytes:
    """Raw Snappy blocks, each preceded by a varint uncompressed length."""
    src = Reader(raw)
    expected = src.varint()
    if expected > min(remaining, MAX_CHUNK):
        raise ValueError("parser_limit")
    out = bytearray()
    while src:
        tag = src.integer(1)
        operation = tag & 3
        size = 1 + (tag >> 2)
        if operation == 0:
            if size > 60:
                size = 1 + src.integer(size - 60)
            if len(out) + size > expected:
                raise ValueError("invalid_file")
            out.extend(src.take(size))
            continue
        if operation == 1:
            size = 4 + ((tag >> 2) & 7)
            distance = ((tag & 224) << 3) + src.integer(1)
        else:
            distance = src.integer(2 if operation == 2 else 4)
        if not 1 <= distance <= len(out) or len(out) + size > expected:
            raise ValueError("invalid_file")
        # A match may overlap the bytes it is writing. Repeat only its
        # prefix, never copy a full 64 KiB window for a short match.
        start = len(out) - distance
        pattern = out[start : start + min(distance, size)]
        out.extend((pattern * ((size + distance - 1) // distance))[:size])
    if len(out) != expected:
        raise ValueError("invalid_file")
    return bytes(out)


def expand(data: bytes, remaining: int) -> bytes:
    src = Reader(data)
    decoded = bytearray()
    blocks = 0
    while src:
        blocks += 1
        if blocks > 1024:
            raise ValueError("parser_limit")
        if src.integer(1) != 0:
            raise ValueError("invalid_file")
        decoded.extend(snappy(src.take(src.integer(3)), remaining - len(decoded)))
    return bytes(decoded)


@dataclass(frozen=True)
class Message:
    """Subset of protobuf wire types used by the static document readers."""

    fields: dict[int, list[int | bytes]]

    @classmethod
    def parse(cls, raw: bytes) -> "Message":
        reader = Reader(raw)
        fields: dict[int, list[int | bytes]] = {}
        count = 0
        while reader:
            count += 1
            if count > 100000:
                raise ValueError("parser_limit")
            key = reader.varint()
            number, wire = key >> 3, key & 7
            if not 1 <= number < 2**29:
                raise ValueError("invalid_file")
            value: int | bytes
            if wire == 0:
                value = reader.varint()
            elif wire == 2:
                value = reader.take(reader.varint())
            elif wire in (1, 5):
                value = reader.integer(8 if wire == 1 else 4)
            else:
                raise ValueError("invalid_file")
            fields.setdefault(number, []).append(value)
        return cls(fields)

    def number(self, field: int, default: int | None = None) -> int:
        values = self.fields.get(field)
        if not values and default is not None:
            return default
        if not values or len(values) != 1 or not isinstance(values[0], int):
            raise ValueError("invalid_file")
        return values[0]

    def numbers(self, field: int) -> Iterator[int]:
        for value in self.fields.get(field, []):
            if isinstance(value, int):
                yield value
            else:
                reader = Reader(value)
                while reader:
                    yield reader.varint()

    def data(self, field: int) -> bytes:
        values = self.fields.get(field)
        if not values or len(values) != 1 or not isinstance(values[0], bytes):
            raise ValueError("invalid_file")
        return values[0]

    def text(self, field: int) -> str:
        return self.data(field).decode("utf-8")

    def child(self, field: int) -> "Message":
        return Message.parse(self.data(field))

    def children(self, field: int) -> Iterator["Message"]:
        for value in self.fields.get(field, []):
            if not isinstance(value, bytes):
                raise TypeError("invalid_file")
            yield Message.parse(value)

    def reference(self, field: int) -> int:
        return self.child(field).number(1)


@dataclass(frozen=True)
class Object:
    kind: int
    body: bytes | None
    component: str = ""
    resources: tuple[int, ...] = ()
    links: frozenset[int] = frozenset()


@dataclass(frozen=True)
class Archive:
    objects: dict[int, Object]

    def read(self, ident: int, kind: int) -> Message:
        obj = self.objects[ident]
        if obj.kind != kind or obj.body is None:
            raise ValueError("invalid_file")
        return Message.parse(obj.body)

    @classmethod
    def load(cls, archive: ZipFile) -> "Archive":
        if any(
            f.casefold().endswith((".iwpv2", ".iwph", ".iwpv"))
            for f in archive.namelist()
        ):
            raise ValueError("encrypted")
        if "Index.zip" in archive.namelist():
            if "Index/Document.iwa" in archive.namelist():
                raise ValueError("invalid_file")
            with office_package(archive.read("Index.zip")) as nested:
                return cls.collect(nested, "")
        return cls.collect(archive, "Index/")

    @classmethod
    def collect(cls, archive: ZipFile, prefix: str) -> "Archive":
        archive.getinfo(prefix + "Document.iwa")
        remaining = MAX_BYTES
        objects: dict[int, Object] = {}
        remaining_links = 250000
        for path in archive.namelist():
            if not path.startswith(prefix) or not path.endswith(".iwa"):
                continue
            data = expand(archive.read(path), remaining)
            remaining -= len(data)
            reader = Reader(data)
            while reader:
                if len(objects) >= 50000:
                    raise ValueError("parser_limit")
                entry = Message.parse(reader.take(reader.varint()))
                ident = entry.number(1)
                if not ident or ident in objects:
                    raise ValueError("invalid_file")
                parts = list(entry.children(2))
                if not parts:
                    raise ValueError("invalid_file")
                payload = reader.take(sum(part.number(3) for part in parts))
                # Delta objects are not standalone representations. Inactive
                # patches may be skipped, but never resolve one as evidence.
                complete = len(parts) == 1 and not entry.number(3, 0)
                links: set[int] = set()
                if complete and parts[0].number(1) in (
                    10000,
                    2001,
                    2003,
                    2008,
                    6000,
                    6001,
                    6005,
                    6218,
                    6372,
                ):
                    for key in parts[0].numbers(5):
                        remaining_links -= 1
                        if remaining_links < 0:
                            raise ValueError("parser_limit")
                        links.add(key)
                objects[ident] = Object(
                    parts[0].number(1),
                    payload if complete else None,
                    path,
                    tuple(parts[0].numbers(6))
                    if complete and parts[0].number(1) == 3005
                    else (),
                    frozenset(links),
                )
        return cls(objects)
