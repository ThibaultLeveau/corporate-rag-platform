"""Read bounded XML parts in memory. Never unpack packages or fetch linked files."""

import io
import re
import stat
from xml.etree.ElementTree import Element
from zipfile import ZIP_DEFLATED, ZIP_STORED, ZipFile

from defusedxml.ElementTree import fromstring


def valid_path(name: str) -> bool:
    return (
        bool(name)
        and not re.search(r"[\\:\x00-\x1f]", name)
        and all(
            part not in ("", ".", "..") for part in name.removesuffix("/").split("/")
        )
    )


def inspect_archive(archive: ZipFile) -> None:
    entries = archive.infolist()
    if len(entries) > 1500 or sum(f.file_size for f in entries) > 32 * 1024**2:
        raise ValueError("parser_limit")
    unique: set[str] = set()
    for entry in entries:
        name = entry.filename.casefold()
        if entry.flag_bits & 1:
            raise ValueError("encrypted")
        if (
            not valid_path(name)
            or name in unique
            or entry.orig_filename != entry.filename
            or stat.S_ISLNK(entry.external_attr >> 16)
            or entry.compress_type not in (ZIP_STORED, ZIP_DEFLATED)
        ):
            raise ValueError("invalid_file")
        unique.add(name)


def office_package(data: bytes) -> ZipFile:
    if not data.startswith(b"PK\x03\x04"):
        raise ValueError("invalid_file")
    archive = ZipFile(io.BytesIO(data))
    try:
        inspect_archive(archive)
        if any(
            "vbaproject" in name.lower()
            or name.lower().startswith(("basic/", "scripts/"))
            or "/activex/" in name.lower()
            for name in archive.namelist()
        ):
            raise ValueError("invalid_file")
    except (ValueError, RuntimeError):
        archive.close()
        raise
    return archive


def part(archive: ZipFile, name: str, tag: str | None = None) -> Element:
    data = archive.read(name)
    root = fromstring(data, forbid_dtd=True)
    if tag is not None and root.tag != tag:
        raise ValueError("invalid_file")
    return root
