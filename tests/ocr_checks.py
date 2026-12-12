"""Exercise the actual isolated parser and both OCR languages inside the worker."""

from io import BytesIO

from PIL import Image, ImageDraw, ImageFont
from pypdf import PdfReader, PdfWriter, Transformation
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


def mixed_pdf() -> bytes:
    writer = PdfWriter()
    native = writer.add_blank_page(595, 842)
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
    stream.set_data(b"BT /F1 14 Tf 50 780 Td (Atlas) Tj ET")
    native.replace_contents(stream)
    raster = PdfReader(BytesIO(encode(page("Incident P1 : 15 minutes"), "PDF"))).pages[
        0
    ]
    native.merge_transformed_page(raster, Transformation().translate(50, 350))
    writer.add_page(raster)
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
        "Local FR/EN OCR, seven image extensions, orientations, mixed PDF, scan and page cap verified."
    )


if __name__ == "__main__":
    verify()
