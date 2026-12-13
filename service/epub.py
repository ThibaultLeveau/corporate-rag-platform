"""Follow the EPUB reading order in memory. Never open external resources."""

from collections.abc import Iterator
from urllib.parse import unquote
from xml.etree import ElementTree
from zipfile import ZipFile

from service import markup
from service.blocks import Chunk
from service.packages import part, valid_path
from service.text_sources import decode, structured

CONTAINER = "{urn:oasis:names:tc:opendocument:xmlns:container}"
OPF = "{http://www.idpf.org/2007/opf}"
XHTML = "{http://www.w3.org/1999/xhtml}"


def xhtml(text: str) -> Iterator[Chunk]:
    root = structured(text, xhtml=True)
    if root.tag != XHTML + "html":
        raise ValueError("invalid_file")
    title = (root.findtext(XHTML + "head/" + XHTML + "title") or "").strip()[:160]
    body = root.find(XHTML + "body")
    if body is None:
        raise ValueError("invalid_file")
    # Keep the HTML reader's rule set for hidden and active markup. Exclude
    # foreign XML namespaces rather than accepting arbitrary embedded payloads.
    for node in body.iter():
        node.tag = node.tag.removeprefix(XHTML)
        for child in list(node):
            if not child.tag.startswith(XHTML):
                node.remove(child)
    for chunk in markup.html(
        ElementTree.tostring(body, encoding="unicode", method="html")
    ):
        yield (
            chunk
            if chunk.section or not title
            else chunk.model_copy(update={"section": title})
        )


def local(href: str) -> str:
    path = unquote(href, errors="strict")
    if not valid_path(path) or "?" in path or "#" in path or path.endswith("/"):
        raise ValueError("invalid_file")
    return path


def chapters(archive: ZipFile) -> Iterator[Chunk]:
    first = archive.infolist()[0]
    if (
        first.filename != "mimetype"
        or first.compress_type != 0
        or archive.read(first) != b"application/epub+zip"
    ):
        raise ValueError("invalid_file")
    if "META-INF/encryption.xml" in archive.namelist():
        raise ValueError("encrypted")
    root = part(archive, "META-INF/container.xml", CONTAINER + "container")
    books = root.findall(CONTAINER + "rootfiles/" + CONTAINER + "rootfile")
    if len(books) != 1 or books[0].get("media-type") != "application/oebps-package+xml":
        raise ValueError("invalid_file")
    filename = local(books[0].attrib["full-path"])
    base = filename.rpartition("/")[0]
    package = part(archive, filename, OPF + "package")
    items = {}
    for item in package.findall(OPF + "manifest/" + OPF + "item"):
        key = item.attrib["id"]
        if key in items:
            raise ValueError("invalid_file")
        items[key] = item
    order = package.findall(OPF + "spine/" + OPF + "itemref")
    if not order or len(order) > 500:
        raise ValueError("parser_limit" if order else "invalid_file")
    seen = set()
    for ref in order:
        item = items[ref.attrib["idref"]]
        props = item.get("properties", "").split()
        if ref.get("linear") == "no" or "nav" in props:
            continue
        if item.get("media-type") != "application/xhtml+xml":
            raise ValueError("invalid_file")
        relative = local(item.attrib["href"])
        path = f"{base}/{relative}" if base else relative
        if path in seen:
            raise ValueError("invalid_file")
        seen.add(path)
        yield from xhtml(decode(archive.read(path)))
