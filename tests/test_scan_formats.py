"""Animated scans and camera photos keep only actual displayed pixels."""

from io import BytesIO

import pytest

from service import signatures
from service.blocks import CaptureSettings
from service.errors import Problem
from service.page_jobs import parse_image
from service.scans import frames
from tests.ocr_checks import animation, encode, photo
from tests.ocr_checks import page as scan_line


@pytest.mark.parametrize("fmt", ["heic", "heif"])
def test_photo_orientation_and_blank(fmt: str) -> None:
    raw = photo()
    assert signatures.image_signature(raw[:16]) == "HEIF"
    image = next(frames(fmt, BytesIO(raw), 4, only=1))[2]
    assert image.size == (1400, 320)
    assert min(image.crop((0, 0, 660, 160)).tobytes()) < 30
    assert min(image.crop((0, 160, 1400, 320)).tobytes()) > 230
    page = parse_image(fmt, encode(scan_line(""), "HEIF"), CaptureSettings(), 1)
    assert page.status == "blank" and page.total == 1 and not page.chunks


def test_gif_counts_composited_views_and_preserves_numbers() -> None:
    raw = animation()
    assert signatures.image_signature(raw[:16]) == "GIF"
    views = list(frames("gif", raw, 3))
    assert [(n, total) for n, total, _ in views] == [(1, 3), (2, 3), (3, 3)]
    for number, _, image in views:
        isolated = next(frames("gif", BytesIO(raw), 3, only=number))[2]
        assert isolated.tobytes() == image.tobytes()
    assert views[0][2].getextrema() == (0, 255)
    assert views[1][2].getextrema() == (255, 255)
    assert views[2][2].getextrema() == (0, 255)
    assert views[2][2].tobytes() != views[0][2].tobytes()
    assert parse_image("gif", raw, CaptureSettings(), 2).status == "blank"


def test_invalid_or_incomplete_scans_never_publish_the_first_view() -> None:
    raw = animation()
    for fmt, data, code in [
        (
            "heic",
            encode(scan_line("Atlas"), "HEIF", collection=True),
            "image_sequence",
        ),
        ("heif", photo().replace(b"ftypheix", b"ftypmsf1"), "image_sequence"),
        ("heif", photo()[:112], "invalid_file"),
        ("heic", raw, "invalid_file"),
        ("gif", raw[:-1], "invalid_file"),
        ("gif", raw + b"extra", "invalid_file"),
        ("gif", raw[:6] + b"\xff" * 4 + raw[10:], "parser_limit"),
        ("gif", photo(), "invalid_file"),
    ]:
        with pytest.raises(Problem, match=code):
            parse_image(fmt, data, CaptureSettings(), 1)
    with pytest.raises(Problem, match="parser_limit"):
        parse_image("gif", raw, CaptureSettings(page_limit=2), 1)
    with pytest.raises(Problem, match="invalid_file"):
        signatures.validate_signature("gif", photo()[:16], has_null=True)


def test_mixed_brands_and_sequence_boxes() -> None:
    raw = photo()
    compatible = raw.replace(b"ftypheix", b"ftypmif1").replace(b"mif1heix", b"heixmif1")
    assert next(frames("heif", compatible, 1))[2].size == (1400, 320)
    for data in (raw + b"\x00\x00\x00\x08moov", raw.replace(b"mif1heix", b"msf1heix")):
        with pytest.raises(Problem, match="image_sequence"):
            parse_image("heic", data, CaptureSettings(), 1)
    for data in (raw + b"\x00", raw.replace(b"mif1heix", b"avifheix")):
        with pytest.raises(Problem, match="invalid_file"):
            parse_image("heic", data, CaptureSettings(), 1)


def test_combined_pixel_limit_before_composition() -> None:
    raw = animation()
    # Five 20 Mpix descriptors can exhaust the cumulative budget even
    # when each frame is a small update to a large background.
    header = (
        b"GIF89a"
        + (5000).to_bytes(2, "little")
        + (4000).to_bytes(2, "little")
        + bytes(3)
    )
    patch = b"," + bytes(4) + b"\x01\x00\x01\x00\x00\x02\x02\x44\x01\x00"
    with pytest.raises(Problem, match="parser_limit"):
        parse_image("gif", header + patch * 5 + b";", CaptureSettings(), 1)
    with pytest.raises(Problem, match="invalid_file"):
        parse_image("gif", raw[:6] + bytes(4) + raw[10:], CaptureSettings(), 1)
