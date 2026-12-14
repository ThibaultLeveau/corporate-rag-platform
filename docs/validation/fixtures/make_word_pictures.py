"""Make two documents with the same cropped inline screenshot and a text alternative."""

from base64 import b64encode
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory

from docs.validation.fixtures.make_word import generate, source
from tests.slide_capture import screenshot


def illustrated() -> str:
    image = BytesIO()
    screenshot().save(image, format="PNG", dpi=(254, 254))
    raw = b64encode(image.getvalue()).decode()
    text = source().replace(
        "<office:document ",
        """<office:document
       xmlns:draw="urn:oasis:names:tc:opendocument:xmlns:drawing:1.0"
       xmlns:svg="urn:oasis:names:tc:opendocument:xmlns:svg-compatible:1.0" """,
    )
    text = text.replace(
        "</office:styles>",
        """</office:styles>
    <office:automatic-styles>
    <style:style style:name="Cut" style:family="graphic">
    <style:graphic-properties fo:clip="rect(3.2cm, 5.6cm, 0cm, 0cm)"/>
    </style:style></office:automatic-styles>""",
    )
    start = text.index("<text:h ")
    end = text.index("</office:text>")
    return (
        text[:start]
        + f"""<text:h text:style-name="Part" text:outline-level="1">Support Atlas</text:h>
    <text:p>Escalade</text:p>
    <text:p><draw:frame draw:name="Atlas" draw:style-name="Cut" text:anchor-type="as-char" svg:width="8.4cm" svg:height="3.2cm">
    <draw:image draw:mime-type="image/png"><office:binary-data>{raw}</office:binary-data></draw:image>
    <svg:desc>SECRET 888</svg:desc></draw:frame></text:p>
    <text:p>Contacter la permanence.</text:p>"""
        + text[end:]
    )


if __name__ == "__main__":
    with TemporaryDirectory() as tmp:
        base = Path(tmp)
        (base / "capture.fodt").write_text(illustrated(), encoding="utf-8")
        for fmt in ("odt", "docx"):
            generate(base, fmt, "capture")
