"""Integrity checks for the private volume, shared by ingestion and downloads."""

import hashlib
import os
import stat
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO
from uuid import UUID

from service.errors import Problem

BLOCK = 1024**2


@dataclass(frozen=True)
class Stored:
    path: Path
    size: int
    digest: bytes

    @property
    def key(self) -> UUID:
        return UUID(self.path.name)

    @contextmanager
    def open(self) -> Iterator[BinaryIO]:
        try:
            flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
            with os.fdopen(os.open(self.path, flags), "rb") as source:
                info = os.fstat(source.fileno())
                if (
                    not stat.S_ISREG(info.st_mode)
                    or info.st_nlink != 1
                    or info.st_size != self.size
                ):
                    raise Problem("integrity_failed", 503)
                yield source
        except OSError:
            raise Problem("unavailable", 503) from None

    def authenticate(self, source: BinaryIO) -> list[bytes]:
        # A second pass may be interrupted by revocation or external
        # corruption. Authenticate each block again before returning it.
        hashes = []
        total = hashlib.sha256()
        seen = 0
        while data := source.read(BLOCK):
            seen += len(data)
            if seen > self.size:
                raise Problem("integrity_failed", 503)
            total.update(data)
            hashes.append(hashlib.sha256(data).digest())
        if seen != self.size or total.digest() != self.digest:
            raise Problem("integrity_failed", 503)
        source.seek(0)
        return hashes

    def check(self) -> list[bytes]:
        with self.open() as stream:
            return self.authenticate(stream)

    def blocks(self, hashes: list[bytes]) -> Iterator[bytes]:
        with self.open() as source:
            for digest in hashes:
                block = source.read(BLOCK)
                if hashlib.sha256(block).digest() != digest:
                    raise Problem("integrity_failed", 503)
                yield block

    def duplicate(self, path: Path) -> "Stored":
        # A restore never aliases its predecessor. The new key already
        # belongs to a leased version before writing anything on disk.
        output = Stored(path, self.size, self.digest)
        temporary = path.with_suffix(".part")
        temporary.unlink(missing_ok=True)
        try:
            with os.fdopen(
                os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb"
            ) as target:
                for block in self.blocks(self.check()):
                    target.write(block)
                target.flush()
                os.fsync(target.fileno())
            os.replace(temporary, path)
            sync_directory(path.parent)
            output.check()
            return output
        finally:
            temporary.unlink(missing_ok=True)


type Original = bytes | Stored


def sync_directory(path: Path) -> None:
    descriptor = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


@contextmanager
def input_stream(raw: Original) -> Iterator[BinaryIO | None]:
    if isinstance(raw, bytes):
        yield None
    else:
        with raw.open() as source:
            raw.authenticate(source)
            yield source


def verify(raw: Original, size: int, digest: bytes) -> None:
    if isinstance(raw, Stored):
        if raw.size != size or raw.digest != digest:
            raise Problem("integrity_failed", 503)
        raw.check()
        return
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
        sync_directory(path.parent)
    finally:
        temporary.unlink(missing_ok=True)
