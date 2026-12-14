"""Static RTF destinations, visibility, structure and inline raster limits."""

import pytest

from service import ingestion
from service.blocks import CaptureSettings, Cell, Section
from service.errors import Problem
from tests.slide_capture import sample
from tests.test_slide_capture import recognized


def rtf(raw: bytes) -> bytes:
    return rb"{\rtf1\ansi " + raw + b"}"


@pytest.mark.parametrize(
    "private",
    [
        rb"{\stylesheet{\*\cs11\v Hidden;}{\*\cs12\sbasedon11 More;}}{\cs12 MASKED}",
        rb"{\stylesheet{\s4\v Hidden;}}{\s4\plain MASKED\par}",
        rb"{\webhidden MASKED}",
        rb"{\deleted{\plain MASKED}}",
        rb"{\v{\b MASKED}}",
        rb"{\annotation MASKED}",
        rb"{\*\private {\footnote MASKED}}",
        rb"{\field{\*\fldinst INCLUDETEXT MASKED}{\fldrslt MASKED}}",
        rb"{\object{\*\objdata MASKED}{\result MASKED}}",
        rb"{\footer MASKED}",
        rb"{\v\chftn{\footnote\pard\plain MASKED}}",
        rb"{\*\custom {\pict\pngblip MASKED}}",
    ],
)
def test_hidden_content(private: bytes) -> None:
    assert [p.body for p in ingestion.extract("rtf", rtf(private + rb"Visible"))] == [
        "Visible"
    ]


def test_style_outline_note_and_fallback() -> None:
    data = rtf(
        rb"{\stylesheet{\s1\outlinelevel0 Part;}{\s2\sbasedon1 Area;}}"
        rb"\pard\s2 Atlas\par\pard\plain P1 \u233\'e9tape 1\chftn"
        rb"{\footnote\chftn R\u233?f. 45}\par"
    )
    chunks = ingestion.extract("rtf", data)
    assert [p.body for p in chunks] == ["Atlas", "P1 étape 1", "Réf. 45"]
    assert isinstance(chunks[2].location, Section)
    assert chunks[2].location.role == "footnote" and chunks[2].location.path == [
        "Atlas"
    ]


@pytest.mark.parametrize(
    "invalid",
    [
        rb"{\stylesheet{\s1\sbasedon2 A;}{\s2\sbasedon1 B;}}\s1 Cycle",
        rb"\trowd\cellx30\cellx20 A\cell B\cell\row",
        rb"\trowd\cellx30 A\cell B\cell\row",
        rb"\trowd\cellx30 A\cell",
        rb"\trowd\cellx30 A\cell\nestrow",
        rb"{\pict\pngblip 0000}",
        rb"{\pict\pngblip\picwgoal10\piccropl20 01}",
        rb"{\pict\jpegblip\piccropl1\piccropl2 01}",
        rb"{\shp{\*\shpinst{\pict\pngblip 01}}}",
        rb"{\pict\pngblip\picw100\pich200\bin1 X00}",
        rb"\u999999999?",
        rb"\ansicpg9000 Unavailable",
    ],
)
def test_invalid_structure(invalid: bytes) -> None:
    with pytest.raises(Problem, match="invalid_file"):
        ingestion.extract("rtf", rtf(rb"Visible " + invalid))


def test_binary_and_compatibility_copy() -> None:
    data = sample("rtf")
    marker = rb"\piccropr3200 "
    before, rest = data.split(marker)
    payload, after = rest.split(b"}", 1)
    binary = bytes.fromhex(payload.decode())
    raw = (
        before.replace(rb"{\pict", rb"{\*\shppict{\pict")
        + marker
        + rb"\bin"
        + str(len(binary)).encode()
        + b" "
        + binary
        + rb"}}{\nonshppict{\pict\pngblip 00}}"
        + after
    )
    result = recognized(raw, 2, CaptureSettings(), fmt="rtf")
    assert result.total == 3 and result.chunks[0].body == "P1 sous 15 minutes"


def test_cell_grid_has_explicit_boundaries() -> None:
    row = rb"\trowd\cellx45\cellx82 Offer\cell Price\cell\row"
    values = rb"\trowd\cellx54\cellx82 Pro\cell 149 EUR\cell\row"
    with pytest.raises(Problem, match="invalid_file"):
        ingestion.extract("rtf", rtf(row + values))
    tables = ingestion.extract("rtf", rtf(row + rb"\par" + values))
    assert [c.location.table for c in tables if isinstance(c.location, Cell)] == [
        "1",
        "1",
        "2",
        "2",
    ]
    assert "Price" not in tables[-1].body
