# /// script
# requires-python = ">=3.12,<3.13"
# dependencies = ["reportlab==4.4.9", "pypdf==7.3.1", "pillow==13.0.0", "pypdfium2==5.15.2"]
# ///
"""Build a synthetic, two-column PDF/A-2b reference with printed page labels."""

from io import BytesIO
from pathlib import Path
from struct import pack

import reportlab
from PIL import ImageCms
from pypdf import PdfReader, PdfWriter
from pypdf.constants import PageLabelStyle
from pypdf.generic import (
    ArrayObject,
    DecodedStreamObject,
    DictionaryObject,
    NameObject,
    NumberObject,
    TextStringObject,
)
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas

FONTS = Path(reportlab.__file__).parent / "fonts"
XMP = """<?xpacket begin="\ufeff" id="W5M0MpCehiHzreSzNTczkc9d"?>
<x:xmpmeta xmlns:x="adobe:ns:meta/">
 <rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#">
  <rdf:Description rdf:about="" xmlns:pdfaid="http://www.aiim.org/pdfa/ns/id/">
   <pdfaid:part>2</pdfaid:part>
   <pdfaid:conformance>B</pdfaid:conformance>
  </rdf:Description>
 </rdf:RDF>
</x:xmpmeta>
<?xpacket end="w"?>"""


def procedures() -> BytesIO:
    for name, font in (("Regular", "Vera.ttf"), ("Bold", "VeraBd.ttf")):
        pdfmetrics.registerFont(TTFont(name, str(FONTS / font)))
    stream = BytesIO()
    canvas = Canvas(
        stream,
        pagesize=(600, 440),
        pdfVersion=(1, 7),
        invariant=1,
        initialFontName="Regular",
    )

    def line(x: int, y: int, value: str, size: int = 12, *, bold: bool = False) -> None:
        canvas.setFont("Bold" if bold else "Regular", size)
        canvas.setFillColorRGB(0.06, 0.18, 0.29)
        canvas.drawString(x, y, value)

    def rule(y: int) -> None:
        canvas.setStrokeColorRGB(0.45, 0.63, 0.70)
        canvas.line(36, y, 564, y)

    line(36, 383, "ATLAS    /    EXPLOITATION", 11, bold=True)
    rule(363)
    line(36, 254, "Guide des astreintes", 30, bold=True)
    line(36, 215, "Équipes de permanence en Europe", 15)
    rule(68)
    line(36, 37, "Exercice interne", 10)
    line(558, 37, "i", 10)
    canvas.showPage()
    line(36, 383, "Permanence des équipes régionales", 22, bold=True)
    rule(362)
    # Interleave the drawing commands by row as in a desktop-published handout.
    for y, left, right, size, bold in (
        (315, "Belgique", "France", 16, True),
        (290, "Support P1 sous 45 minutes.", "Support P1 sous 15 minutes.", 12, False),
        (270, "Référence INC-0472", "Référence INC-0427", 12, False),
        (215, "Relais à Bruxelles", "Relais à Lyon", 13, True),
        (
            194,
            "Joindre le responsable belge.",
            "Joindre le responsable français.",
            12,
            False,
        ),
        (174, "Consigner chaque relance.", "Transmettre le compte rendu.", 12, False),
    ):
        line(36, y, left, size, bold=bold)
        line(322, y, right, size, bold=bold)
    rule(115)
    line(36, 88, "En cas de doute, consulter le registre des interventions.", 11)
    line(540, 37, "A-12", 10)
    canvas.showPage()
    canvas.save()
    return stream


def build() -> None:
    writer = PdfWriter(clone_from=PdfReader(procedures()))
    writer.pdf_header = "%PDF-1.7"
    writer.set_page_label(0, 0, style=PageLabelStyle.LOWERCASE_ROMAN)
    writer.set_page_label(1, 1, style=PageLabelStyle.DECIMAL, prefix="A-", start=12)
    writer.metadata = None
    catalog = writer.root_object
    meta = DecodedStreamObject()
    meta.update(
        {
            NameObject("/Type"): NameObject("/Metadata"),
            NameObject("/Subtype"): NameObject("/XML"),
        }
    )
    meta.set_data(XMP.encode())
    catalog[NameObject("/Metadata")] = writer._add_object(meta)
    srgb = bytearray(ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes())
    # ICC creation time is the only changing part of the generated profile.
    srgb[24:36] = pack(">6H", 2024, 1, 1, 0, 0, 0)
    profile = DecodedStreamObject()
    profile[NameObject("/N")] = NumberObject(3)
    profile.set_data(bytes(srgb))
    intent = DictionaryObject(
        {
            NameObject("/Type"): NameObject("/OutputIntent"),
            NameObject("/S"): NameObject("/GTS_PDFA1"),
            NameObject("/OutputConditionIdentifier"): TextStringObject("sRGB"),
            NameObject("/DestOutputProfile"): writer._add_object(profile),
        }
    )
    catalog[NameObject("/OutputIntents")] = ArrayObject([writer._add_object(intent)])
    # Keep ReportLab's invariant trailer identifiers for this unmodified print.
    writer.write("tests/data/columns.pdf")
    license_text = (FONTS / "bitstream-vera-license.txt").read_text(encoding="utf-8")
    Path("docs/validation/fixtures/vera-license.txt").write_text(
        "\n".join(line.rstrip() for line in license_text.rstrip().splitlines()) + "\n",
        encoding="utf-8",
    )


if __name__ == "__main__":
    from make_pdf_fields import agreements
    from make_pdf_scans import scans
    from make_pdf_tables import prices

    build()
    prices()
    agreements()
    scans()
