"""Read the 7-Zip data stream from a sealed descriptor with libarchive.

Only the 7-Zip decoder is enabled. No extract-to-disk, external filter,
volume lookup or passphrase callback is registered.
"""

import ctypes as c
import os
import stat
import struct
import sys
import unicodedata
import zlib
from functools import lru_cache
from typing import BinaryIO

from service.packages import valid_path
from service.tar_stream import Append

SIGNATURE = b"7z\xbc\xaf'\x1c"
FRAME = struct.Struct("<6sBBIQQI")
BLOCK = 1024**2
EOF = 1
WARN = -20


@lru_cache(maxsize=1)
def library() -> c.CDLL:
    # Bind the stable system ABI explicitly, including pointer-sized results.
    # Loading a document never invokes a compiler or searches a user directory.
    lib = c.CDLL(
        "/usr/lib/libarchive.2.dylib"
        if sys.platform == "darwin"
        else "libarchive.so.13"
    )
    lib.archive_read_new.argtypes = []
    lib.archive_read_new.restype = c.c_void_p
    for func in (
        lib.archive_read_support_filter_none,
        lib.archive_read_support_format_7zip,
        lib.archive_read_free,
        lib.archive_read_close,
        lib.archive_read_has_encrypted_entries,
        lib.archive_entry_is_encrypted,
        lib.archive_entry_sparse_count,
        lib.archive_entry_size_is_set,
    ):
        func.argtypes = [c.c_void_p]
        func.restype = c.c_int
    for func in (
        lib.archive_entry_pathname_utf8,
        lib.archive_entry_hardlink,
        lib.archive_entry_symlink,
        lib.archive_error_string,
    ):
        func.argtypes = [c.c_void_p]
        func.restype = c.c_char_p
    lib.archive_entry_filetype.argtypes = [c.c_void_p]
    lib.archive_entry_filetype.restype = c.c_uint
    lib.archive_entry_size.argtypes = [c.c_void_p]
    lib.archive_entry_size.restype = c.c_int64
    lib.archive_read_open_fd.argtypes = [c.c_void_p, c.c_int, c.c_size_t]
    lib.archive_read_open_fd.restype = c.c_int
    lib.archive_read_next_header.argtypes = [c.c_void_p, c.POINTER(c.c_void_p)]
    lib.archive_read_next_header.restype = c.c_int
    lib.archive_read_data.argtypes = [c.c_void_p, c.c_void_p, c.c_size_t]
    lib.archive_read_data.restype = c.c_ssize_t
    return lib


def create(lib: c.CDLL) -> int:
    handle = lib.archive_read_new()
    if not handle:
        raise MemoryError
    if lib.archive_read_support_filter_none(
        handle
    ) or lib.archive_read_support_format_7zip(handle):
        lib.archive_read_free(handle)
        raise ValueError("dependency_missing")
    return int(handle)


@lru_cache(maxsize=1)
def available() -> bool:
    try:
        lib = library()
        return int(lib.archive_read_free(create(lib))) == 0
    except (OSError, AttributeError, ValueError, MemoryError):
        return False


def frame(raw: BinaryIO) -> int:
    length = raw.seek(0, os.SEEK_END)
    raw.seek(0)
    fixed = raw.read(FRAME.size)
    signature, major, _, checksum, offset, size, digest = FRAME.unpack(fixed)
    if (
        signature != SIGNATURE
        or major != 0
        or checksum != zlib.crc32(fixed[12:])
        or not size
        or FRAME.size + offset + size != length
    ):
        raise ValueError("invalid_file")
    if size > 8 * BLOCK:
        raise ValueError("parser_limit")
    raw.seek(FRAME.size + offset)
    if digest != zlib.crc32(raw.read(size)):
        raise ValueError("invalid_file")
    raw.seek(0)
    return length


def failure(lib: c.CDLL, handle: int, code: int) -> None:
    # The native error can contain a private path. Never propagate it.
    message = lib.archive_error_string(handle) or b""
    if (
        lib.archive_read_has_encrypted_entries(handle) > 0
        or b"encrypt" in message.lower()
    ):
        raise ValueError("encrypted")
    if b"memory" in message.lower():
        raise ValueError("parser_limit")
    # Only a recoverable data CRC warning allows the next entry to be read.
    if code == WARN and b"crc" in message.lower():
        raise EOFError
    raise ValueError("invalid_file")


class Content:
    def __init__(self, lib: c.CDLL, handle: int) -> None:
        self.lib = lib
        self.handle = handle

    def read(self, size: int) -> bytes:
        if not 1 <= size <= BLOCK:
            raise ValueError("parser_limit")
        data = c.create_string_buffer(size)
        used = self.lib.archive_read_data(self.handle, data, size)
        if used < 0:
            failure(self.lib, self.handle, used)
        if used > size:
            raise ValueError("invalid_file")
        return data.raw[:used]


def walk(lib: c.CDLL, handle: int, compressed: int, append: Append) -> None:
    names: set[str] = set()
    total = 0
    while True:
        entry = c.c_void_p()
        status = lib.archive_read_next_header(handle, c.byref(entry))
        if status == EOF:
            return
        if status or not entry.value:
            failure(lib, handle, status)
        if (
            lib.archive_entry_is_encrypted(entry)
            or lib.archive_read_has_encrypted_entries(handle) > 0
        ):
            raise ValueError("encrypted")
        if len(names) >= 1500:
            raise ValueError("parser_limit")
        path = lib.archive_entry_pathname_utf8(entry)
        if not path or len(path) > 5600:
            raise ValueError("invalid_file")
        name = unicodedata.normalize("NFC", path.decode())
        key = name.removesuffix("/").casefold()
        size = lib.archive_entry_size(entry)
        kind = lib.archive_entry_filetype(entry)
        if (
            not valid_path(name)
            or key in names
            or lib.archive_entry_hardlink(entry) is not None
            or lib.archive_entry_symlink(entry) is not None
            or lib.archive_entry_sparse_count(entry)
            or not lib.archive_entry_size_is_set(entry)
            or size < 0
            or kind not in (stat.S_IFREG, stat.S_IFDIR)
        ):
            raise ValueError("invalid_file")
        names.add(key)
        if kind == stat.S_IFDIR:
            if size:
                raise ValueError("invalid_file")
            continue
        if name.endswith("/"):
            raise ValueError("invalid_file")
        total += size
        # A solid block can span many files. Charge its total logical output.
        if total > max(65536, 200 * compressed):
            raise ValueError("parser_limit")
        append(name, size, Content(lib, handle))


def read(raw: BinaryIO, append: Append) -> None:
    if not available():
        raise ValueError("dependency_missing")
    size = frame(raw)
    lib = library()
    handle = create(lib)
    try:
        # Seek the descriptor itself after checking the header. The Python
        # buffered reader can otherwise satisfy seek(0) from its internal cache.
        os.lseek(raw.fileno(), 0, os.SEEK_SET)
        status = lib.archive_read_open_fd(handle, raw.fileno(), 65536)
        if status:
            failure(lib, handle, status)
        walk(lib, handle, size, append)
        if lib.archive_read_close(handle):
            raise ValueError("invalid_file")
    finally:
        lib.archive_read_free(handle)
