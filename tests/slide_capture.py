"""Embed a cropped screenshot in a real three-slide synthetic presentation."""

from pathlib import Path
from zipfile import ZipFile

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


def deck(shape: str = PICTURE, *, link: str = LINK, data: bytes | None = None) -> bytes:
    with ZipFile(Path(__file__).with_name("data") / "atlas.pptx") as archive:
        parts = {k: archive.read(k) for k in archive.namelist()}
    types = "[Content_Types].xml"
    if b'Extension="png"' not in parts[types]:
        parts[types] = parts[types].replace(
            b"</Types>", b'<Default Extension="png" ContentType="image/png"/></Types>'
        )
    bitmap = Image.new("L", (1400, 640), 255)
    pen = ImageDraw.Draw(bitmap)
    for position, line in [
        ((40, 70), "SECRET 999"),
        ((40, 386), "P1 sous 15 minutes"),
        ((875, 386), "SECRET 777"),
    ]:
        pen.text(position, line, font=ImageFont.load_default(size=55), fill=0)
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
