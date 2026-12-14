"""Check the displayed Keynote resource, never an original, thumbnail or edit."""

from dataclasses import replace
from io import BytesIO
from unittest.mock import patch
from zipfile import ZipFile

import pytest

from service import ingestion, office_images
from service.blocks import CaptureSettings
from service.errors import Problem
from service.iwork import Archive
from tests.slide_capture import sample
from tests.xlsb import package


def graph() -> Archive:
    with ZipFile(BytesIO(sample("key"))) as archive:
        return Archive.load(archive)


def change(source: Archive, ident: int, before: bytes, after: bytes) -> None:
    obj = source.objects[ident]
    assert obj.body is not None and before in obj.body
    source.objects[ident] = replace(obj, body=obj.body.replace(before, after, 1))


def test_active_pixels_only() -> None:
    image = office_images.preview("key", sample("key"), 1)
    assert image.width == 2600
    bounds = image.point(lambda x: 255 - x).getbbox()
    assert bounds is not None
    assert (
        307 < bounds[0] < 348
        and bounds[2] < 1050
        and 619 < bounds[1] < 710
        and bounds[3] < 785
    )
    page = office_images.read("key", sample("key"), 2, CaptureSettings(), 0)
    assert page.status == "blank" and not page.chunks


@pytest.mark.parametrize(
    ("ident", "before", "after"),
    [
        (13500, "5a0308f403", "5a0308f503"),
        (13500, "5a0308f403", "620308f403"),
        (13500, "5a0308f403", "6a0308f403"),
        (13500, "120308c965", "1203089849"),
        (13500, "2500000000", "250000803f"),
        (13500, "180325", "180725"),
        (13500, "", "2a0308bd69"),
        (13500, "", "7200"),
        (13500, "", "b00101"),
        (2, b"capture-500.png".hex(), b"../outside1.png".hex()),
        (2, "fc50a8b6a11f35be", "cc50a8b6a11f35be"),
    ],
    ids=[
        "different-media",
        "thumbnail-only",
        "original-only",
        "different-parent",
        "rotation",
        "flip",
        "mask",
        "adjustments",
        "background",
        "external",
        "checksum",
    ],
)
def test_uncertain_image_fails_closed(ident: int, before: str, after: str) -> None:
    source = graph()
    change(source, ident, bytes.fromhex(before), bytes.fromhex(after))
    with (
        patch.object(Archive, "load", return_value=source),
        pytest.raises(ValueError, match="invalid_file"),
    ):
        office_images.preview("key", sample("key"), 1)


def test_wrong_component() -> None:
    source = graph()
    source.objects[13500] = replace(
        source.objects[13500], component="Index/Slide-12001.iwa"
    )
    with (
        patch.object(Archive, "load", return_value=source),
        pytest.raises(ValueError, match="invalid_file"),
    ):
        office_images.preview("key", sample("key"), 1)


def test_broken_blob_cannot_be_substituted_and_attachments_cannot_omit_it() -> None:
    with ZipFile(BytesIO(sample("key"))) as archive:
        parts = {key: archive.read(key) for key in archive.namelist()}
    parts["Data/orphan.png"] = parts["Data/capture-500.png"]
    parts["Data/capture-500.png"] = parts["Data/cover-501.png"]
    with pytest.raises(Problem, match="invalid_file"):
        ingestion.extract("key", package(parts))
    with pytest.raises(Problem, match="ocr_disabled"):
        ingestion.extract("key", sample("key"), CaptureSettings(enabled=False))
