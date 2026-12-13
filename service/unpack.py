"""Read a ZIP from stdin, never extract it to disk or interpret its contents."""

import io
import resource
import stat
import struct
import sys
import zipfile
from pathlib import Path

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from service.packages import inspect_archive


def unpack() -> None:
    resource.setrlimit(resource.RLIMIT_CPU, (4, 5))
    if sys.platform == "linux":
        resource.setrlimit(resource.RLIMIT_AS, (256 * 1024**2,) * 2)
    raw = sys.stdin.buffer.read(8388609)
    if not raw.startswith(b"PK\x03\x04") or len(raw) > 8388608:
        raise ValueError("invalid_file")
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        inspect_archive(archive)
        files = 0
        for info in archive.infolist():
            kind = stat.S_IFMT(info.external_attr >> 16)
            if info.is_dir():
                if kind not in (0, stat.S_IFDIR) or info.file_size:
                    raise ValueError("invalid_file")
                continue
            if kind not in (0, stat.S_IFREG) or info.external_attr & 0x400:
                raise ValueError("invalid_file")
            files += 1
            if (
                files > 500
                or info.file_size > 8388608
                or info.file_size > max(65536, info.compress_size * 200)
            ):
                raise ValueError("parser_limit")
            with archive.open(info) as entry:
                data = entry.read(info.file_size + 1)
            if info.file_size != len(data):
                raise ValueError("invalid_file")
            path = info.filename.encode()
            # Length prefixes keep arbitrary binary content out of JSON and logs.
            sys.stdout.buffer.write(struct.pack(">II", len(path), len(data)))
            sys.stdout.buffer.write(path)
            sys.stdout.buffer.write(data)
        if not files:
            raise ValueError("invalid_file")


if __name__ == "__main__":
    try:
        unpack()
    except Exception as exc:  # noqa: BLE001 - return a stable classification only
        sys.exit({"parser_limit": 2, "encrypted": 3}.get(str(exc), 1))
