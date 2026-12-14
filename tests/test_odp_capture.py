"""Check the evidence pixels against the two exclusions in the rendered ODP."""

from io import BytesIO
from unittest.mock import patch
from zipfile import ZipFile

import pytest

from service import ingestion, office_images
from service.blocks import CaptureSettings
from service.errors import Problem
from service.packages import office_package
from tests.slide_capture import ODP_COVER, ODP_PICTURE, STYLES, odp
from tests.xlsb import package


@pytest.mark.parametrize(
    "data",
    [
        odp(ODP_PICTURE.replace("Pictures/", "https://example.org/")),
        odp(ODP_PICTURE.replace("Pictures/", "../Pictures/")),
        odp(ODP_PICTURE.replace("embed", "replace")),
        odp(ODP_PICTURE.replace("<draw:image", "<draw:image/><draw:image")),
        odp(
            ODP_PICTURE.replace(
                "<draw:frame", '<draw:frame draw:transform="rotate(0.7)"'
            )
        ),
        odp(cover=ODP_COVER.replace('z-index="20"', 'z-index="10"')),
        odp(styles=STYLES.replace("100%", "0%")),
        odp(styles=STYLES.replace("3.2cm", "5%")),
        odp(styles=STYLES.replace("3.2cm", "8cm")),
        odp(styles=STYLES.replace('name="Capture"', 'name="Unused"', 1)),
        odp(
            styles=STYLES.replace(
                'name="Capture"', 'name="Capture" style:parent-style-name="Capture"', 1
            )
        ),
        odp(ODP_PICTURE.replace("<draw:frame", '<draw:frame draw:corner-radius="1cm"')),
    ],
    ids=[
        "external",
        "traversal",
        "linked",
        "fallback",
        "rotation",
        "ambiguous-layer",
        "transparent",
        "relative-crop",
        "excess-crop",
        "missing-style",
        "cycle",
        "rounded",
    ],
)
def test_uncertain_drawing_cannot_enter_context(data: bytes) -> None:
    with pytest.raises(Problem, match="invalid_file"):
        ingestion.extract("odp", data)


def test_hidden_table_loses_its_image_fallback_before_ocr() -> None:
    with ZipFile(BytesIO(odp())) as source:
        parts = {k: source.read(k) for k in source.namelist()}
    data = parts["content.xml"]
    assert b"Pictures/TablePreview1.svm" in data
    parts["content.xml"] = data.replace(
        b"Pictures/TablePreview1.svm", b"Pictures/atlas.png"
    ).replace(b"<table:table>", b'<table:table draw:display="none">', 1)
    with patch("service.scans.scan") as ocr:
        page = office_images.read("odp", package(parts), 3, CaptureSettings(), 0)
        ocr.assert_not_called()
        assert "Belgique" not in str(page.chunks)
        assert "Pro France" in str(page.chunks)


def test_attachments_require_complete_recognition() -> None:
    with pytest.raises(Problem, match="ocr_disabled"):
        ingestion.extract("odp", odp(), CaptureSettings(enabled=False))


@pytest.mark.parametrize(
    "replacement",
    [
        'draw:display="none" svg:x="2cm"',
        'svg:x="30cm"',
        'draw:layer="private" svg:x="2cm"',
    ],
)
def test_hidden_image_cannot_trigger_a_read(replacement: str) -> None:
    layer = 'draw:layer="layout"'
    frame = ODP_PICTURE.replace(layer, "" if "private" in replacement else layer)
    frame = frame.replace('svg:x="2cm"', replacement).replace(
        "Pictures/", "https://example.org/"
    )
    with ZipFile(BytesIO(odp(frame))) as source:
        parts = {k: source.read(k) for k in source.namelist()}
    parts["styles.xml"] = parts["styles.xml"].replace(
        b"<draw:layer-set>",
        b'<draw:layer-set><draw:layer draw:name="private" draw:display="none"/>',
    )
    with patch("service.scans.scan") as ocr:
        page = office_images.read("odp", package(parts), 1, CaptureSettings(), 0)
        ocr.assert_not_called()
        assert [c.body for c in page.chunks] == ["Atlas"]


def test_reading_order_cannot_uncover_masked_pixels() -> None:
    pic = ODP_PICTURE.replace("<draw:frame ", '<draw:frame xml:id="pic" ')
    cover = ODP_COVER.replace("<draw:rect ", '<draw:rect xml:id="white" ')
    with ZipFile(BytesIO(odp(pic, cover=cover))) as source:
        parts = {k: source.read(k) for k in source.namelist()}
    content = (
        parts["content.xml"]
        .replace(
            b'draw:name="Atlas"', b'draw:name="Atlas" draw:nav-order="white pic title"'
        )
        .replace(b'draw:z-index="1"', b'xml:id="title" draw:z-index="1"')
    )
    parts["content.xml"] = content
    with office_package(package(parts)) as archive:
        scene = office_images.layout(archive, "odp", 1)
        assert scene.shapes[-1].content == "Atlas"
        image = scene.preview()
        assert image.size == (2600, 1462)
        ink = image.point(lambda x: 255 - x).getbbox()
        assert ink is not None
        assert 220 < ink[0] < 260 and 650 < ink[1] < 720
        assert ink[2] < 1100 and ink[3] < 800
        assert not office_images.layout(archive, "odp", 2).shapes
