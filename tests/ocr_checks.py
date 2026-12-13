"""Exercise the actual isolated parser and both OCR languages inside the worker."""

from io import BytesIO

from PIL import Image, ImageDraw, ImageFont
from pypdf import PageObject, PdfReader, PdfWriter, Transformation
from pypdf.generic import ContentStream, DictionaryObject, NameObject

from service.blocks import IMAGE_TYPES, CaptureSettings, Region
from service.errors import Problem
from service.ingestion import extract


def page(text: str, angle: int = 0) -> Image.Image:
    bitmap = Image.new("L", (1400, 320), "white")
    ImageDraw.Draw(bitmap).text(
        (40, 60), text, font=ImageFont.load_default(size=55), fill=0
    )
    return bitmap.rotate(angle, expand=True, fillcolor=255)


def encode(image: Image.Image, fmt: str) -> bytes:
    buffer = BytesIO()
    image.save(buffer, format=fmt, resolution=200)
    return buffer.getvalue()


def add_heading(native: PageObject, writer: PdfWriter, y: int) -> None:
    native[NameObject("/Resources")] = DictionaryObject(
        {
            NameObject("/Font"): DictionaryObject(
                {
                    NameObject("/F1"): DictionaryObject(
                        {
                            NameObject("/Type"): NameObject("/Font"),
                            NameObject("/Subtype"): NameObject("/Type1"),
                            NameObject("/BaseFont"): NameObject("/Helvetica"),
                        }
                    )
                }
            )
        }
    )
    stream = ContentStream(None, writer)
    stream.set_data(f"BT /F1 14 Tf 50 {y} Td (Atlas) Tj ET".encode())
    native.replace_contents(stream)


def tiled_pdf(bands: int, *, mixed: bool = False) -> bytes:
    """Place strips in reverse order, splitting even the digits across seams."""
    writer = PdfWriter()
    canvas = writer.add_blank_page(480, 300 if mixed else 160)
    if mixed:
        add_heading(canvas, writer, 260)
    image = Image.new("L", (1440, 480), "white")
    image.paste(page("Incident P1 : 15 minutes"), (0, 60))
    for index in reversed(range(bands)):
        top, bottom = index * 480 // bands, (index + 1) * 480 // bands
        stream = BytesIO()
        image.crop((0, top, 1440, bottom)).save(stream, "PDF", resolution=216)
        strip = PdfReader(stream).pages[0]
        canvas.merge_transformed_page(
            strip, Transformation().translate(0, (480 - bottom) / 3)
        )
    buffer = BytesIO()
    writer.write(buffer)
    return buffer.getvalue()


def mixed_pdf() -> bytes:
    writer = PdfWriter()
    native = writer.add_blank_page(595, 842)
    add_heading(native, writer, 780)
    raster = PdfReader(BytesIO(encode(page("Incident P1 : 15 minutes"), "PDF"))).pages[
        0
    ]
    native.merge_transformed_page(raster, Transformation().translate(50, 350))
    writer.add_page(raster)
    buffer = BytesIO()
    writer.write(buffer)
    return buffer.getvalue()


def coverage_pdf() -> bytes:
    writer = PdfWriter()
    add_heading(writer.add_blank_page(595, 842), writer, 780)
    mixed = PdfReader(BytesIO(mixed_pdf()))
    writer.add_page(mixed.pages[1])
    writer.add_blank_page(595, 842)
    writer.add_page(mixed.pages[0])
    buffer = BytesIO()
    writer.write(buffer)
    return buffer.getvalue()


def verify() -> None:
    for fmt, codec in IMAGE_TYPES.items():
        data = encode(page("Incident P1 : 15 minutes"), codec)
        passage = extract(fmt, data, CaptureSettings(languages="fr"))[0]
        assert "15 minutes" in passage.body, fmt
        assert isinstance(passage.location, Region) and passage.location.confidence
        assert passage.location.left < 0.05 and passage.location.right < 0.8
    for angle in (-90, 180, 3):
        data = encode(page("Response time 15 minutes", angle), "PNG")
        passage = extract("png", data, CaptureSettings(languages="en"))[0]
        assert "15 minutes" in passage.body
        assert isinstance(passage.location, Region)
        assert abs((angle + passage.location.rotation + 180) % 360 - 180) <= 1
    for bands, mixed in [(16, False), (80, True)]:
        tiles = tiled_pdf(bands, mixed=mixed)
        pieces = extract("pdf", tiles, CaptureSettings(page_limit=1))
        assert len(pieces) == (2 if mixed else 1)
        if mixed:
            assert pieces[0].body == "Atlas"
            assert extract("pdf", tiles, CaptureSettings(enabled=False)) == pieces[:1]
        line = pieces[-1]
        assert "15 minutes" in line.body and line.page == 1
        zone = line.location
        assert isinstance(zone, Region) and zone.confidence
        assert 0 < zone.left < 0.1 and zone.right < 0.8
        assert 0.56 < zone.top < 0.7 if mixed else 0.2 < zone.top < 0.4
    pdf = mixed_pdf()
    pieces = extract("pdf", pdf)
    assert [c.page for c in pieces] == [1, 1, 2]
    first, second, third = [c.location for c in pieces]
    assert (
        pieces[0].body == "Atlas"
        and isinstance(first, Region)
        and first.confidence is None
    )
    assert isinstance(second, Region) and second.confidence and 0.4 < second.top < 0.6
    assert isinstance(third, Region) and third.confidence and third.top < 0.5
    assert all("15 minutes" in c.body for c in pieces[1:])
    assert extract("pdf", pdf, CaptureSettings(enabled=False)) == pieces[:1]
    try:
        extract("pdf", pdf, CaptureSettings(page_limit=1))
    except Problem as exc:
        assert exc.code == "parser_limit"
    else:
        raise AssertionError("Page limit ignored")
    print(
        "Local FR/EN OCR, seven image extensions, orientations, tiled and mixed PDFs, scan and page cap verified."
    )


if __name__ == "__main__":
    verify()
