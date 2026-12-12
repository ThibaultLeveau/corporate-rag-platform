"""Parser subprocess. Reads stdin only, never follows relationships or runs content."""

import io
import json
import re
import resource
import sys
import zipfile
from collections.abc import Iterator

from defusedxml.ElementTree import fromstring
from pypdf import PdfReader

MAX_CHARS = 160000
MAX_PASSAGES = 400
type Part = tuple[int | None, str | None, str]


def pdf(data: bytes) -> Iterator[Part]:
    reader = PdfReader(io.BytesIO(data), strict=False)
    if reader.is_encrypted:
        raise ValueError("encrypted")
    if len(reader.pages) > 300:
        raise ValueError("parser_limit")
    for number, page in enumerate(reader.pages, 1):
        yield number, None, page.extract_text()


def docx(data: bytes) -> Iterator[Part]:
    namespace = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        files = archive.infolist()
        if (
            len(files) > 1500
            or sum(f.file_size for f in files) > 32 * 1024**2
            or any("vbaproject" in f.filename.lower() or f.flag_bits & 1 for f in files)
        ):
            raise ValueError("parser_limit")
        types = fromstring(archive.read("[Content_Types].xml"), forbid_dtd=True)
        if not any(
            item.get("ContentType")
            == "application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"
            and item.get("PartName") == "/word/document.xml"
            for item in types
        ):
            raise ValueError("invalid_file")
        doc = fromstring(archive.read("word/document.xml"), forbid_dtd=True)
        if doc.tag != namespace + "document":
            raise ValueError("invalid_file")
        section = None
        paragraphs: list[str] = []
        for paragraph in doc.iter(namespace + "p"):
            content = "".join(
                node.text or "" for node in paragraph.iter(namespace + "t")
            )
            style = paragraph.find(f"{namespace}pPr/{namespace}pStyle")
            if style is not None and (
                style.get(namespace + "val") or ""
            ).lower().startswith(("heading", "titre")):
                yield None, section, "\n".join(paragraphs)
                paragraphs = []
                section = content[:160]
            paragraphs.append(content)
        yield None, section, "\n".join(paragraphs)


def plain(data: bytes, markdown: bool) -> Iterator[Part]:
    body = data.decode("utf-8-sig")
    if re.search(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", body):
        raise ValueError("invalid_file")
    for part in re.split(r"(?m)(?=^#{1,6} )", body) if markdown else [body]:
        title = re.match(r"^#{1,6} (.+)", part) if markdown else None
        yield None, title[1][:160] if title else None, part


def split(parts: Iterator[Part]) -> list[Part]:
    result: list[Part] = []
    total = 0
    for page, section, raw in parts:
        body = raw.strip()
        total += len(body)
        if total > MAX_CHARS or "\0" in body:
            raise ValueError("parser_limit")
        while body:
            end = min(len(body), 550)
            if end < len(body):
                end = (
                    max(body.rfind("\n", 310, end), body.rfind(" ", 310, end), 0) or end
                )
            result.append((page, section, body[:end]))
            if len(result) > MAX_PASSAGES:
                raise ValueError("parser_limit")
            body = body[max(0, end - 55) :].lstrip() if end < len(body) else ""
    if not result:
        raise ValueError("no_text")
    return result


def parse(fmt: str, data: bytes) -> list[Part]:
    if fmt == "pdf":
        return split(pdf(data))
    if fmt == "docx":
        return split(docx(data))
    return split(plain(data, fmt == "md"))


if __name__ == "__main__":
    resource.setrlimit(resource.RLIMIT_CPU, (8, 9))
    if sys.platform == "linux":
        resource.setrlimit(resource.RLIMIT_AS, (512 * 1024**2,) * 2)

    def restrict(event: str, args: tuple[object, ...]) -> None:
        if event.startswith(("socket.", "subprocess.", "os.exec", "os.system")):
            raise PermissionError

    sys.addaudithook(restrict)
    try:
        print(json.dumps(parse(sys.argv[1], sys.stdin.buffer.read(8388609))))
    except Exception as exc:  # noqa: BLE001 - isolated parser or worker failure boundary
        safe = {"encrypted", "no_text", "parser_limit"}
        print(
            json.dumps(
                str(exc)
                if isinstance(exc, ValueError) and str(exc) in safe
                else "invalid_file"
            )
        )
