"""Read one sealed container. Never materialize paths supplied by the sender."""

import resource
import stat
import struct
import sys
import zipfile
import zlib
from pathlib import Path
from typing import BinaryIO

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from service import seven_zip, tar_stream
from service.packages import valid_path

BLOCK = 1024**2
PREFIX = struct.Struct(">III")


class Stream:
    """Write length-delimited members to the parent's anonymous, bounded file."""

    def __init__(self, output: BinaryIO, maximum: int, count: int) -> None:
        self.output = output
        self.remaining = maximum
        self.count = count
        self.files = 0

    def append(self, name: str, size: int, source: tar_stream.Readable) -> None:
        self.files += 1
        if self.files > self.count or size > self.remaining:
            raise ValueError("import_limit")
        if not 0 <= size <= 64 * BLOCK:
            raise ValueError("parser_limit")
        self.remaining -= size
        path = name.encode()
        if not valid_path(name) or not 1 <= len(path) <= 5600:
            raise ValueError("invalid_file")
        start = self.output.tell()
        self.output.write(PREFIX.pack(len(path), size, 0))
        self.output.write(path)
        left = size
        try:
            while left:
                chunk = source.read(min(BLOCK, left))
                if not chunk or len(chunk) > left:
                    raise EOFError
                self.output.write(chunk)
                left -= len(chunk)
            if source.read(1):
                raise ValueError("invalid_file")
        except (zipfile.BadZipFile, EOFError, zlib.error):
            # A corrupt stream has no usable digest. Preserve the directory
            # entry and discard every byte so siblings keep their own offsets.
            self.output.seek(start)
            self.output.write(PREFIX.pack(len(path), size, 1))
            self.output.write(path)
            self.output.truncate()


def read_zip(raw: BinaryIO, stream: Stream) -> None:
    if raw.read(4) != b"PK\x03\x04":
        raise ValueError("invalid_file")
    raw.seek(0)
    with zipfile.ZipFile(raw) as archive:
        entries = archive.infolist()
        if len(entries) > 1500:
            raise ValueError("parser_limit")
        names: set[str] = set()
        for info in entries:
            if info.flag_bits & (1 | 64):
                raise ValueError("encrypted")
            name = info.filename
            kind = stat.S_IFMT(info.external_attr >> 16)
            if (
                info.orig_filename != name
                or not valid_path(name)
                or info.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED)
                or info.external_attr & 0x400
                or name.casefold() in names
                or (info.is_dir() and (kind not in (0, stat.S_IFDIR) or info.file_size))
                or (not info.is_dir() and kind not in (0, stat.S_IFREG))
            ):
                raise ValueError("invalid_file")
            names.add(name.casefold())
            if info.file_size > max(65536, info.compress_size * 200):
                raise ValueError("parser_limit")
            with archive.open(info) as source:
                if not info.is_dir():
                    stream.append(name, info.file_size, source)


def main() -> None:
    kind, count, limit = sys.argv[1:]
    maximum = int(limit)
    resource.setrlimit(resource.RLIMIT_CPU, (6, 7))
    resource.setrlimit(resource.RLIMIT_FSIZE, (maximum + 3 * BLOCK,) * 2)
    if sys.platform == "linux":
        resource.setrlimit(resource.RLIMIT_AS, (256 * BLOCK,) * 2)
    stream = Stream(sys.stdout.buffer, maximum, int(count))
    if kind == "zip":
        read_zip(sys.stdin.buffer, stream)
    elif kind == "7z":
        seven_zip.read(sys.stdin.buffer, stream.append)
    elif kind in {"tar", "tar.gz", "tgz", "gz"}:
        tar_stream.read(sys.stdin.buffer, kind, maximum, stream.append)
    if not stream.files:
        raise ValueError("invalid_file")
    sys.stdout.buffer.flush()


if __name__ == "__main__":
    try:
        main()
    except OSError:
        sys.exit(5)
    except Exception as exc:  # noqa: BLE001 - never echo names or parser diagnostics
        sys.exit(
            {
                "parser_limit": 2,
                "encrypted": 3,
                "import_limit": 4,
                "dependency_missing": 6,
            }.get(str(exc), 1)
        )
