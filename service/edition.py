"""Self-contained Markdown originals. Only alt text reaches retrieval and inference."""

import base64
import hashlib
import io
import re
from bisect import bisect_right
from collections.abc import Iterator
from urllib.parse import urlsplit

from markdown_it import MarkdownIt
from markdown_it.token import Token
from PIL import Image, ImageOps
from pydantic import BaseModel, Field

from service.article_structure import MAX_BLOCKS, Kind, Span
from service.blocks import Chunk
from service.segments import Block, Row, bounded, cells, clean, split

MAX_IMAGES = 12
IMAGE_BYTES = 2 * 1024**2
MAX_SOURCE = 120000
INTERNAL = re.compile(r"internal/[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}")
REFERENCE = re.compile(r"!\[([^\[\]\\\r\n]{1,160})\]\(media/([0-9a-f]{64})\)")
INLINE = re.compile(
    r"!\[([^\[\]\\\r\n]{1,160})\]\(data:image/png;base64,([A-Za-z0-9+/=]+)\)"
)


def normalize(data: bytes) -> bytes:
    if len(data) > IMAGE_BYTES:
        raise ValueError("parser_limit")
    with Image.open(io.BytesIO(data), formats=["PNG", "JPEG", "WEBP"]) as opened:
        if (
            opened.width * opened.height > 12000000
            or max(opened.size) > 12000
            or getattr(opened, "is_animated", False)
        ):
            raise ValueError("parser_limit")
        picture = ImageOps.exif_transpose(opened).convert("RGBA")
    picture.thumbnail((1920, 1920), Image.Resampling.LANCZOS)
    picture.info.clear()
    out = io.BytesIO()
    picture.save(out, format="PNG")
    if out.tell() > IMAGE_BYTES:
        raise ValueError("parser_limit")
    return out.getvalue()


def pack(source: str, images: dict[str, bytes]) -> bytes:
    if len(source) > MAX_SOURCE or re.search(r"(?i)data\s*:\s*image", source):
        raise ValueError("unsafe_article")
    total = len(source.encode())
    count = 0

    def replace(match: re.Match[str]) -> str:
        nonlocal total, count
        raw = images.get(match[2])
        count += 1
        if (
            not raw
            or hashlib.sha256(raw).hexdigest() != match[2]
            or not match[1].strip()
            or count > MAX_IMAGES
        ):
            raise ValueError("unsafe_article")
        total += ((len(raw) + 2) // 3) * 4
        if total > 8388608:
            raise ValueError("parser_limit")
        return f"![{match[1]}](data:image/png;base64,{base64.b64encode(raw).decode()})"

    return REFERENCE.sub(replace, source).encode()


def unpack(data: bytes) -> tuple[str, dict[str, bytes]]:
    images: dict[str, bytes] = {}

    def replace(match: re.Match[str]) -> str:
        raw = base64.b64decode(match[2], validate=True)
        if not raw.startswith(b"\x89PNG\r\n\x1a\n") or len(raw) > IMAGE_BYTES:
            raise ValueError("invalid_file")
        digest = hashlib.sha256(raw).hexdigest()
        images[digest] = raw
        return f"![{match[1]}](media/{digest})"

    source = INLINE.sub(replace, data.decode())
    if len(source) > MAX_SOURCE or len(images) > MAX_IMAGES:
        raise ValueError("parser_limit")
    return source, images


class Portable(BaseModel):
    source: str = Field(max_length=MAX_SOURCE)
    size: int = Field(ge=1, le=8388608)
    spans: list[Span] = Field(max_length=MAX_BLOCKS)
    images: list[str] = Field(max_length=MAX_IMAGES)


def portable(data: bytes) -> Portable:
    # A standalone file may only supply its own assets. Never resolve a raw
    # draft reference against a working copy or fetch an external resource.
    if REFERENCE.search(data.decode("utf-8-sig")):
        raise ValueError("unsafe_article")
    source, original = unpack(data.removeprefix(b"\xef\xbb\xbf"))
    if sum(1 for _ in REFERENCE.finditer(source)) > MAX_IMAGES:
        raise ValueError("parser_limit")
    clean(source)
    images: dict[str, bytes] = {}
    replacements: dict[str, str] = {}
    for digest, content in original.items():
        raw = normalize(content)
        new = hashlib.sha256(raw).hexdigest()
        images[new] = raw
        replacements[digest] = new
    source = REFERENCE.sub(lambda m: f"![{m[1]}](media/{replacements[m[2]]})", source)
    normalized = pack(source, images)
    bounded(chunks(normalized))
    return Portable(
        source=source,
        size=max(len(data), len(normalized)),
        spans=outline(source),
        images=[base64.b64encode(raw).decode() for raw in images.values()],
    )


def inline(tokens: list[Token], images: dict[str, bytes]) -> str:
    parts = []
    skip_until = 0
    for index, token in enumerate(tokens):
        if index < skip_until:
            continue
        if token.type == "html_inline" and token.content == "<br>":
            parts.append("\n")
            continue
        if token.type == "html_inline":
            raise ValueError("unsafe_article")
        if token.type == "link_open":
            link = str(token.attrGet("href"))
            if INTERNAL.fullmatch(link):
                # The destination stays opaque, even inside a heading or a
                # table cell. The anchor must not contain a title or a label.
                if (
                    token.attrGet("title") is not None
                    or index + 2 >= len(tokens)
                    or tokens[index + 1].type != "text"
                    or tokens[index + 1].content != "↗"
                    or tokens[index + 2].type != "link_close"
                ):
                    raise ValueError("unsafe_article")
                skip_until = index + 3
                continue
            url = urlsplit(link)
            if (
                url.scheme != "https"
                or not url.hostname
                or url.username is not None
                or "\\" in link
                or len(link) > 2048
            ):
                raise ValueError("unsafe_article")
        elif token.type == "image":
            src = str(token.attrGet("src"))
            if (
                not src.startswith("media/")
                or src[6:] not in images
                or not token.content.strip()
            ):
                raise ValueError("unsafe_article")
            parts.append(token.content)
        elif token.type in {"text", "code_inline"}:
            parts.append(token.content)
        elif token.type in {"hardbreak", "softbreak"}:
            parts.append("\n")
    return "".join(parts).strip()


def parser() -> MarkdownIt:
    # Inspect HTML tokens to reject them. Never render HTML in the parser.
    return MarkdownIt("commonmark", {"html": True, "maxNesting": 20}).enable(
        ["table", "strikethrough"]
    )


def link_count(data: bytes) -> int:
    # Count references in the parsed publication, never URLs embedded in
    # code samples. Only the integer leaves the sandbox.
    raw, _ = unpack(data)
    return sum(
        1
        for token in parser().parse(clean(raw))
        if token.type == "inline"
        for child in token.children or []
        if child.type == "link_open" and INTERNAL.fullmatch(str(child.attrGet("href")))
    )


def outline(raw: str) -> list[Span]:
    """Record top-level boundaries without normalizing the original source."""
    if len(raw) > MAX_SOURCE:
        raise ValueError("parser_limit")
    starts = [0, *(match.end() for match in re.finditer(r"\r\n?|\n", raw))]
    marks: list[tuple[int, Kind, int | None]] = []
    kinds: dict[str, Kind] = {
        "heading_open": "heading",
        "bullet_list_open": "list",
        "ordered_list_open": "list",
        "table_open": "table",
        "blockquote_open": "quote",
        "fence": "code",
        "code_block": "code",
        "hr": "rule",
    }
    for token in parser().disable("inline").parse(clean(raw)):
        if token.level or token.nesting < 0 or not token.map:
            continue
        kind = kinds.get(token.type, "paragraph")
        level = int(token.tag[1:]) if kind == "heading" else None
        start = starts[token.map[0]] if marks else 0
        marks.append((start, kind, level))
        if len(marks) > MAX_BLOCKS:
            raise ValueError("parser_limit")
    if raw and not marks:
        marks.append((0, "paragraph", None))
    result: list[Span] = []
    for i, (start, kind, level) in enumerate(marks):
        end = marks[i + 1][0] if i + 1 < len(marks) else len(raw)
        if kind == "paragraph" and REFERENCE.fullmatch(raw[start:end].strip()):
            kind = "image"
        result.append(Span(start=start, end=end, kind=kind, level=level))
    return result


def section_chunks(
    lines: list[tuple[int, str]], section: str | None
) -> Iterator[Chunk]:
    # Preserve the ranking text and window boundaries. A continuation can start
    # inside a later paragraph of the same section, even after a forced cut.
    offsets: list[int] = []
    cursor = 0
    for _, line in lines:
        offsets.append(cursor)
        cursor += len(line) + 2
    body = "\n\n".join(line for _, line in lines)
    for chunk in split(Block(body, section)):
        offset = chunk.fragment.start if chunk.fragment else 0
        index = bisect_right(offsets, offset) - 1
        yield chunk.model_copy(update={"article_index": lines[index][0]})


def chunks(data: bytes) -> Iterator[Chunk]:
    raw, images = unpack(data)
    source = clean(raw)
    if re.search(r"(?i)\]\(\s*(?:javascript|vbscript|file|data)\s*:", source):
        raise ValueError("unsafe_article")
    md = parser()
    lines: list[tuple[int, str]] = []
    position = -1
    section = None
    heading = False
    rows: list[Row] = []
    table = False
    for token in md.parse(source):
        if token.level == 0 and token.nesting >= 0 and token.map:
            position += 1
            if position >= MAX_BLOCKS:
                raise ValueError("parser_limit")
        if token.type == "html_block":
            raise ValueError("unsafe_article")
        if token.type in {"heading_open", "table_open"}:
            if lines:
                yield from section_chunks(lines, section)
                lines = []
            heading = token.type == "heading_open"
            table = token.type == "table_open"
        elif token.type == "tr_open":
            rows.append((len(rows) + 1, {}))
        elif token.type == "table_close":
            for chunk in cells(rows, section):
                yield chunk.model_copy(update={"article_index": position})
            table = False
            rows = []
        elif token.type == "inline":
            value = inline(token.children or [], images)
            if table:
                row = rows[-1][1]
                row[len(row) + 1] = value
            elif value:
                if heading:
                    section = value[:120]
                lines.append((position, value))
            heading = False
        elif token.type in {"fence", "code_block"} and token.content.strip():
            lines.append((position, token.content.strip()))
    if lines:
        yield from section_chunks(lines, section)
