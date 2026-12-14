"""Print the same tables as a full scan and a raster body below native text."""

from io import BytesIO

import pypdfium2 as pdfium
from pypdf import PdfReader, PdfWriter
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen.canvas import Canvas


def scans() -> None:
    stream = BytesIO()
    canvas = Canvas(stream, pagesize=(620, 550), invariant=1, pdfVersion=(1, 7))
    with pdfium.PdfDocument("tests/data/tables.pdf") as document:
        for index in range(2):
            page = document[index]
            bitmap = page.render(
                scale=3, grayscale=True, may_draw_forms=False, draw_annots=False
            )
            try:
                image = bitmap.to_pil().copy()
            finally:
                bitmap.close()
                page.close()
            height = 550
            if index:
                # The native heading occupies its own band. Do not retain
                # any hidden copy of the rasterized text below that band.
                height = 420
                image = image.crop((0, (550 - height) * 3, image.width, image.height))
                canvas.setFillColorRGB(0.06, 0.18, 0.29)
                canvas.setFont("Bold", 11)
                canvas.drawString(40, 498, "ATLAS    /    SERVICES")
                canvas.setFont("Bold", 24)
                canvas.drawString(40, 444, "Abonnements annuels")
                canvas.setFont("Bold", 20)
                canvas.drawString(470, 448, "2026")
            canvas.drawImage(ImageReader(image), 0, 0, width=620, height=height)
            canvas.showPage()
    canvas.save()
    writer = PdfWriter(clone_from=PdfReader(stream))
    writer.pdf_header = "%PDF-1.7"
    writer.metadata = None
    for page_number in range(2):
        writer.set_page_label(page_number, page_number, prefix="T-04")
    writer.write("tests/data/scan-tables.pdf")
