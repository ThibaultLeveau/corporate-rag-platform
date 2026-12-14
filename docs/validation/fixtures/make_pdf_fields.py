"""Build a synthetic two-page AcroForm with visible and private controls."""

from io import BytesIO

from pypdf import PdfReader, PdfWriter
from reportlab.lib.colors import HexColor
from reportlab.pdfgen.canvas import Canvas


def agreements() -> None:
    stream = BytesIO()
    canvas = Canvas(stream, pagesize=(600, 460), invariant=1, pdfVersion=(1, 7))
    form = canvas.acroForm
    ink = HexColor("#142d42")
    teal = HexColor("#006f65")
    style = {
        "borderWidth": 1,
        "borderColor": HexColor("#8aa7b0"),
        "fillColor": HexColor("#f4f8fa"),
        "textColor": ink,
    }

    def text(x: int, y: int, value: str, size: int = 12, *, bold: bool = False) -> None:
        canvas.setFont("Bold" if bold else "Regular", size)
        canvas.setFillColor(ink)
        canvas.drawString(x, y, value)

    for number, (country, duration) in enumerate((("Belgique", 45), ("France", 15)), 1):
        prefix = f"internal_{number}"
        text(40, 412, "ATLAS    /    SUPPORT", 11, bold=True)
        text(40, 354, "Engagement de service", 23, bold=True)
        text(40, 311, "Support P1 " + country, 14, bold=True)
        canvas.setStrokeColor(teal)
        canvas.line(40, 295, 560, 295)
        text(40, 240, "Délai P1 " + country + " / P1 delay")
        form.textfield(
            name=prefix + "delay",
            tooltip="EXCLUDED 888",
            value=f"{duration} minutes",
            x=278,
            y=230,
            width=280,
            height=30,
            fontSize=13,
            **style,
        )
        text(40, 181, "Niveau de service")
        form.choice(
            name=prefix + "level",
            value="Pro" if number == 2 else "Standard",
            options=["Standard", "Pro", "EXCLUDED 777"],
            x=278,
            y=171,
            width=280,
            height=30,
            fontSize=13,
            **style,
        )
        text(40, 122, "Astreinte de nuit")
        form.checkbox(
            name=prefix + "night",
            checked=number == 2,
            x=278,
            y=116,
            size=20,
            buttonStyle="check",
            **style,
        )
        text(40, 46, "Les délais courent à compter du signalement.", 10)
        text(520, 46, f"S-{number:02d}", 10)
        form.textfield(
            name=prefix + "hidden",
            value="EXCLUDED 999",
            annotationFlags="hidden",
            x=280,
            y=73,
            width=260,
            height=25,
            fontSize=13,
            **style,
        )
        canvas.showPage()
    canvas.save()
    writer = PdfWriter(clone_from=PdfReader(stream))
    writer.pdf_header = "%PDF-1.7"
    writer.metadata = None
    for page in range(2):
        writer.set_page_label(page, page, prefix=f"S-{page + 1:02d}")
    writer.write("tests/data/fields.pdf")
