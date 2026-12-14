"""Lightweight signature checks shared by uploads and the offline attachment reader."""

from service import image_containers
from service.blocks import COMPOUND, COMPOUND_TYPES, IMAGE_TYPES, PACKAGES, FileType
from service.errors import Problem
from service.text_sources import BOMS


def image_signature(data: bytes) -> str | None:
    if data.startswith(image_containers.GIF_HEADERS):
        return "GIF"
    if image_containers.heif(data):
        return "HEIF"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "PNG"
    if data.startswith(b"\xff\xd8\xff"):
        return "JPEG"
    if data.startswith((b"II*\x00", b"MM\x00*")):
        return "TIFF"
    if data.startswith(b"BM") and b"\0" in data[:16]:
        return "BMP"
    if data.startswith(b"RIFF") and data[8:12] == b"WEBP":
        return "WEBP"
    return None


def validate_signature(fmt: FileType, header: bytes, *, has_null: bool) -> None:
    # Encrypted XLSB files have a compound envelope. The sandbox only
    # identifies that envelope and never indexes it as a legacy workbook.
    if fmt == "xlsb" and header.startswith(COMPOUND):
        return
    if (
        not header
        or (fmt == "pdf") != header.startswith(b"%PDF-")
        or (fmt in PACKAGES) != header.startswith(b"PK\x03\x04")
        or (fmt in COMPOUND_TYPES) != header.startswith(COMPOUND)
        or (fmt == "rtf") != header.startswith(b"{\\rtf")
        or IMAGE_TYPES.get(fmt) != image_signature(header)
        or (
            fmt not in IMAGE_TYPES
            and fmt not in PACKAGES
            and fmt not in COMPOUND_TYPES
            and fmt not in ("pdf", "rtf")
            and has_null
            and not any(header.startswith(marker) for marker, _ in BOMS)
        )
    ):
        raise Problem("invalid_file", 422)
