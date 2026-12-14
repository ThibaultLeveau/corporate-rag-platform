"""Read bounded tar and gzip streams without writing any archive-supplied path."""

import os
import tarfile
import tempfile
import zlib
from collections.abc import Callable
from typing import BinaryIO, Protocol

from service.packages import valid_path


class Readable(Protocol):
    def read(self, size: int, /) -> bytes: ...


type Append = Callable[[str, int, Readable], None]
CHUNK = 1024**2
BLOCK = tarfile.BLOCKSIZE


def padding(raw: BinaryIO, size: int) -> None:
    while size > 0:
        data = raw.read(min(size, CHUNK))
        if not data or data.strip(b"\0"):
            raise ValueError("invalid_file")
        size -= len(data)


def read_tar(raw: BinaryIO, append: Append) -> None:
    size = raw.seek(0, os.SEEK_END)
    raw.seek(0)
    if size % BLOCK:
        raise ValueError("invalid_file")
    end = 0
    names: set[str] = set()
    with tarfile.open(
        fileobj=raw, mode="r:", encoding="utf-8", errors="strict"
    ) as archive:
        for index, member in enumerate(archive):
            if index >= 1500 or member.offset_data - end > 65536 + 2 * BLOCK:
                raise ValueError("parser_limit")
            name = member.name
            # extractfile can resolve links and reconstruct sparse holes.
            # Only regular streams are read. Metadata must not change size.
            if (
                member.type not in {tarfile.REGTYPE, tarfile.AREGTYPE, tarfile.DIRTYPE}
                or member.linkname
                or member.sparse is not None
                or any(
                    k == "size" or k.lower().startswith(("gnu.sparse", "schily."))
                    for k in member.pax_headers
                )
                or not valid_path(name)
                or name.casefold() in names
                or member.offset != end
                or not end + BLOCK <= member.offset_data <= size
                or not 0 <= member.size <= size - member.offset_data
            ):
                raise ValueError("invalid_file")
            names.add(name.casefold())
            if member.isdir():
                if member.size:
                    raise ValueError("invalid_file")
            else:
                source = archive.extractfile(member)
                if source is None:
                    raise ValueError("invalid_file")
                with source:
                    append(name, member.size, source)
            raw.seek(member.offset_data + member.size)
            padding(raw, (-member.size) % BLOCK)
            end = raw.tell()
        # The standard reader accepts a missing terminator, stops on some
        # malformed headers and ignores concatenated archives. Reject all three.
        if size - end < 2 * BLOCK:
            raise ValueError("invalid_file")
        raw.seek(end)
        padding(raw, size - end)


def inflate(raw: BinaryIO, output: BinaryIO, maximum: int) -> int:
    compressed = raw.seek(0, os.SEEK_END)
    raw.seek(0)
    # gzip wrappers validate CRC and the uncompressed length at EOF. Reject
    # concatenated streams, even if a second header starts in a later chunk.
    decoder = zlib.decompressobj(16 + zlib.MAX_WBITS)
    total = 0
    while chunk := raw.read(65536):
        while chunk:
            if decoder.eof:
                raise ValueError("invalid_file")
            data = decoder.decompress(chunk, CHUNK)
            total += len(data)
            if total > max(65536, 200 * compressed):
                raise ValueError("parser_limit")
            if total > maximum:
                raise ValueError("import_limit")
            output.write(data)
            chunk = decoder.unconsumed_tail
    if not decoder.eof or decoder.unused_data or not total:
        raise ValueError("invalid_file")
    output.seek(0)
    return total


def read(raw: BinaryIO, kind: str, limit: int, append: Append) -> None:
    if kind == "tar":
        read_tar(raw, append)
        return
    with tempfile.TemporaryFile() as output:
        if kind == "gz":
            size = inflate(raw, output, min(64 * CHUNK, limit))
            # The parent supplies the verified original filename minus .gz.
            # Never forward private filenames through argv or gzip metadata.
            append("entry", size, output)
        else:
            inflate(raw, output, limit + 3 * CHUNK)
            read_tar(output, append)
