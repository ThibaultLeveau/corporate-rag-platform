"""Generate a small, reproducible two-page Atlas PDF with a real text layer."""

from io import BytesIO

from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject


def pdf(text: str | None = "Incident P1 : 15 minutes.") -> bytes:
    writer = PdfWriter()
    font = DictionaryObject(
        {
            NameObject("/Type"): NameObject("/Font"),
            NameObject("/Subtype"): NameObject("/Type1"),
            NameObject("/BaseFont"): NameObject("/Helvetica"),
        }
    )
    for line in ["Atlas" if text else None, text]:
        page = writer.add_blank_page(595, 842)
        if line:
            page[NameObject("/Resources")] = DictionaryObject(
                {NameObject("/Font"): DictionaryObject({NameObject("/F1"): font})}
            )
            stream = DecodedStreamObject()
            stream.set_data(f"BT /F1 14 Tf 50 780 Td ({line}) Tj ET".encode())
            page[NameObject("/Contents")] = stream
    output = BytesIO()
    writer.write(output)
    return output.getvalue()


if __name__ == "__main__":
    import os
    from pathlib import Path

    from tests.office import deck, spreadsheet

    target = Path(os.environ["FILES_DIR"])
    (target / "schedule.xlsx").write_bytes(spreadsheet())
    (target / "guidance.pptx").write_bytes(deck())
    (target / "atlas.pdf").write_bytes(pdf())
    (target / "scan.pdf").write_bytes(pdf(None))
