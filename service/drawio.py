"""Bounded Draw.io page decoding. No embedded assets, links or actions."""

import re
from base64 import b64decode
from collections.abc import Iterator
from urllib.parse import unquote_to_bytes
from xml.etree.ElementTree import Element
from zlib import decompressobj
from zlib import error as CompressionError

from defusedxml.ElementTree import fromstring

from service import diagrams, drawio_graph
from service.blocks import INLINE_SIZE, Chunk, Region

PAGES = 64
ELEMENTS = 16384


def xml(data: bytes) -> Element:
    text = data.decode("utf-8-sig")
    if re.search(r"<\?(?!xml\s)", text):
        raise ValueError("invalid_file")
    return fromstring(text, forbid_dtd=True)


def decode(payload: str, remaining: int) -> tuple[Element, int]:
    if remaining <= 0:
        raise ValueError("parser_limit")
    decoder = decompressobj(-15)
    try:
        # max_length=0 is unlimited. Never flush a partially decoded stream.
        escaped = decoder.decompress(b64decode(payload, validate=True), remaining + 1)
    except CompressionError:
        raise ValueError("invalid_file") from None
    if len(escaped) > remaining:
        raise ValueError("parser_limit")
    if (
        not decoder.eof
        or decoder.unused_data
        or decoder.unconsumed_tail
        or not escaped.isascii()
        or re.search(rb"%(?![0-9A-Fa-f]{2})", escaped)
    ):
        raise ValueError("invalid_file")
    return xml(unquote_to_bytes(escaped)), len(escaped)


def pages(data: bytes) -> list[Element]:
    if len(data) > INLINE_SIZE:
        raise ValueError("parser_limit")
    root = xml(data)
    if root.tag == "mxGraphModel":
        models = [root]
    elif root.tag == "mxfile":
        if len(root) > PAGES:
            raise ValueError("parser_limit")
        if (
            not len(root)
            or (root.text or "").strip()
            or root.get("compressed", "false") not in {"true", "false"}
        ):
            raise ValueError("invalid_file")
        models = []
        ids: set[str] = set()
        remaining = INLINE_SIZE
        for page in root:
            if page.tag != "diagram" or (page.tail or "").strip():
                raise ValueError("invalid_file")
            ident = page.get("id")
            if ident is not None:
                if not ident or ident in ids:
                    raise ValueError("invalid_file")
                ids.add(ident)
            content = (page.text or "").strip()
            if len(page) == 1 and not content and not (page[0].tail or "").strip():
                model = page[0]
            elif not len(page) and content:
                model, used = decode(content, remaining)
                remaining -= used
            else:
                raise ValueError("invalid_file")
            models.append(model)
    else:
        raise ValueError("invalid_file")
    count = 0
    for model in models:
        if model.tag != "mxGraphModel" or len(model) != 1 or model[0].tag != "root":
            raise ValueError("invalid_file")
        if len(model[0]) > 4096:
            raise ValueError("parser_limit")
        for node in model.iter():
            count += 1
            if count > ELEMENTS or len(node.attrib) > 64:
                raise ValueError("parser_limit")
            if (
                (node.text or "").strip()
                or (node.tail or "").strip()
                or any(
                    k.lower().startswith("on")
                    or k in {"link", "href", "src", "backgroundImage", "image"}
                    for k in node.attrib
                )
                or node.get("placeholders", "0") != "0"
            ):
                raise ValueError("invalid_file")
    return models


def chunks(data: bytes) -> Iterator[Chunk]:
    work = 0
    for number, model in enumerate(pages(data), 1):
        scene = drawio_graph.read(model)
        work += scene.cost()
        if work > diagrams.MAX_WORK:
            raise ValueError("parser_limit")
        yield from scene.chunks(number)


def preview(data: bytes, number: int, region: Region) -> bytes:
    models = pages(data)
    if not 1 <= number <= len(models):
        raise ValueError("invalid_file")
    return drawio_graph.read(models[number - 1]).preview(region)
