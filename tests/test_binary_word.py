"""Word binary fixtures, active references and excluded character properties."""

from io import BytesIO
from struct import pack

import olefile  # type: ignore[import-untyped]
import pytest

from service import ingestion
from service.blocks import CaptureSettings
from service.errors import Problem
from tests.publications import msg
from tests.slide_capture import sample
from tests.test_slide_capture import recognized
from tests.test_word_sources import document


def updated(data: bytes, stream: str, start: int, content: bytes) -> bytes:
    file = BytesIO(data)
    with olefile.OleFileIO(file, write_mode=True) as storage:
        previous = storage.openstream(stream).read()
        assert previous[start : start + len(content)] != content and start + len(
            content
        ) <= len(previous)
        storage.write_stream(
            stream, previous[:start] + content + previous[start + len(content) :]
        )
    return file.getvalue()


def change(data: bytes, stream: str, old: bytes, new: bytes) -> bytes:
    with olefile.OleFileIO(BytesIO(data)) as archive:
        content = archive.openstream(stream).read()
    assert len(old) == len(new)
    return updated(data, stream, content.index(old), new)


def test_refuse_wrong_type_and_encrypted() -> None:
    for data in (document("doc")[:1024], msg(), document("docx"), sample("ppt")):
        with pytest.raises(Problem, match="invalid_file"):
            ingestion.extract("doc", data)
    for flags in [0x13F0, 0x92F0]:
        with pytest.raises(Problem, match="encrypted"):
            ingestion.extract(
                "doc", updated(document("doc"), "WordDocument", 10, pack("<H", flags))
            )


@pytest.mark.parametrize("prop", [0x0800, 0x0811, 0x0802, 0x0818, 0x2A90])
def test_hidden_or_deleted_style(prop: int) -> None:
    text = change(
        document("doc"), "1Table", b"\x03\0\x3c\x08\x01", pack("<HHB", 3, prop, 1)
    )
    result = ingestion.extract("doc", text)
    assert len(result) == 14 and "MASKED" not in str(result)


def test_skip_bytes_beyond_active_text() -> None:
    data = updated(
        document("doc"), "WordDocument", 1100, "RETIRED 799".encode("utf-16le")
    )
    # Bytes outside the active piece and FKP structures do not become evidence.
    assert "RETIRED" not in str(ingestion.extract("doc", data))


@pytest.mark.parametrize(
    "offset,value",
    [
        (0, b"\0\0"),
        (32, b"\0\0"),
        (62, b"\0\0"),
        (76, pack("<I", 0x7FFFFFFF)),
        (154 + 33 * 8, pack("<I", 0x7FFFFFFF)),
        (154 + 13 * 8 + 4, pack("<I", 0)),
        (2560 + 511, b"\x00"),
        (2572, pack("<I", 2255)),
        (3072 + 511, b"\xff"),
    ],
)
def test_corrupt_fib_and_page_tables(offset: int, value: bytes) -> None:
    with pytest.raises(Problem, match="invalid_file|parser_limit"):
        ingestion.extract(
            "doc", updated(document("doc"), "WordDocument", offset, value)
        )


def test_refuse_inconsistent_picture_anchor_and_record() -> None:
    for file in (
        change(sample("doc"), "1Table", pack("<II", 32, 62), pack("<II", 33, 62)),
        change(sample("doc"), "1Table", pack("<HI", 0x4104, 1), pack("<HI", 0x4104, 2)),
        change(
            sample("doc"),
            "1Table",
            pack("<HI", 0x100, 32768),
            pack("<HI", 0x100, 65536),
        ),
        change(sample("doc"), "WordDocument", b"\x89PNG", b"\x89BAD"),
    ):
        with pytest.raises(Problem, match="invalid_file"):
            ingestion.extract("doc", file)


def test_note_and_table_mappings_must_be_exact() -> None:
    for file in (
        change(
            document("doc"),
            "1Table",
            pack("<IIH", 101, 255, 1),
            pack("<IIH", 102, 255, 1),
        ),
        change(
            document("doc"),
            "WordDocument",
            bytes.fromhex("08d63000020000d212a625"),
            bytes.fromhex("08d63000020000d2120000"),
        ),
    ):
        with pytest.raises(Problem, match="invalid_file"):
            ingestion.extract("doc", file)


def test_require_a_matching_shape_field_sequence() -> None:
    raw = sample("doc")
    # Keep FSPA, OfficeArt and picture records. Remove the bounding field
    # characters or corrupt the field type and the command independently.
    for file in (
        updated(
            updated(
                updated(raw, "WordDocument", 2094, b"  "), "WordDocument", 2110, b"  "
            ),
            "WordDocument",
            2116,
            b"  ",
        ),
        change(
            raw, "1Table", bytes.fromhex("935f14ff1580"), bytes.fromhex("935f15ff1580")
        ),
        change(
            raw,
            "WordDocument",
            " SHAPE ".encode("utf-16le"),
            " OTHER ".encode("utf-16le"),
        ),
    ):
        with pytest.raises(Problem, match="invalid_file"):
            ingestion.extract("doc", file, CaptureSettings(enabled=False))


def test_attachment_cannot_publish_the_heading_without_the_image() -> None:
    with pytest.raises(Problem, match="ocr_disabled"):
        ingestion.extract("doc", sample("doc"), CaptureSettings(enabled=False))


def test_inline_picf_header_and_crop() -> None:
    from pathlib import Path

    data = Path(__file__).with_name("data").joinpath("inline.doc").read_bytes()
    result = recognized(data, 2, CaptureSettings(), fmt="doc")
    assert result.chunks[0].body == "P1 sous 15 minutes" and result.total == 3
    with pytest.raises(Problem, match="invalid_file"):
        ingestion.extract("doc", updated(data, "Data", 4, pack("<H", 40)))
