"""Generate a small, reproducible two-page Atlas PDF with a real text layer."""

from io import BytesIO

from PIL import Image, ImageDraw, ImageFont
from pypdf import PdfWriter
from pypdf.generic import ContentStream, DictionaryObject, NameObject

from service.formats import GRAMMARS
from tests.ocr_checks import animation, encode, photo


def scan(fmt: str = "PNG", *, blank: bool = False) -> bytes:
    image = Image.new("L", (1400, 320), "white")
    if not blank:
        draw = ImageDraw.Draw(image)
        font = ImageFont.load_default(size=55)
        draw.text((35, 40), "Intervention Atlas", font=font, fill=0)
        draw.text((35, 140), "Incident P1 : 15 minutes", font=font, fill=0)
    return encode(image, fmt)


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
            stream = ContentStream(None, writer)
            stream.set_data(f"BT /F1 14 Tf 50 780 Td ({line}) Tj ET".encode())
            page.replace_contents(stream)
    output = BytesIO()
    writer.write(output)
    return output.getvalue()


if __name__ == "__main__":
    import os
    from pathlib import Path

    from tests import slide_capture, xlsb
    from tests.excel import binary
    from tests.ocr_checks import (
        acceptance_pdf,
        degraded,
        flagged_invoice,
        partial_pdf,
        rotated_tiff,
        tiled_pdf,
    )
    from tests.office import deck, spreadsheet
    from tests.price_book import workbook
    from tests.publications import DITA, book, msg

    target = Path(os.environ["FILES_DIR"])
    (target / "schedule.xlsx").write_bytes(spreadsheet())
    (target / "prices.xlsx").write_bytes(workbook())
    (target / "prices.numbers").write_bytes(
        Path(__file__).with_name("data").joinpath("atlas.numbers").read_bytes()
    )
    (target / "prices.xlsb").write_bytes(xlsb.workbook())
    (target / "notice.msg").write_bytes(msg())
    (target / "guide.epub").write_bytes(book())
    (target / "steps.dita").write_bytes(DITA)
    for fmt in (
        "docx",
        "odt",
        "rtf",
        "doc",
        "pages",
        "svg",
        "drawio",
        "vsdx",
        "tex",
        "txt",
        "md",
        "html",
        "htm",
        "xhtml",
        "epub",
        "adoc",
        "asciidoc",
        "rst",
        "log",
        *GRAMMARS,
        "dita",
        "ditamap",
        "eml",
        "msg",
        "mbox",
        "7z",
        "xml",
        "json",
        "jsonl",
        "yaml",
        "yml",
        "toml",
        "ini",
    ):
        name = "support." + fmt
        (target / name).write_bytes(
            (Path(__file__).with_name("data") / name).read_bytes()
        )
    (target / "rates.xls").write_bytes(binary(mac=True))
    for fmt in ("pptx", "odp", "ppt", "key"):
        (target / ("rates." + fmt)).write_bytes(
            Path(__file__).with_name("data").joinpath("atlas." + fmt).read_bytes()
        )
    (target / "guidance.pptx").write_bytes(deck())
    for fmt in ("pptx", "odp", "ppt", "key", "docx", "odt", "rtf", "doc", "pages"):
        (target / f"capture.{fmt}").write_bytes(slide_capture.sample(fmt))
    for pdf_name in ("columns.pdf", "tables.pdf", "fields.pdf", "scan-tables.pdf"):
        (target / pdf_name).write_bytes(
            (Path(__file__).with_name("data") / pdf_name).read_bytes()
        )
    (target / "atlas.pdf").write_bytes(pdf())
    (target / "common.pdf").write_bytes(pdf("Incident P1 : 27 minutes."))
    (target / "scan.pdf").write_bytes(pdf(None))
    (target / "layers.pdf").write_bytes(acceptance_pdf())
    (target / "invoice.png").write_bytes(flagged_invoice())
    (target / "pale.png").write_bytes(
        degraded("P1 sous 15 minutes", "pale-noise", 0, "png")
    )
    (target / "partial.pdf").write_bytes(partial_pdf())
    (target / "tiles.pdf").write_bytes(tiled_pdf(80, mixed=True))
    (target / "notice.png").write_bytes(scan())
    (target / "shift.tiff").write_bytes(rotated_tiff())
    (target / "shift.gif").write_bytes(animation())
    for suffix in ("heic", "heif"):
        (target / f"notice.{suffix}").write_bytes(photo())
    import gzip
    import tarfile
    import zipfile

    example = b"INC-7621. P1 response delay: 17 minutes."
    with tarfile.open(target / "Atlas.tar", "w:", format=tarfile.PAX_FORMAT) as pack:
        for path, body in [
            ("Équipe/Échéances.txt", example),
            ("Équipe/Note.pdf", b"Bad PDF"),
            (".temporary", b"ignored"),
        ]:
            member = tarfile.TarInfo(path)
            member.size = len(body)
            pack.addfile(member, BytesIO(body))
    compressed = gzip.compress((target / "Atlas.tar").read_bytes(), mtime=0)
    for name in ("Atlas.tar.gz", "Atlas.tgz"):
        (target / name).write_bytes(compressed)
    (target / "Notice.txt.gz").write_bytes(gzip.compress(example, mtime=0))

    with zipfile.ZipFile(target / "dita.zip", "w") as archive:
        archive.writestr(
            "Atlas/Guide.ditamap", (target / "support.ditamap").read_bytes()
        )
        # Give the map and its target distinct, equivalent wording.
        archive.writestr(
            "Atlas/support.dita",
            (target / "support.dita").read_bytes().replace(b"15 minutes", b"15 min"),
        )
    with zipfile.ZipFile(target / "bundle.zip", "w") as archive:
        archive.writestr("Support/Agents.txt", "Service Atlas - poste 27")
        archive.writestr("Support/Copie.txt", "Service Atlas")
        archive.writestr("Support/Notice.pdf", b"%PDF-Broken")
        archive.writestr("Support/Consigne.png", scan())
