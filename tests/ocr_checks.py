"""Exercise the actual isolated parser and both OCR languages inside the worker."""

import re
import subprocess
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic
from typing import Any
from unittest.mock import patch

from PIL import Image, ImageDraw, ImageFont
from pillow_heif import register_heif_opener
from pypdf import PageObject, PdfReader, PdfWriter, Transformation
from pypdf.generic import ContentStream, DictionaryObject, NameObject

from service import scans
from service.blocks import IMAGE_TYPES, CaptureSettings, PageSettings, Region
from service.errors import Problem
from service.ingestion import extract
from service.page_jobs import parse_image, parse_page


def page(text: str, angle: int = 0) -> Image.Image:
    bitmap = Image.new("L", (1400, 320), "white")
    ImageDraw.Draw(bitmap).text(
        (40, 60), text, font=ImageFont.load_default(size=55), fill=0
    )
    return bitmap.rotate(angle, expand=True, fillcolor=255)


def encode(
    image: Image.Image, codec: str, *, orientation: int = 1, collection: bool = False
) -> bytes:
    output = BytesIO()
    if codec == "HEIF":
        register_heif_opener()
        exif = Image.Exif()
        exif[274] = orientation
        exif[270] = "MASKED 999"
        image.save(
            output,
            format="HEIF",
            quality=95,
            exif=exif.tobytes(),
            enc_params={"x265:pools": "none", "x265:frame-threads": "1"},
            save_all=collection,
            append_images=[image.copy()] if collection else [],
        )
    else:
        image.save(output, format=codec, resolution=200)
    return output.getvalue()


def animation() -> bytes:
    output = BytesIO()
    page("Intervention Atlas").save(
        output,
        "GIF",
        save_all=True,
        append_images=[page(""), page("P1 sous 15 minutes")],
        duration=[500, 120, 700],
        disposal=1,
        loop=0,
        comment=b"MASKED 999",
    )
    return output.getvalue()


def photo() -> bytes:
    turned = page("P1 sous 15 minutes").transpose(Image.Transpose.ROTATE_90)
    return encode(turned, "HEIF", orientation=6)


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


def degraded(text: str, mode: str, angle: int, fmt: str) -> bytes:
    from random import Random

    raster = page(text, angle)
    if "pale" in mode:
        raster = raster.point(lambda level: 242 + level * 13 // 255)
    if "noise" in mode:
        # Seeded isolated dark flecks rather than unrepeatable sensor samples.
        rng = Random(2847)
        pixels = bytearray(raster.tobytes())
        for pos in rng.sample(range(len(pixels)), len(pixels) // 50):
            pixels[pos] = 0
        raster = Image.frombytes("L", raster.size, bytes(pixels))
    return encode(raster, fmt.upper())


def measure_degraded(check: bool = True) -> None:
    from pathlib import Path
    from statistics import median

    timings = []
    digits = correct = changes = chars = 0
    policy = CaptureSettings()
    for lang, truth in (("fr", "P1 sous 15 minutes"), ("en", "P1 within 15 minutes")):
        for mode, angle, fmt in [
            ("clean", 0, "png"),
            ("pale", 0, "png"),
            ("pale", 90, "pdf"),
            ("noise", 3, "png"),
            ("noise", 0, "pdf"),
            ("pale-noise", 0, "png"),
        ]:
            raw = degraded(truth, mode, angle, fmt)
            start = monotonic()
            result = (
                parse_image(fmt, raw, policy, 1)
                if fmt == "png"
                else parse_page(raw, policy, 1, 0)
            )
            timings.append(round((monotonic() - start) * 1000))
            actual = " ".join(c.body for c in result.chunks)
            location = result.chunks[0].location if result.chunks else None
            expected = re.findall(r"\d+", truth)
            digits += len(expected)
            read = re.findall(r"\d+", actual)
            if read == expected:
                correct += len(expected)
            chars += len(truth)
            changes += errors(truth, actual)
            print(
                "DEGRADED",
                lang,
                mode,
                angle,
                fmt,
                result.status,
                errors(truth, actual),
                timings[-1],
                flush=True,
            )
            if check:
                assert result.status == "ocr" and isinstance(location, Region)
                assert actual == truth and len(result.chunks) == 1
                assert abs((angle + location.rotation + 180) % 360 - 180) <= 1
                assert bool(location.adjustment) == (mode != "clean")
                if angle == 90:
                    assert 0.21 < location.left < 0.25 and 0.94 < location.bottom < 0.99
                else:
                    assert 0.02 < location.left < 0.05 and 0.35 < location.right < 0.41
                    assert 0.2 < location.top < 0.35 and 0.33 < location.bottom < 0.50
    print(
        "SCORES",
        len(timings),
        changes,
        chars,
        correct,
        digits,
        median(timings),
        max(timings),
        sum(timings),
        Path("/sys/fs/cgroup/memory.peak").read_text().strip()
        if Path("/sys/fs/cgroup/memory.peak").is_file()
        else "unavailable",
    )


def flagged_invoice() -> bytes:
    image = Image.new("L", (1800, 190), "white")
    ImageDraw.Draw(image).text(
        (40, 60),
        "Facture Atlas du 14/02/2026 - 1 159,50 EUR",
        font=ImageFont.load_default(size=48),
        fill=0,
    )
    return encode(image, "PNG")


def partial_pdf() -> bytes:
    writer = PdfWriter()
    first = writer.add_blank_page(595, 842)
    add_heading(first, writer, 780)
    stream = ContentStream(None, writer)
    stream.set_data(b"BT /F1 14 Tf 50 775 Td (Incident P1 - 15 minutes) Tj ET")
    first.replace_contents(stream)
    writer.add_blank_page(595, 842)
    writer.add_page(PdfReader(BytesIO(encode(page("Annexe A"), "PDF"))).pages[0])
    buffer = BytesIO()
    writer.write(buffer)
    return buffer.getvalue()


def acceptance_pdf(english: bool = False) -> bytes:
    writer = PdfWriter()
    add_heading(writer.add_blank_page(595, 842), writer, 780)
    line = page("P1 within 15 minutes" if english else "P1 sous 15 minutes", 90)
    writer.add_page(PdfReader(BytesIO(encode(line, "PDF"))).pages[0])
    writer.add_blank_page(595, 842)
    # An obsolete invisible overlay, placed over the actual raster numbers.
    last = writer.add_blank_page(595, 842)
    add_heading(last, writer, 780)
    stream = ContentStream(None, writer)
    stream.set_data(
        b"BT /F1 14 Tf 50 780 Td (Atlas) Tj ET BT /F1 20 Tf 3 Tr 62 435 Td (Support 99 h) Tj ET"
    )
    last.replace_contents(stream)
    raster = PdfReader(BytesIO(encode(page("Support 24 h"), "PDF"))).pages[0]
    last.merge_transformed_page(raster, Transformation().translate(50, 350))
    buffer = BytesIO()
    writer.write(buffer)
    return buffer.getvalue()


def errors(expected: str, actual: str) -> int:
    previous = list(range(len(actual) + 1))
    for i, c in enumerate(expected, 1):
        values = [i]
        for j, d in enumerate(actual, 1):
            values.append(
                min(previous[j] + 1, values[j - 1] + 1, previous[j - 1] + (c != d))
            )
        previous = values
    return previous[-1]


def verify_layers() -> None:
    valid = True
    for language in ("fr", "en"):
        raw = acceptance_pdf(language == "en")
        policy = CaptureSettings(languages="fr+en")
        expected = [
            "P1 sous 15 minutes" if language == "fr" else "P1 within 15 minutes",
            "Atlas Support 24 h",
        ]
        for number, truth in zip((2, 4), expected, strict=True):
            start = monotonic()
            result = parse_page(raw, policy, number, number // 2 - 1)
            duration = round((monotonic() - start) * 1000)
            actual = " ".join(c.body for c in result.chunks)
            digits = re.findall(r"\d+", actual) == re.findall(r"\d+", truth)
            print(
                "Annotated",
                language,
                number,
                errors(truth, actual),
                len(truth),
                digits,
                duration,
                result.status,
                actual.replace(" ", "") == truth.replace(" ", ""),
                flush=True,
            )
            valid &= (
                digits
                and (truth == actual or (number == 4 and actual == "Atlas Support 24h"))
                and result.status == ("ocr" if number == 2 else "mixed")
            )
            region = result.chunks[-1].location if result.chunks else None
            valid &= isinstance(region, Region) and region.confidence is not None
            if number == 4:
                valid &= result.layer_warning == "hidden"
            if number == 2 and isinstance(region, Region):
                valid &= round(region.rotation) % 360 == 270 and region.bottom > 0.8
    assert valid, "Unexpected transcription or source region"


def rotated_tiff() -> bytes:
    first = page("Intervention Atlas")
    empty = Image.new("L", first.size, "white")
    last = page("P1 sous 15 minutes", 90)
    stream = BytesIO()
    first.save(
        stream,
        "TIFF",
        save_all=True,
        append_images=[empty, last],
        compression="tiff_deflate",
    )
    return stream.getvalue()


def verify_frames() -> None:
    from statistics import median

    timings = []
    edits = characters = 0
    policy = CaptureSettings(languages="fr+en")
    files = []
    for fmt, codec in IMAGE_TYPES.items():
        truth = "Incident P1 : 15 minutes"
        raw = encode(page(truth), codec)
        start = monotonic()
        result = parse_image(fmt, raw, policy, 1)
        timings.append(round((monotonic() - start) * 1000))
        files.append(timings[-1])
        assert (
            result.status == "ocr"
            and result.number == result.total == 1
            and result.scanned
        )
        actual = " ".join(c.body for c in result.chunks)
        edits += errors(truth, actual)
        characters += len(truth)
        assert re.findall(r"\d+", actual) == ["1", "15"]
    for fmt in ("heic", "heif"):
        raw = photo()
        start = monotonic()
        result = parse_image(fmt, raw, policy, 1)
        actual = " ".join(c.body for c in result.chunks)
        assert result.status == "ocr" and actual == "P1 sous 15 minutes"
        zone = result.chunks[0].location
        assert isinstance(zone, Region) and zone.top < 0.5 and zone.right < 0.8
        characters += len(actual)
        timings.append(round((monotonic() - start) * 1000))
        files.append(timings[-1])
    for fmt in ("tif", "tiff", "gif"):
        raw = animation() if fmt == "gif" else rotated_tiff()
        opened = monotonic()
        for number, truth in enumerate(
            ("Intervention Atlas", "", "P1 sous 15 minutes"), 1
        ):
            start = monotonic()
            result = parse_image(fmt, raw, policy, number)
            timings.append(round((monotonic() - start) * 1000))
            assert result.number == number and result.total == 3
            if number == 2:
                assert (
                    result.status == "blank"
                    and not result.scanned
                    and not result.chunks
                )
                continue
            assert result.status == "ocr" and result.scanned
            actual = " ".join(c.body for c in result.chunks)
            edits += errors(truth, actual)
            characters += len(truth)
            assert actual == truth, (fmt, number)
            region = result.chunks[0].location
            assert isinstance(region, Region)
            if number == 3 and fmt != "gif":
                assert abs((90 + region.rotation + 180) % 360 - 180) <= 1
        files.append(round((monotonic() - opened) * 1000))
    print(
        "Image files verified",
        len(files),
        "median/p95 ms",
        median(files),
        max(files),
        "total ms",
        sum(files),
    )
    print(
        "Image pages verified",
        len(timings),
        "CER",
        edits,
        characters,
        "median/p95 ms",
        median(timings),
        sorted(timings)[(95 * len(timings) - 1) // 100],
        "total ms",
        sum(timings),
    )
    assert edits / characters < 0.05


def verify_language(automatic: bool = True) -> None:
    from statistics import median

    cases = [
        ("Le contrat est de 15 mois", 0, "fr"),
        ("La remise est de 24 euros", 90, "fr"),
        ("The fee is 149 euros", 0, "en"),
        ("Send the report within 8 days", 270, "en"),
        ("Le total est de 16 euros per day", 0, "fr+en"),
        ("P1 - 15 minutes", 0, "fr+en"),
        ("INC-0427", 0, "fr+en"),
    ]
    elapsed = []
    edits = count = digits = 0
    policy = (
        CaptureSettings(automatic_language=True) if automatic else CaptureSettings()
    )
    for truth, angle, expected in cases:
        data = encode(page(truth, angle), "PNG")
        start = monotonic()
        result = parse_image("png", data, policy, 1)
        elapsed.append(round(1000 * (monotonic() - start)))
        actual = " ".join(c.body for c in result.chunks)
        edits += errors(truth, actual)
        count += len(truth)
        assert re.findall(r"\d+", actual) == re.findall(r"\d+", truth)
        digits += len(re.findall(r"\d+", truth))
        if automatic:
            assert all(
                isinstance(c.location, Region) and c.location.ocr_languages == expected
                for c in result.chunks
            )
    print(
        "Language verified",
        automatic,
        len(elapsed),
        "edits",
        edits,
        count,
        "numbers",
        digits,
        "median/p95 ms",
        median(elapsed),
        max(elapsed),
        "total",
        sum(elapsed),
    )
    assert edits / count < 0.04


def verify_invoice() -> None:
    from service.review import requires_review

    policy = CaptureSettings(threshold=93)
    result = parse_image("png", flagged_invoice(), policy, 1)
    assert len(result.chunks) == 1
    item = result.chunks[0]
    assert (
        isinstance(item.location, Region)
        and item.location.confidence
        and item.location.confidence >= policy.threshold
    )
    assert requires_review(policy, result.chunks)
    date = item.uncertain_values[0]
    assert date.kind == "date" and date.confidence < policy.threshold
    assert item.body[date.start : date.end] == "14/02/2026"
    print("Invoice review verified", item.location.confidence, date.confidence)


def verify_columns() -> None:
    raw = Path("/app/columns.pdf").read_bytes()
    page = parse_page(raw, PageSettings(force=True), 2, 0)
    assert page.status == "ocr" and page.scanned
    observed: list[tuple[int | None, str]] = []
    for c in page.chunks:
        assert c.page == 2 and isinstance(c.location, Region)
        assert c.location.page_label == "A-12" and c.location.confidence is not None
        if "minutes" in c.body or "INC-" in c.body:
            observed.append((c.location.column, c.body))
    assert observed == [
        (1, "Support P1 sous 45 minutes."),
        (1, "Référence INC-0472"),
        (2, "Support P1 sous 15 minutes."),
        (2, "Référence INC-0427"),
    ], observed
    print("PDF columns and forced OCR verified", len(page.chunks))


def verify_scan_tables() -> None:
    raw = Path("/app/scan-tables.pdf").read_bytes()
    for number in (1, 2):
        page = parse_page(raw, PageSettings(), number, number - 1)
        assert page.scanned and page.status == ("ocr" if number == 1 else "mixed")
        actual = {}
        for chunk in page.chunks:
            region = chunk.location
            if isinstance(region, Region) and region.grid:
                assert region.confidence is not None and region.page_label == "T-04"
                assert (region.grid.table, region.grid.address) not in actual
                actual[region.grid.table, region.grid.address] = chunk.body
        assert len(actual) == 18
        for table, country, price, term in (
            (1, "Belgique", 139 + number * 20, 18),
            (2, "France", 89 + number * 30, 12),
        ):
            values = [
                "Offre",
                f"Tarif / Price {2024 + number}",
                "Engagement",
                "Pro " + country,
                f"{price} € HT",
                f"{term} mois",
                "Essentiel " + country,
                "85 € HT",
                "6 mois",
            ]
            for address, expected in zip(
                ("A1", "B1", "C1", "A2", "B2", "C2", "A3", "B3", "C3"),
                values,
                strict=True,
            ):
                value = actual[table, address]
                assert value.replace(" ", "") == expected.replace(" ", ""), (
                    number,
                    table,
                    address,
                )
        assert actual[2, "B2"] == ("119 € HT" if number == 1 else "149 € HT")
    print("All 36 OCR cell addresses, headings, numbers and units verified")


def verify_missing_language() -> None:
    # Only this invocation sees an incomplete copy of the packaged data.
    # Do not change the worker image or allow a configurable OCR command.
    original = Path("/usr/share/tesseract-ocr/5/tessdata")
    image = page("Incident P1 : 15 minutes")
    with TemporaryDirectory() as name:
        for entry in ("eng.traineddata", "configs"):
            (Path(name) / entry).symlink_to(original / entry)
        invoke = subprocess.run
        statuses: list[int] = []

        def english_only(
            command: list[str], **kwargs: Any
        ) -> subprocess.CompletedProcess[bytes]:
            assert command == scans.ocr_command("fr+en")
            result = invoke(
                command, **{**kwargs, "env": {**kwargs["env"], "TESSDATA_PREFIX": name}}
            )
            statuses.append(result.returncode)
            return result

        with patch.object(subprocess, "run", english_only):
            report = scans.read_frame(image, 1, 1, CaptureSettings(languages="fr+en"))
        assert statuses == [0] and report.error == "ocr_missing" and not report.chunks
    result = parse_image(
        "png",
        encode(image, "PNG"),
        CaptureSettings(languages="fr+en", automatic_language=True),
        1,
    )
    assert result.status == "ocr" and not result.error
    exact = next(c for c in result.chunks if "15 minutes" in c.body)
    assert (
        isinstance(exact.location, Region) and exact.location.ocr_languages == "fr+en"
    )
    print("OCR pack recovery verified with a successful partial engine exit.")


def verify() -> None:
    verify_missing_language()
    verify_columns()
    verify_scan_tables()
    measure_degraded()
    verify_invoice()
    verify_language()
    verify_frames()
    verify_layers()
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
        "Local FR/EN OCR, ten image extensions, orientations, tiled and mixed PDFs, scan and page cap verified."
    )


if __name__ == "__main__":
    verify()
