"""An authorized visible Visio shape must keep its page-local identity."""

from io import BytesIO
from pathlib import Path
from xml.etree import ElementTree as ET
from zipfile import ZipFile

import pytest
from PIL import Image

from service import ingestion, review
from service.errors import Problem
from tests.xlsb import package

SOURCE = Path(__file__).with_name("data").joinpath("support.vsdx").read_bytes()
PAGE = "visio/pages/page1.xml"
PAGES = "visio/pages/pages.xml"
LINKS = "visio/pages/_rels/pages.xml.rels"
DOC = "visio/document.xml"
NS = "{http://schemas.microsoft.com/office/visio/2011/1/core}"


def parts() -> dict[str, bytes]:
    with ZipFile(BytesIO(SOURCE)) as archive:
        return {name: archive.read(name) for name in archive.namelist()}


def alter(path: str, old: bytes, new: bytes) -> bytes:
    data = parts()
    assert old in data[path]
    data[path] = data[path].replace(old, new, 1)
    return package(data)


def test_current_tabs_and_hidden_layers() -> None:
    data = parts()
    data["visio/pages/unused.xml"] = data[PAGE].replace(b"France", b"SECRET")
    pages = ingestion.extract("vsdx", package(data))
    assert [(c.page, c.body) for c in pages] == [
        (1, "Atlas / Support · BE"),
        (1, "Incident P1"),
        (1, "Belgique · Support P1 sous 45 minutes."),
        (2, "Atlas / Support · FR"),
        (2, "Incident P1"),
        (2, "France · Support P1 sous 15 minutes."),
    ]
    assert "SECRET" not in str(pages)
    previews = []
    for i, c in enumerate(pages):
        region = c.region
        assert region and region.diagram and region.shape == ("1", "3", "5")[i % 3]
        if region.shape == "5":
            assert 0.47 < region.left < 0.56 and 0.83 < region.right < 0.93
            assert 0.49 < region.top < region.bottom < 0.63
            png = review.render("vsdx", SOURCE, c.page, region)
            with Image.open(BytesIO(png)) as image:
                assert image.size == (960, 336) and image.format == "PNG"
                assert image.convert("RGB").getpixel((669, 294)) == (255, 255, 255)
            previews.append(png)
    assert previews[0] != previews[1]
    region = pages[2].region
    assert region is not None
    with pytest.raises(Problem, match="preview_failed"):
        review.render("vsdx", SOURCE, 3, region)


@pytest.mark.parametrize(
    "path,old,new",
    [
        ("[Content_Types].xml", b"drawing.main", b"drawing.macroEnabled.main"),
        ("[Content_Types].xml", b"visio.page+xml", b"visio.pages+xml"),
        ("_rels/.rels", b"relationships/document", b"relationships/other"),
        (
            "visio/_rels/document.xml.rels",
            b"pages/pages.xml",
            b"https://example.org/pages.xml",
        ),
        (LINKS, b'Target="page2.xml"', b'TargetMode="External" Target="page2.xml"'),
        (LINKS, b'Target="page1.xml"', b'Target="../untrusted/page1.xml"'),
        (LINKS, b"rId1", b"rId2"),
        (LINKS, b"page2.xml", b"page1.xml"),
        (PAGES, b"rId1", b"rId2"),
        (PAGES, b'<Page ID="1"', b'<Page ID="2"'),
        (PAGE, b'<Shape ID="3"', b'<Shape ID="1"'),
        (PAGE, b'N="LayerMember" V="0"', b'N="LayerMember" V="4"'),
        (PAGE, b'<Shape ID="3"', b'<Shape Master="4" ID="3"'),
        (PAGE, b'N="Angle" V="0"', b'N="Angle" V="0.5"'),
        (PAGE, b'N="Width" V="3.5"', b'N="Width" V="NaN"'),
        (PAGE, b'N="Width" V="3.5"', b'N="Width" F="1+2"'),
        (PAGE, b"<Text>", b'<Text><fld IX="0"/>'),
        (PAGE, b"<Text>", b"<Text><script/>"),
        (PAGE, b'N="Character"', b'N="Action"'),
        (PAGE, b'T="RelLineTo"', b'T="NURBSTo"'),
        (
            DOC,
            b"<VisioDocument ",
            b'<!DOCTYPE VisioDocument SYSTEM "file:///test"><VisioDocument ',
        ),
    ],
)
def test_bad_reference_or_unverified_geometry(
    path: str, old: bytes, new: bytes
) -> None:
    with pytest.raises(Problem, match="invalid_file"):
        ingestion.extract("vsdx", alter(path, old, new))


def test_cached_values_never_evaluate_instructions_and_limits() -> None:
    data = alter(PAGE, b'N="Width" V="3.5"', b'N="Width" V="3.5" F="SECRET"')
    assert ingestion.extract("vsdx", data) == ingestion.extract("vsdx", SOURCE)
    for filename in [
        "visio/vbaProject.bin",
        "visio/activeX/control.xml",
        "visio/embeddings/object.bin",
    ]:
        with pytest.raises(Problem, match="invalid_file"):
            ingestion.extract("vsdx", package({**parts(), filename: b"SECRET"}))
    with pytest.raises(Problem, match="parser_limit"):
        ingestion.extract(
            "vsdx", alter(PAGES, b'N="PageWidth" V="10"', b'N="PageWidth" V="999"')
        )


def test_background_pages_styles_and_overlays() -> None:
    data = parts()
    data[PAGES] = data[PAGES].replace(b'<Page ID="2"', b'<Page Background="1" ID="2"')
    xml = ET.fromstring(data[PAGE])
    shapes = xml.find(NS + "Shapes")
    assert shapes is not None
    # Inherited HideText must not remove the foreground geometry that
    # obscures a private number on the shape below.
    data[DOC] = data[DOC].replace(
        b"</StyleSheets>",
        b'<StyleSheet ID="1" TextStyle="0"><Cell N="HideText" V="1"/></StyleSheet></StyleSheets>',
    )
    shapes[4].set("TextStyle", "1")
    data[PAGE] = ET.tostring(xml)
    published = ingestion.extract("vsdx", package(data))
    assert [(c.page, c.body) for c in published] == [
        (2, "Atlas / Support · FR"),
        (2, "Incident P1"),
    ]
    data[DOC] = data[DOC].replace(b'TextStyle="0"><Cell', b'TextStyle="1"><Cell')
    with pytest.raises(Problem, match="invalid_file"):
        ingestion.extract("vsdx", package(data))


def stencil() -> dict[str, bytes]:
    data = parts()
    cells = ET.fromstring(data[PAGE])
    shapes = cells.find(NS + "Shapes")
    assert shapes is not None
    original = shapes[4]
    # The current instance overrides the master's label and position.
    instance = ET.Element(NS + "Shape", ID="5", Type="Shape", Master="1")
    for child in list(original):
        if child.get("N") in {"PinX", "PinY"} or child.tag == NS + "Text":
            instance.append(child)
            original.remove(child)
    original.set("ID", "15")
    ET.SubElement(original, NS + "Text").text = "SECRET 555"
    shapes[4] = instance
    data[PAGE] = ET.tostring(cells)
    stencils = ET.Element(NS + "MasterContents")
    ET.SubElement(stencils, NS + "Shapes").append(original)
    data["visio/masters/master1.xml"] = ET.tostring(stencils)
    data["visio/masters/masters.xml"] = (
        b'<Masters xmlns="http://schemas.microsoft.com/office/visio/2011/1/core" '
        b'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
        b'<Master ID="1"><Rel r:id="rId1"/></Master></Masters>'
    )
    master = b'<Relationship Id="rId1" Type="http://schemas.microsoft.com/visio/2010/relationships/master" Target="master1.xml"/>'
    link = (
        b'<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        + master
        + b"</Relationships>"
    )
    data["visio/masters/_rels/masters.xml.rels"] = link
    data["visio/pages/_rels/page1.xml.rels"] = link.replace(
        b"master1.xml", b"../masters/master1.xml"
    )
    rels = "visio/_rels/document.xml.rels"
    data[rels] = data[rels].replace(
        b"</Relationships>",
        master.replace(b"rId1", b"rId2")
        .replace(b'/master"', b'/masters"')
        .replace(b"master1.xml", b"masters/masters.xml")
        + b"</Relationships>",
    )
    types = "[Content_Types].xml"
    data[types] = data[types].replace(
        b"</Types>",
        b'<Override PartName="/visio/masters/master1.xml" ContentType="application/vnd.ms-visio.master+xml"/><Override PartName="/visio/masters/masters.xml" ContentType="application/vnd.ms-visio.masters+xml"/></Types>',
    )
    return data


def test_only_active_stencil_and_instance_may_supply_a_label() -> None:
    data = stencil()
    assert ingestion.extract("vsdx", package(data)) == ingestion.extract("vsdx", SOURCE)
    del data["visio/pages/_rels/page1.xml.rels"]
    with pytest.raises(Problem, match="invalid_file"):
        ingestion.extract("vsdx", package(data))


def test_unresolved_inheritance_and_missing_visibility_never_expose_private_labels() -> (
    None
):
    for old, new in [
        (b'N="HideText" V="1"', b'N="HideText" F="Inh" V="1"'),
        (b'N="LayerMember" V="0"', b'N="LayerMember" F="Inh" V="0"'),
        (b'N="LayerMember" V="0"', b'N="LayerMember" F="UNKNOWN"'),
    ]:
        try:
            result = ingestion.extract("vsdx", alter(PAGE, old, new))
        except Problem as exc:
            assert str(exc) == "invalid_file"
        else:
            assert "SECRET" not in str(result)


def test_document_default_and_zero_style_inherit_hidden_text() -> None:
    data = parts()
    data[DOC] = (
        data[DOC]
        .replace(b'DefaultTextStyle="0"', b'DefaultTextStyle="2"')
        .replace(
            b"</StyleSheets>",
            b'<StyleSheet ID="2"><Cell N="HideText" V="1"/></StyleSheet></StyleSheets>',
        )
    )
    data[PAGE] = data[PAGE].replace(b' TextStyle="0"', b"")
    data[PAGES] = data[PAGES].replace(b' TextStyle="0"', b"")
    assert {c.page for c in ingestion.extract("vsdx", package(data))} == {1}


def test_mixed_shapes_and_groups_retain_only_visible_children() -> None:
    data = parts()
    xml = ET.fromstring(data[PAGE])
    shapes = xml.find(NS + "Shapes")
    assert shapes is not None
    header = shapes[0]
    group = ET.Element(NS + "Shape", ID="22", Type="Group")
    for prop, value in {
        "PinX": "5",
        "PinY": "1.75",
        "Width": "10",
        "Height": "3.5",
    }.items():
        ET.SubElement(group, NS + "Cell", N=prop, V=value)
    ET.SubElement(group, NS + "Shapes").append(header)
    shapes[0] = group
    data[PAGE] = ET.tostring(xml)
    assert ingestion.extract("vsdx", package(data)) == ingestion.extract("vsdx", SOURCE)
    ET.SubElement(group, NS + "Cell", N="LayerMember", V="0")
    data[PAGE] = ET.tostring(xml)
    assert "Support · FR" not in str(ingestion.extract("vsdx", package(data)))
