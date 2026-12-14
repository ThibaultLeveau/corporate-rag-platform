"""Visible Draw.io cells, page-local references and bounded compressed pages."""

from base64 import b64encode
from io import BytesIO
from pathlib import Path
from xml.etree import ElementTree as ET
from zlib import compress

import pytest
from PIL import Image

from service import ingestion, review
from service.blocks import Region
from service.errors import Problem

DATA = Path(__file__).with_name("data")
DRAWING = (DATA / "support.drawio").read_bytes()
COMPACT = (DATA / "compact.drawio").read_bytes()


def test_encodings_and_reused_ids_keep_separate_pages() -> None:
    plain = ingestion.extract("drawio", DRAWING)
    assert plain == ingestion.extract("drawio", COMPACT)
    assert [c.body for c in plain] == [
        "Atlas / Support · BE",
        "P1",
        "Incident",
        "Belgique · Support P1 sous 45 minutes.",
        "Atlas / Support · FR",
        "P1",
        "Incident",
        "France · Support P1 sous 15 minutes.",
    ]
    assert "SECRET" not in str(plain)
    previews = []
    for i, c in enumerate(plain):
        region = c.region
        assert isinstance(region, Region) and region.diagram and c.page == i // 4 + 1
        assert region.shape == ("heading", "transfer", "triage", "response")[i % 4]
        if region.shape == "response":
            assert 0.48 < region.left < 0.57 and 0.85 < region.right < 0.96
            data = review.render("drawio", COMPACT, c.page, region)
            assert data == review.render("drawio", DRAWING, c.page, region)
            with Image.open(BytesIO(data)) as image:
                assert image.format == "PNG" and image.size == (900, 296)
            previews.append(data)
    assert previews[0] != previews[1]
    region = plain[-1].region
    assert region is not None
    with pytest.raises(Problem, match="preview_failed"):
        review.render("drawio", COMPACT, 3, region)


def changed(source: bytes, old: bytes, new: bytes) -> bytes:
    assert old in source
    return source.replace(old, new, 1)


def model(cells: str) -> bytes:
    return (
        '<mxGraphModel><root><mxCell id="0"/><mxCell parent="0" id="1"/>'
        + cells
        + "</root></mxGraphModel>"
    ).encode()


def vertex(parent: str = "1", attrs: str = "") -> str:
    return f'<mxCell id="a" parent="{parent}" value="Atlas" vertex="1" {attrs}><mxGeometry x="12" y="12" width="104" height="42" as="geometry"/></mxCell>'


def test_nested_group_coordinates_and_hidden_parent() -> None:
    group = '<mxCell id="g" vertex="1" parent="1" style="group;"><mxGeometry x="300" y="200" width="160" height="70" as="geometry"/></mxCell>'
    raw = model(group + vertex("g"))
    cell = ingestion.extract("drawio", raw)[0]
    assert cell.body == "Atlas" and cell.region and cell.region.shape == "a"
    assert 0.39 < cell.region.left < 0.43 and 0.19 < cell.region.top < 0.23
    for condition in [b'visible="0"', b'collapsed="1"', b'style="group;opacity=0;"']:
        hidden = changed(
            raw,
            b'style="group;"',
            condition + (b' style="group;"' if b"style" not in condition else b""),
        )
        with pytest.raises(Problem, match="no_text"):
            ingestion.extract("drawio", hidden)


@pytest.mark.parametrize(
    "old,new",
    [
        (b'id="fr"', b'id="be"'),
        (b'id="0"', b'id="1"'),
        (b'parent="1"', b'parent="missing"'),
        (b'parent="1"', b'parent="heading"'),
        (b'target="response"', b'target="missing"'),
        (b'background="#ffffff"', b'backgroundImage="https://invalid.example/"'),
        (b"fontSize=20", b"fontSize=20;image=https://invalid.example/a.png"),
        (b"rounded=1", b"shape=image"),
        (b"rounded=1", b"rounded=1;rotation=180"),
        (b"fontColor=#135e51", b"fontColor=#135e51;opacity=abc"),
        (b"tooltip=", b'link="data:action/json,abc" tooltip='),
        (b"tooltip=", b'placeholders="1" tooltip='),
        (b"&lt;b&gt;", b"&lt;b style='display:none'&gt;"),
        (b"&lt;b&gt;", b"&lt;a href='https://invalid.example'&gt;"),
        (b"&lt;b&gt;", b"&lt;script&gt;"),
        (b"</root>", b"<script/></root>"),
        (b'width="464"', b'width="NaN"'),
        (b"<mxfile ", b'<!DOCTYPE mxfile SYSTEM "file:///test"><mxfile '),
        (b"<mxfile ", b'<?xml-stylesheet href="file:///test"?><mxfile '),
    ],
)
def test_bad_structure_refuses_entire_drawing(old: bytes, new: bytes) -> None:
    with pytest.raises(Problem, match="invalid_file"):
        ingestion.extract("drawio", changed(DRAWING, old, new))


def wrapped(data: bytes) -> bytes:
    return b'<mxfile><diagram id="p">' + data + b"</diagram></mxfile>"


def encoded(data: bytes) -> bytes:
    return compress(data, wbits=-15)


def test_compression_limits_and_xml_fallback() -> None:
    plain = model(vertex())
    for bad in [
        b"??",
        b64encode(compress(plain)),
        b64encode(encoded(b"%ZZ")),
        b64encode(encoded(plain)[:-1]),
        b64encode(encoded(plain) + b"extra"),
    ]:
        with pytest.raises(Problem, match="invalid_file"):
            ingestion.extract("drawio", wrapped(bad))
    for raw in [
        wrapped(b64encode(encoded(b"X" * (8 * 1024**2 + 1)))),
        changed(DRAWING, b'pageWidth="900"', b'pageWidth="9999999"'),
        model(vertex() * 5000),
    ]:
        with pytest.raises(Problem, match="parser_limit"):
            ingestion.extract("drawio", raw)
    for xml in [DRAWING, COMPACT, plain]:
        with pytest.raises(Problem, match="invalid_file"):
            ingestion.extract("xml", xml)
        for fmt in ["xml", "dita"]:
            safe = b"<topic><title>Atlas" + xml + b"</title></topic>"
            assert [c.body for c in ingestion.extract(fmt, safe)] == ["Atlas"]


def test_wrapped_html_and_hidden_label_controls() -> None:
    graph = ET.fromstring(
        model(vertex(attrs='style="html=1;whiteSpace=wrap;fontSize=16;"'))
    )
    last = graph.find("root")
    assert last is not None
    label = last[-1]
    label.set("value", "<b>Atlas</b><br>15 min")
    [c] = ingestion.extract("drawio", ET.tostring(graph))
    assert "Atlas" in c.body and "15 min" in c.body
    for style in ["noLabel=1;", "textOpacity=0;", "opacity=0;", "fontColor=none;"]:
        label.set("style", "html=1;" + style)
        with pytest.raises(Problem, match="no_text"):
            ingestion.extract("drawio", ET.tostring(graph))
