"""Check both sides of the binary OfficeArt picture reference."""

from io import BytesIO
from struct import pack
from unittest.mock import patch

import olefile  # type: ignore[import-untyped]
import pytest

from service import ingestion, office_images
from service.blocks import CaptureSettings
from service.errors import Problem
from service.ppt_pictures import bitmap
from service.ppt_records import Record
from tests.ocr_checks import encode
from tests.slide_capture import sample, screenshot

DOCUMENT = "PowerPoint Document"
REF = pack("<HI", 0x4104, 1)
TOP = pack("<HI", 0x100, 0x8000)
CROP = TOP + REF
FLAGS = pack("<HHIII", 0x4B2, 0xF00A, 8, 0xC02, 0xA00)
ANCHOR = pack("<hhhh", 1361, 454, 5738, 2563)
SLOT = pack("<HHI", 0x62, 0xF007, 36)
PNG = pack("<HHI", 0x6E00, 0xF01E, 0x284B)


def edit(stream: str, token: bytes, offset: int, replacement: bytes) -> bytes:
    raw = BytesIO(sample("ppt"))
    with olefile.OleFileIO(raw, write_mode=True) as storage:
        store = bytearray(storage.openstream(stream).read())
        pos = store.index(token) + offset
        store[pos : pos + len(replacement)] = replacement
        storage.write_stream(stream, bytes(store))
    return raw.getvalue()


@pytest.mark.parametrize(
    ("stream", "token", "offset", "value"),
    [
        (DOCUMENT, REF, 2, pack("<I", 2)),
        (DOCUMENT, REF, 0, pack("<H", 0x104)),
        (DOCUMENT, TOP, 0, REF),
        (DOCUMENT, TOP, 2, pack("<I", 0x10000)),
        (DOCUMENT, TOP, 0, pack("<HI", 0x106, 0x8)),
        (DOCUMENT, TOP, 0, pack("<HI", 4, 0x20000)),
        (DOCUMENT, SLOT, 8 + 24, pack("<I", 0)),
        (DOCUMENT, SLOT, 8 + 28, pack("<I", 10)),
        (DOCUMENT, SLOT, 8 + 20, pack("<I", 64)),
        (DOCUMENT, SLOT, 8 + 2, b"\x00" * 16),
        ("Pictures", PNG, 2, pack("<H", 0xF01D)),
        ("Pictures", PNG, 8, b"\x00" * 16),
        ("Pictures", PNG, 25, b"\xff\xd8\xff"),
    ],
    ids=[
        "wrong-index",
        "not-a-reference",
        "duplicate",
        "no-area",
        "external",
        "rotation",
        "unused",
        "offset",
        "length",
        "different-id",
        "different-codec",
        "stale-media",
        "header",
    ],
)
def test_invalid_picture_reference(
    stream: str, token: bytes, offset: int, value: bytes
) -> None:
    data = edit(stream, token, offset, value)
    with pytest.raises(Problem, match="invalid_file"):
        ingestion.extract("ppt", data)


@pytest.mark.parametrize("second", [True, False])
def test_jpeg_and_preferred_identifier(second: bool) -> None:
    image = encode(screenshot(), "JPEG")
    current = b"b" * 16
    data = (b"a" * 16 if second else b"") + current + b"\xff" + image
    record = Record(0xF01D, 0x46B if second else 0x46A, memoryview(data))
    slot = Record(
        0xF007,
        5,
        memoryview(b"\x05\x05" + current + b"\x00\x00" + pack("<I", 8 + len(data))),
    )
    assert bitmap(record, slot) == image
    with pytest.raises(ValueError, match="invalid_file"):
        bitmap(
            record,
            Record(
                slot.kind,
                slot.instance,
                memoryview(bytes(slot.data).replace(current, b"a" * 16)),
            ),
        )


def test_required_picture() -> None:
    with pytest.raises(Problem, match="ocr_disabled"):
        ingestion.extract("ppt", sample("ppt"), CaptureSettings(enabled=False))


@pytest.mark.parametrize(
    ("token", "offset", "value"),
    [
        (FLAGS, 12, pack("<I", 0xA08)),
        (ANCHOR, 2, pack("<hh", 7000, 9200)),
        (CROP, 0, pack("<HI", 0x3BF, 0x00020002)),
    ],
)
def test_unreferenced_media_is_never_decoded(
    token: bytes, offset: int, value: bytes
) -> None:
    data = edit(DOCUMENT, token, offset, value)
    with patch("service.slide_images.picture_pixels") as decode:
        page = office_images.read("ppt", data, 1, CaptureSettings(), 0)
        decode.assert_not_called()
        assert page.status == "native" and [c.body for c in page.chunks] == ["Atlas"]


def test_visible_area_matches_the_rendered_ppt() -> None:
    image = office_images.preview("ppt", sample("ppt"), 1)
    assert image.width == 2600
    ink = image.point(lambda x: 255 - x).getbbox()
    assert ink is not None
    assert 220 < ink[0] < 260 and 650 < ink[1] < 720 and ink[2] < 1100 and ink[3] < 800
    assert (
        office_images.read("ppt", sample("ppt"), 2, CaptureSettings(), 0).status
        == "blank"
    )
