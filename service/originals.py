"""Integrity checks for the private volume, shared by ingestion and downloads."""

import hashlib
import os
import stat
from pathlib import Path

from service.errors import Problem


def verify(raw: bytes, size: int, digest: bytes) -> None:
    if len(raw) != size or hashlib.sha256(raw).digest() != digest:
        raise Problem("integrity_failed", 503)


def read(path: Path, size: int, digest: bytes) -> bytes:
    try:
        with os.fdopen(
            os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb"
        ) as source:
            info = os.fstat(source.fileno())
            if not stat.S_ISREG(info.st_mode) or info.st_size != size:
                raise Problem("integrity_failed", 503)
            raw = source.read(size + 1)
    except OSError:
        raise Problem("unavailable", 503) from None
    verify(raw, size, digest)
    return raw


def store(path: Path, raw: bytes, digest: bytes) -> None:
    # Only the current lease holder under the publication lock can replace a
    # partial file from an interrupted attempt. No published version uses this key.
    temporary = path.with_suffix(".part")
    temporary.unlink(missing_ok=True)
    try:
        with os.fdopen(
            os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb"
        ) as target:
            target.write(raw)
            target.flush()
            os.fsync(target.fileno())
        read(temporary, len(raw), digest)
        os.replace(temporary, path)
        directory = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(directory)
        finally:
            os.close(directory)
    finally:
        temporary.unlink(missing_ok=True)
