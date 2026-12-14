"""Two synthetic Visio pages with reused shape IDs in non-lexical order."""

from pathlib import Path
from xml.etree import ElementTree as ET
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

V = "http://schemas.microsoft.com/office/visio/2011/1/core"
REL = "http://schemas.microsoft.com/visio/2010/relationships/"
PACKAGE = "http://schemas.openxmlformats.org/package/2006/"
R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
W, H = 10, 3.5


def root(tag: str) -> ET.Element:
    return ET.Element(tag, {"xmlns": V, "xmlns:r": R, "xml:space": "preserve"})


def cells(parent: ET.Element, **values: object) -> None:
    for key, v in values.items():
        ET.SubElement(parent, "Cell", N=key, V=str(v))


def section(parent: ET.Element, key: str) -> ET.Element:
    return ET.SubElement(parent, "Section", N=key)


def shape(
    parent: ET.Element,
    number: int,
    label: str,
    x: float,
    y: float,
    width: float,
    height: float,
    background: str = "#ffffff",
    *,
    hidden: bool = False,
    layer: bool = False,
    stroke: str = "#aac1cf",
    size: float = 0.20,
) -> None:
    node = ET.SubElement(
        parent,
        "Shape",
        ID=str(number),
        Type="Shape",
        LineStyle="0",
        FillStyle="0",
        TextStyle="0",
    )
    cells(
        node,
        PinX=x,
        PinY=y,
        Width=width,
        Height=height,
        LocPinX=width / 2,
        LocPinY=height / 2,
        Angle=0,
        LineColor=stroke,
        LineWeight=0.013,
        LinePattern=1,
        FillForegnd=background,
        FillPattern=1,
    )
    if hidden:
        cells(node, HideText=1)
    if layer:
        cells(node, LayerMember="0")
    cells(node, Comment="SECRET 888")
    cells(
        ET.SubElement(section(node, "Character"), "Row", IX="0"),
        Font=0,
        Color="#193b4e",
        Size=size,
    )
    cells(ET.SubElement(section(node, "Paragraph"), "Row", IX="0"), HorzAlign=1)
    geometry = ET.SubElement(node, "Section", N="Geometry", IX="0")
    for i, (ax, ay) in enumerate([(0, 0), (1, 0), (1, 1), (0, 1), (0, 0)], 1):
        row = ET.SubElement(
            geometry, "Row", T="RelMoveTo" if i == 1 else "RelLineTo", IX=str(i)
        )
        cells(row, X=ax, Y=ay)
    if label:
        title = ET.SubElement(node, "Text")
        ET.SubElement(title, "cp", IX="0")
        ET.SubElement(title, "pp", IX="0").tail = label


def diagram(code: str, region: str, minutes: int) -> ET.Element:
    page = root("PageContents")
    shapes = ET.SubElement(page, "Shapes")
    shape(
        shapes,
        1,
        f"Atlas / Support · {code}",
        2.1,
        2.88,
        3.5,
        0.6,
        stroke="#ffffff",
        size=0.24,
    )
    shape(shapes, 2, "", 4.1, 1.52, 3, 0.025, "#668296", stroke="#668296")
    shape(shapes, 3, "Incident P1", 1.85, 1.52, 3, 1.18, "#edf3f7")
    shape(shapes, 4, "SECRET 999", 7.0, 1.52, 2, 0.5)
    shape(
        shapes,
        5,
        f"{region} · Support P1 sous {minutes} minutes.",
        7.0,
        1.52,
        5.25,
        1.18,
        "#e8f7f2",
        stroke="#62ab99",
    )
    shape(shapes, 6, "SECRET 777", 2.0, 0.44, 2.5, 0.5, hidden=True, stroke="#ffffff")
    shape(shapes, 7, "SECRET 666", 7.0, 0.44, 2.5, 0.5, layer=True, stroke="#ffffff")
    return page


def relation(items: list[tuple[str, str, str]]) -> ET.Element:
    parts = ET.Element("Relationships", xmlns=PACKAGE + "relationships")
    for key, kind, path in items:
        ET.SubElement(parts, "Relationship", Id=key, Type=REL + kind, Target=path)
    return parts


def generate() -> None:
    types = ET.Element("Types", xmlns=PACKAGE + "content-types")
    ET.SubElement(
        types,
        "Default",
        Extension="rels",
        ContentType="application/vnd.openxmlformats-package.relationships+xml",
    )
    ET.SubElement(types, "Default", Extension="xml", ContentType="application/xml")
    document = root("VisioDocument")
    ET.SubElement(
        document,
        "DocumentSettings",
        DefaultTextStyle="0",
        DefaultLineStyle="0",
        DefaultFillStyle="0",
    )
    ET.SubElement(ET.SubElement(document, "FaceNames"), "FaceName", NameU="Arial")
    ET.SubElement(
        ET.SubElement(document, "StyleSheets"),
        "StyleSheet",
        ID="0",
        NameU="No Style",
        Name="No Style",
    )
    pages = root("Pages")
    parts = {
        "[Content_Types].xml": types,
        "_rels/.rels": relation([("rId1", "document", "visio/document.xml")]),
        "visio/document.xml": document,
        "visio/_rels/document.xml.rels": relation(
            [("rId1", "pages", "pages/pages.xml")]
        ),
        "visio/pages/pages.xml": pages,
        "visio/pages/_rels/pages.xml.rels": relation(
            [("rId1", "page", "page1.xml"), ("rId2", "page", "page2.xml")]
        ),
        "visio/pages/page1.xml": diagram("FR", "France", 15),
        "visio/pages/page2.xml": diagram("BE", "Belgique", 45),
    }
    for path, kind in [
        ("document", "drawing.main"),
        ("pages/pages", "pages"),
        ("pages/page1", "page"),
        ("pages/page2", "page"),
    ]:
        ET.SubElement(
            types,
            "Override",
            PartName="/visio/" + path + ".xml",
            ContentType="application/vnd.ms-visio." + kind + "+xml",
        )
    for n, name in [(2, "Belgique"), (1, "France")]:
        page = ET.SubElement(pages, "Page", ID=str(n), NameU=name, Name=name)
        sheet = ET.SubElement(
            page, "PageSheet", LineStyle="0", FillStyle="0", TextStyle="0"
        )
        cells(sheet, PageWidth=W, PageHeight=H, PageScale=1, DrawingScale=1)
        cells(
            ET.SubElement(section(sheet, "Layer"), "Row", IX="0"),
            Name="Notes",
            Visible=0,
            Print=0,
        )
        ET.SubElement(page, "Rel", {"r:id": "rId" + str(n)})
    with ZipFile(Path("tests/data/support.vsdx"), "w") as out:
        for name, part in parts.items():
            raw = ET.tostring(part, encoding="utf-8", xml_declaration=True)
            ET.fromstring(raw)
            out.writestr(ZipInfo(name), raw, compress_type=ZIP_DEFLATED)


if __name__ == "__main__":
    generate()
