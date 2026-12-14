"""Follow the EPUB reading order in memory. Never open external resources."""

from collections.abc import Iterator
from functools import partial
from urllib.parse import unquote
from zipfile import ZipFile

from service import web_content, web_tree
from service.blocks import Chunk
from service.packages import part, valid_path
from service.text_sources import decode

CONTAINER = "{urn:oasis:names:tc:opendocument:xmlns:container}"
OPF = "{http://www.idpf.org/2007/opf}"


def xhtml(text: str) -> Iterator[Chunk]:
    yield from web_content.content(web_tree.xhtml(text))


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
    if (
        len(package.findall(OPF + "manifest")) != 1
        or len(package.findall(OPF + "spine")) != 1
    ):
        raise ValueError("invalid_file")
    items = {}
    sheets: set[str] = set()
    for item in package.findall(OPF + "manifest/" + OPF + "item"):
        key = item.attrib["id"]
        if key in items:
            raise ValueError("invalid_file")
        items[key] = item
        if item.get("media-type") == "text/css":
            href = local(item.attrib["href"])
            sheets.add(f"{base}/{href}" if base else href)
    order = package.findall(OPF + "spine/" + OPF + "itemref")
    if not order or len(order) > 500:
        raise ValueError("parser_limit" if order else "invalid_file")
    seen = set()
    chapter = 0
    size = 0
    # Only an explicitly declared local stylesheet may affect a chapter.
    # Cache it by package path, never resolve a URL or access the host.
    cached: dict[str, str] = {}

    def stylesheet(relative: str, href: str) -> str:
        nonlocal size
        directory = relative.rpartition("/")[0]
        name = local(href)
        key = f"{directory}/{name}" if directory else name
        if key not in sheets:
            raise ValueError("invalid_file")
        if key not in cached:
            size += archive.getinfo(key).file_size
            if size > 262144:
                raise ValueError("parser_limit")
            cached[key] = decode(archive.read(key))
        return cached[key]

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
        chapter += 1
        tree = web_tree.xhtml(decode(archive.read(path)), partial(stylesheet, path))
        yield from web_content.content(tree, chapter)
