"""Isolated subprocess. Parse only bytes from stdin and approved package parts."""

import configparser
import csv
import io
import json
import re
import resource
import sys
import tomllib
from collections.abc import Iterator
from pathlib import Path
from typing import get_args

from pypdf import PdfReader

# -I omits the repository from sys.path. Add only this trusted module root.
if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from service import markup, odf, ooxml
from service.blocks import PACKAGES, Chunk, FileType
from service.packages import office_package
from service.segments import Block, Row, bounded, cells, clean, split


def pdf(data: bytes) -> Iterator[Chunk]:
    reader = PdfReader(io.BytesIO(data), strict=False)
    if reader.is_encrypted:
        raise ValueError("encrypted")
    if len(reader.pages) > 300:
        raise ValueError("parser_limit")
    for number, page in enumerate(reader.pages, 1):
        yield from split(Block(page.extract_text(), page=number))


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


def plain(text: str, fmt: str) -> Iterator[Chunk]:
    if fmt == "md":
        for segment in re.split(r"(?m)(?=^#{1,6} )", text):
            heading = re.match(r"^#{1,6} (.+)", segment)
            yield from split(Block(segment, heading[1] if heading else None))
        return
    if fmt == "json":
        json.loads(text)
    elif fmt == "jsonl":
        for line in text.splitlines():
            if line.strip():
                json.loads(line)
    elif fmt == "toml":
        tomllib.loads(text)
    elif fmt == "ini":
        configparser.ConfigParser(interpolation=None).read_string(text)
    # Source code, logs, YAML and plain text are never compiled or executed.
    yield from split(Block(text, line=None if fmt == "txt" else 1))


def chunks(fmt: str, data: bytes) -> Iterator[Chunk]:
    if fmt not in get_args(FileType) or not data or len(data) > 8388608:
        raise ValueError("invalid_file")
    if fmt == "pdf":
        yield from pdf(data)
    elif fmt in PACKAGES:
        with office_package(data) as archive:
            if fmt in odf.MEDIA:
                yield from odf.open_document(archive, fmt)
            else:
                yield from ooxml.open_xml(archive, fmt)
    elif fmt == "eml":
        yield from markup.mail(data)
    else:
        text = clean(data.decode("utf-8-sig"))
        if fmt in ("csv", "tsv"):
            yield from cells(delimited(text, fmt))
        elif fmt in ("html", "htm"):
            yield from markup.html(text)
        elif fmt in ("xml", "dita", "ditamap"):
            yield from markup.xml(text, fmt)
        else:
            yield from plain(text, fmt)


def parse(fmt: str, data: bytes) -> list[Chunk]:
    return bounded(chunks(fmt, data))


if __name__ == "__main__":
    resource.setrlimit(resource.RLIMIT_CPU, (8, 9))
    if sys.platform == "linux":
        resource.setrlimit(resource.RLIMIT_AS, (512 * 1024**2,) * 2)

    def restrict(event: str, args: tuple[object, ...]) -> None:
        if event.startswith(("socket.", "subprocess.", "os.exec", "os.system")):
            raise PermissionError

    sys.addaudithook(restrict)
    try:
        result = parse(sys.argv[1], sys.stdin.buffer.read(8388609))
        print(json.dumps([entry.model_dump(exclude_none=True) for entry in result]))
    except Exception as exc:  # noqa: BLE001 - never disclose parser messages or untrusted strings
        safe = {"encrypted", "no_text", "parser_limit"}
        print(
            json.dumps(
                str(exc)
                if isinstance(exc, ValueError) and str(exc) in safe
                else "invalid_file"
            )
        )
