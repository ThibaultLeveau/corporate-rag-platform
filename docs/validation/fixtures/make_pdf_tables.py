"""Generate two same-label pages with disjoint visible grids."""

from io import BytesIO

from pypdf import PdfReader, PdfWriter
from reportlab.pdfgen.canvas import Canvas


def prices() -> None:
    stream = BytesIO()
    canvas = Canvas(stream, pagesize=(620, 550), invariant=1, pdfVersion=(1, 7))

    def text(x: int, y: int, value: str, size: int = 12, *, bold: bool = False) -> None:
        canvas.setFont("Bold" if bold else "Regular", size)
        canvas.setFillColorRGB(0.06, 0.18, 0.29)
        canvas.drawString(x, y, value)

    def table(top: int, year: int, country: str, amount: int, term: int) -> None:
        text(40, top + 18, "Offres · " + country, 15, bold=True)
        canvas.setFillColorRGB(0.91, 0.95, 0.97)
        canvas.rect(40, top - 36, 540, 36, fill=1, stroke=0)
        canvas.setStrokeColorRGB(0.34, 0.47, 0.53)
        edges = [40, 224, 420, 580]
        for x in edges:
            canvas.line(x, top, x, top - 108)
        for i in range(4):
            canvas.line(40, top - i * 36, 580, top - i * 36)
        for row, values in enumerate(
            (
                ("Offre", "Tarif / Price " + str(year), "Engagement"),
                ("Pro " + country, str(amount) + " € HT", str(term) + " mois"),
                ("Essentiel " + country, "85 € HT", "6 mois"),
            )
        ):
            for x, entry in zip(edges[:-1], values, strict=True):
                text(x + 12, top - 23 - row * 36, entry, bold=not row)

    for year in (2025, 2026):
        text(40, 498, "ATLAS    /    SERVICES", 11, bold=True)
        text(40, 444, "Abonnements annuels", 24, bold=True)
        text(470, 448, str(year), 20, bold=True)
        table(371, year, "Belgique", 159 if year == 2025 else 179, 18)
        table(197, year, "France", 119 if year == 2025 else 149, 12)
        text(40, 39, "Les montants sont exprimés hors taxes.", 10)
        text(547, 39, "T-04", 10)
        canvas.showPage()
    canvas.save()
    writer = PdfWriter(clone_from=PdfReader(stream))
    writer.pdf_header = "%PDF-1.7"
    writer.metadata = None
    for page in range(2):
        writer.set_page_label(page, page, prefix="T-04")
    writer.write("tests/data/tables.pdf")
