"""Isolated subprocess. Parse only bytes from stdin and approved package parts."""

import csv
import io
import json
import os
import resource
import sys
from collections.abc import Iterator
from pathlib import Path
from typing import BinaryIO

# -I omits the repository from sys.path. Add only this trusted module root.
if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from service.blocks import (
    IMAGE_TYPES,
    INLINE_SIZE,
    LARGE_FORMATS,
    MAIL_FORMATS,
    MAX_BINARY_SIZE,
    OFFICE_IMAGES,
    PAGED_FORMATS,
    CaptureSettings,
    Chunk,
    PageSettings,
    Region,
)
from service.formats import BY_EXTENSION
from service.scans import (
    BINARY,
    LANGUAGES,
    frames,
    highlight,
    image_page,
    ocr_command,
    read_frame,
)
from service.segments import Row, bounded, cells


def peak_rss_bytes() -> int:
    child = resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss
    if sys.platform == "darwin":
        return max(child, resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
    if sys.platform == "linux":
        # getrusage(SELF) may include the worker's resident set between
        # fork and exec. VmHWM belongs to this process image alone.
        with Path("/proc/self/status").open("rb") as status:
            for line in status:
                if line.startswith(b"VmHWM:"):
                    return max(int(line.split()[1]), child) * 1024
    return 0


def delimited(text: str, fmt: str) -> Iterator[Row]:
    delim = "\t" if fmt == "tsv" else ","
    if fmt == "csv":
        first = text.partition("\n")[0]
        if first.count(";") > first.count(","):
            delim = ";"
    width = 0
    for number, row in enumerate(
        csv.reader(io.StringIO(text), delimiter=delim, strict=True), 1
    ):
        if not row:
            continue
        width = width or len(row)
        if width < 2 or len(row) != width:
            raise ValueError("invalid_file")
        yield number, dict(enumerate(row, 1))


def chunks(
    fmt: str, data: bytes | BinaryIO, settings: CaptureSettings
) -> Iterator[Chunk]:
    if isinstance(data, bytes):
        if (
            (fmt != "article" and fmt not in BY_EXTENSION)
            or not data
            or len(data) > INLINE_SIZE
        ):
            raise ValueError("invalid_file")
    elif fmt not in LARGE_FORMATS:
        raise ValueError("invalid_file")
    # Each page starts a short-lived isolated process. Load only the
    # adapters needed for this format, especially on multipage scans.
    if fmt == "pdf":
        from service.pdf_regions import read_pdf

        yield from read_pdf(data, settings)
    elif fmt in MAIL_FORMATS and isinstance(data, bytes):
        from service import correspondence

        yield from correspondence.chunks(fmt, data, settings)
    elif fmt in IMAGE_TYPES:
        yield from scan_images(fmt, data, settings)
    elif fmt in OFFICE_IMAGES and isinstance(data, bytes):
        from service import office_images

        yield from office_images.complete(fmt, data, settings)
    elif isinstance(data, bytes):
        yield from document_chunks(fmt, data)
    else:
        raise ValueError("invalid_file")


def document_chunks(fmt: str, data: bytes) -> Iterator[Chunk]:
    if fmt == "article":
        from service import edition

        yield from edition.chunks(data)
        return
    rule = BY_EXTENSION.get(fmt)
    if not rule:
        raise ValueError("invalid_file")
    adapter = rule.adapter
    # Keep optional adapters isolated. A missing reader for binary Excel
    # must not disable text, mail or other Office files.
    if adapter == "svg":
        from service import svg

        yield from svg.load(data).chunks(1)
    elif adapter == "drawio":
        from service import drawio

        yield from drawio.chunks(data)
    elif adapter == "xlsb":
        from service import xlsb

        yield from xlsb.workbook(data)
    elif adapter == "xls":
        from service import binary_excel

        yield from binary_excel.workbook(data)
    elif rule.container == "package":
        from service.packages import office_package

        with office_package(data) as archive:
            if adapter == "numbers":
                from service import numbers

                yield from numbers.workbook(archive)
            elif adapter == "visio":
                from service import visio

                yield from visio.chunks(archive)
            elif adapter == "epub":
                from service import epub

                yield from epub.chapters(archive)
            elif adapter == "odf":
                from service import odf

                yield from odf.open_document(archive, fmt)
            elif adapter == "ooxml":
                from service import ooxml

                yield from ooxml.open_xml(archive, fmt)
            else:
                raise ValueError("invalid_file")
    elif rule.container == "text":
        from service import text_sources

        if adapter == "log":
            from service import log_events

            yield from log_events.chunks(text_sources.decode(data, preserve=True))
            return
        if adapter == "program":
            from service import source_code

            yield from source_code.chunks(text_sources.decode(data, preserve=True), fmt)
            return
        if adapter == "data":
            from service import data_sources

            yield from data_sources.read(text_sources.decode(data, preserve=True), fmt)
            return
        text = text_sources.decode(
            data, preserve=fmt in ("txt", "xml", "dita", "ditamap")
        )
        if adapter == "delimited":
            yield from cells(delimited(text, fmt))
        elif adapter == "html":
            from service import web_content

            yield from web_content.html(text)
        elif adapter == "dita":
            from service import dita

            yield from dita.topic(text, fmt)
        elif adapter == "xhtml":
            from service import epub

            yield from epub.xhtml(text)
        elif adapter == "xml":
            from service import xml_sources

            yield from xml_sources.chunks(text)
        elif adapter == "asciidoc":
            from service import asciidoc, handbook

            yield from handbook.read(text, asciidoc.blocks)
        elif adapter == "rst":
            from service import handbook, rest_text

            yield from handbook.read(text, rest_text.blocks)
        elif adapter == "markdown":
            from service import markdown_source

            yield from markdown_source.chunks(text)
        elif adapter == "latex":
            from service import latex

            yield from latex.chunks(text)
        elif adapter == "plain":
            from service import plain_text

            yield from plain_text.chunks(text)
        else:
            raise ValueError("invalid_file")
    else:
        raise ValueError("invalid_file")


def scan_images(
    fmt: str, data: bytes | BinaryIO, settings: CaptureSettings
) -> Iterator[Chunk]:
    for number, total, image in frames(fmt, data, settings.page_limit):
        result = read_frame(image, number, total, settings)
        if result.status == "disabled":
            raise ValueError("ocr_disabled")
        if result.error or result.status == "unreadable":
            raise ValueError(result.error or "ocr_failed")
        yield from result.chunks


def parse(fmt: str, data: bytes) -> list[Chunk]:
    return bounded(chunks(fmt, data, CaptureSettings()))


def image_preview(
    fmt: str,
    data: bytes | BinaryIO,
    number: int,
    region: Region,
    *,
    enhanced: bool = False,
) -> bytes:
    if fmt == "vsdx" and isinstance(data, bytes) and not enhanced:
        from service import visio

        return visio.preview(data, number, region)
    if fmt == "drawio" and isinstance(data, bytes) and not enhanced:
        from service import drawio

        return drawio.preview(data, number, region)
    if fmt == "svg" and isinstance(data, bytes):
        from service import svg

        if number != 1 or enhanced:
            raise ValueError("invalid_file")
        return svg.load(data).preview(region)
    if fmt == "pdf":
        from service import pdf_regions

        image = pdf_regions.preview(data, number)
    elif fmt in OFFICE_IMAGES and isinstance(data, bytes):
        from service import office_images

        image = office_images.preview(fmt, data, number)
    else:
        _, _, image = next(frames(fmt, data, 100, only=number))
    return highlight(image, region, enhanced=enhanced)


if __name__ == "__main__":
    preview = sys.argv[2] == "preview"
    visual = sys.argv[1] in PAGED_FORMATS or sys.argv[1] in MAIL_FORMATS
    budget = 8 if preview or not visual else 42
    resource.setrlimit(resource.RLIMIT_CPU, (budget, budget + 1))
    if sys.platform == "linux":
        resource.setrlimit(resource.RLIMIT_AS, (768 * 1024**2,) * 2)

    def restrict(event: str, args: tuple[object, ...]) -> None:
        if (
            event == "subprocess.Popen"
            and not preview
            and visual
            and args[0] == BINARY
            and args[1] in [ocr_command(lang) for lang in LANGUAGES]
        ):
            return
        if event.startswith(
            (
                "socket.",
                "subprocess.",
                "os.exec",
                "os.system",
                "os.spawn",
                "os.posix_spawn",
            )
        ):
            raise PermissionError

    sys.addaudithook(restrict)
    try:
        data: bytes | BinaryIO
        if sys.stdin.buffer.seekable() and sys.argv[1] in LARGE_FORMATS:
            if not 0 < sys.stdin.buffer.seek(0, 2) <= MAX_BINARY_SIZE:
                raise ValueError("parser_limit")
            sys.stdin.buffer.seek(0)
            data = sys.stdin.buffer
        else:
            data = sys.stdin.buffer.read(INLINE_SIZE + 1)
            if len(data) > INLINE_SIZE:
                raise ValueError("parser_limit")
        if sys.argv[1] == "article-image" and isinstance(data, bytes):
            from service import edition

            sys.stdout.buffer.write(edition.normalize(data))
        elif sys.argv[1] == "article-paste" and isinstance(data, bytes):
            from service import article_paste

            print(article_paste.convert(data.decode()).model_dump_json())
        elif sys.argv[1] == "article-import" and isinstance(data, bytes):
            from service import edition

            print(edition.portable(data).model_dump_json())
        elif (
            sys.argv[1] in {"dita", "ditamap"}
            and sys.argv[3:] == ["references"]
            and isinstance(data, bytes)
        ):
            from service import dita_references, text_sources

            records = dita_references.read(
                text_sources.decode(data, preserve=True), sys.argv[1]
            )
            print(json.dumps([item.model_dump() for item in records]))
        elif sys.argv[1] == "article-links" and isinstance(data, bytes):
            from service import edition

            print(edition.link_count(data))
        elif sys.argv[1] == "article-blocks" and isinstance(data, bytes):
            from service import edition
            from service.article_structure import SPANS

            sys.stdout.buffer.write(SPANS.dump_json(edition.outline(data.decode())))
        elif preview:
            kind = sys.argv[1]
            if kind in MAIL_FORMATS and isinstance(data, bytes):
                from service import correspondence

                kind, data = correspondence.preview_part(
                    kind, data, int(sys.argv[6]), int(sys.argv[7])
                )
            sys.stdout.buffer.write(
                image_preview(
                    kind,
                    data,
                    int(sys.argv[3]),
                    Region.model_validate_json(sys.argv[4]),
                    enhanced=sys.argv[5:6] == ["enhanced"],
                )
            )
        elif sys.argv[1] in IMAGE_TYPES and sys.argv[3:4] == ["page"]:
            settings: CaptureSettings = PageSettings.model_validate_json(sys.argv[2])
            print(
                image_page(
                    sys.argv[1], data, settings, int(sys.argv[4])
                ).model_dump_json(exclude_none=True)
            )
        elif (
            sys.argv[1] in OFFICE_IMAGES
            and sys.argv[3:4] == ["page"]
            and isinstance(data, bytes)
        ):
            from service import office_images

            settings = PageSettings.model_validate_json(sys.argv[2])
            print(
                office_images.read(
                    sys.argv[1], data, int(sys.argv[4]), settings, int(sys.argv[5])
                ).model_dump_json(exclude_none=True)
            )
        elif sys.argv[1] == "pdf" and sys.argv[3:4] == ["page"]:
            from service.pdf_regions import pdf_page

            settings = PageSettings.model_validate_json(sys.argv[2])
            print(
                pdf_page(
                    data, settings, int(sys.argv[4]), int(sys.argv[5])
                ).model_dump_json(exclude_none=True)
            )
        else:
            settings = CaptureSettings.model_validate_json(sys.argv[2])
            if sys.argv[1] == "pdf" and sys.argv[3:4] == ["attachment"]:
                from service.pdf_regions import read_pdf

                result = bounded(read_pdf(data, settings, complete=True))
            else:
                result = bounded(chunks(sys.argv[1], data, settings))
            print(json.dumps([entry.model_dump(exclude_none=True) for entry in result]))
    except ImportError:
        print(json.dumps("dependency_missing"))
    except Exception as exc:  # noqa: BLE001 - never disclose parser messages or untrusted strings
        safe = {
            "unsafe_article",
            "encrypted",
            "no_text",
            "unresolved_cells",
            "image_sequence",
            "parser_limit",
            "ocr_missing",
            "ocr_failed",
            "ocr_disabled",
        }
        print(
            json.dumps(
                str(exc)
                if isinstance(exc, ValueError) and str(exc) in safe
                else "invalid_file"
            )
        )
    finally:
        if os.environ.get("REPORT_RSS") == "1":
            try:
                size = peak_rss_bytes()
            except (OSError, ValueError, IndexError):
                size = 0
            sys.stdout.flush()
            sys.stdout.buffer.write(b"\x1e" + str(size).encode("ascii"))
