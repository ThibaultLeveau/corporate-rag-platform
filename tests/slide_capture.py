"""Embed a cropped screenshot in a real three-slide synthetic presentation."""

from io import BytesIO
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZIP_STORED, ZipFile, ZipInfo

from PIL import Image, ImageDraw, ImageFont

from tests.ocr_checks import encode
from tests.xlsb import package

PICTURE = """<p:pic><p:nvPicPr><p:cNvPr id="51" name="Capture" descr="SECRET 888"/>
<p:cNvPicPr/><p:nvPr/></p:nvPicPr><p:blipFill><a:blip r:embed="rId50"/>
<a:srcRect t="50000"/><a:stretch><a:fillRect/></a:stretch></p:blipFill>
<p:spPr><a:xfrm><a:off x="720000" y="2180000"/><a:ext cx="8400000" cy="1920000"/></a:xfrm>
<a:prstGeom prst="rect"><a:avLst/></a:prstGeom></p:spPr></p:pic>"""
COVER = """<p:sp><p:nvSpPr><p:cNvPr id="52" name="Cover"/><p:cNvSpPr/><p:nvPr/></p:nvSpPr>
<p:spPr><a:xfrm><a:off x="5520000" y="2180000"/><a:ext cx="3600000" cy="1920000"/></a:xfrm>
<a:prstGeom prst="rect"><a:avLst/></a:prstGeom><a:solidFill><a:srgbClr val="FFFFFF"/></a:solidFill></p:spPr></p:sp>"""
LINK = """<Relationship Id="rId50" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/image" Target="../media/evidence.png"/>"""


def screenshot() -> Image.Image:
    bitmap = Image.new("L", (1400, 640), 255)
    pen = ImageDraw.Draw(bitmap)
    for position, line in [
        ((40, 70), "SECRET 999"),
        ((40, 386), "P1 sous 15 minutes"),
        ((875, 386), "SECRET 777"),
    ]:
        pen.text(position, line, font=ImageFont.load_default(size=55), fill=0)
    return bitmap


def deck(shape: str = PICTURE, *, link: str = LINK, data: bytes | None = None) -> bytes:
    with ZipFile(Path(__file__).with_name("data") / "atlas.pptx") as archive:
        parts = {k: archive.read(k) for k in archive.namelist()}
    types = "[Content_Types].xml"
    if b'Extension="png"' not in parts[types]:
        parts[types] = parts[types].replace(
            b"</Types>", b'<Default Extension="png" ContentType="image/png"/></Types>'
        )
    bitmap = screenshot()
    parts["ppt/media/evidence.png"] = (
        data if data is not None else encode(bitmap, "PNG")
    )
    parts["ppt/media/orphan.png"] = encode(bitmap, "PNG")
    for n in (1, 2):
        slide = f"ppt/slides/slide{n}.xml"
        rels = f"ppt/slides/_rels/slide{n}.xml.rels"
        parts[slide] = parts[slide].replace(
            b"</p:spTree>", (shape + COVER + "</p:spTree>").encode()
        )
        parts[rels] = parts[rels].replace(
            b"</Relationships>", (link + "</Relationships>").encode()
        )
    return package(parts)


ODP_PICTURE = """<draw:frame draw:style-name="VisiblePicture" draw:layer="layout"
    draw:z-index="10" svg:x="2cm" svg:y="6cm" svg:width="23.3cm" svg:height="5.3cm">
<draw:image xlink:href="Pictures/atlas.png" xlink:type="simple" xlink:show="embed" xlink:actuate="onLoad"/>
<svg:desc>SECRET 888</svg:desc></draw:frame>"""
ODP_COVER = """<draw:rect draw:style-name="Cover" draw:layer="layout" draw:z-index="20" svg:x="15.3cm"
    svg:y="6cm" svg:width="10cm" svg:height="5.3cm"/>"""
STYLES = """<style:style style:name="Capture" style:family="graphic"><style:graphic-properties
draw:opacity="100%"/></style:style>
<style:style style:name="VisiblePicture" style:family="graphic" style:parent-style-name="Capture">
<style:graphic-properties fo:clip="rect(3.2cm, 0cm, 0cm, 0cm)"/></style:style>
<style:style style:name="Cover" style:family="graphic"><style:graphic-properties
draw:fill="solid" draw:fill-color="#FFFFFF" draw:stroke="none"/></style:style>"""


def odp(
    shape: str = ODP_PICTURE, *, cover: str = ODP_COVER, styles: str = STYLES
) -> bytes:
    with ZipFile(Path(__file__).with_name("data") / "atlas.odp") as archive:
        parts = {k: archive.read(k) for k in archive.namelist()}
    page = parts["content.xml"].decode()
    # A parent graphic style must be a named style, not another automatic style.
    base, _, rest = styles.partition("</style:style>")
    parts["styles.xml"] = parts["styles.xml"].replace(
        b"</office:styles>", (base + "</style:style></office:styles>").encode()
    )
    page = page.replace(
        "</office:automatic-styles>", rest + "</office:automatic-styles>"
    )
    page = page.replace(
        '<draw:frame draw:style-name="gr1"',
        '<draw:frame draw:z-index="1" draw:style-name="gr1"',
        1,
    )
    # Store the cover first. The rendering order must come from z-index.
    page = page.replace("<presentation:notes", cover + shape + "<presentation:notes", 2)
    parts["content.xml"] = page.encode()
    filename = "META-INF/manifest.xml"
    parts[filename] = parts[filename].replace(
        b"</manifest:manifest>",
        b'<manifest:file-entry manifest:full-path="Pictures/atlas.png" manifest:media-type="image/png"/></manifest:manifest>',
    )
    image = BytesIO()
    screenshot().save(image, format="PNG", dpi=(254, 254))
    parts["Pictures/atlas.png"] = image.getvalue()
    output = BytesIO()
    with ZipFile(output, "w") as out:
        for name, value in parts.items():
            out.writestr(
                ZipInfo(name),
                value,
                compress_type=ZIP_STORED if name == "mimetype" else ZIP_DEFLATED,
            )
    return output.getvalue()


def sample(fmt: str) -> bytes:
    if fmt == "pptx":
        return deck()
    if fmt == "odp":
        return odp()
    if fmt in ("ppt", "key", "docx", "odt", "rtf", "doc", "pages"):
        return (Path(__file__).with_name("data") / f"capture.{fmt}").read_bytes()
    raise ValueError(fmt)
