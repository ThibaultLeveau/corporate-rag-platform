"""Follow the current Visio package relationships in tab order."""

import posixpath
import re
from dataclasses import dataclass
from xml.etree.ElementTree import Element
from zipfile import ZipFile

from service.packages import part, valid_path

V = "{http://schemas.microsoft.com/office/visio/2011/1/core}"
R = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
REL = "http://schemas.microsoft.com/visio/2010/relationships/"
PACKAGE = "{http://schemas.openxmlformats.org/package/2006/"
TYPES = PACKAGE + "content-types}"
LINKS = PACKAGE + "relationships}"
MEDIA = "application/vnd.ms-visio."
MAX_PAGES = 64


def ident(node: Element, name: str = "ID") -> str:
    value = node.attrib[name]
    if not re.fullmatch(r"0|[1-9][0-9]{0,9}", value):
        raise ValueError("invalid_file")
    return value


def one(node: Element, tag: str) -> Element:
    items = node.findall(V + tag)
    if len(items) != 1:
        raise ValueError("invalid_file")
    return items[0]


def index(root: Element, tag: str) -> dict[str, Element]:
    result: dict[str, Element] = {}
    for node in root.findall(V + tag):
        key = ident(node)
        if key in result:
            raise ValueError("invalid_file")
        result[key] = node
    return result


def types(archive: ZipFile) -> dict[str, str]:
    found: dict[str, str] = {}
    for item in part(archive, "[Content_Types].xml", TYPES + "Types"):
        content = item.attrib["ContentType"]
        if any(
            key in content.lower()
            for key in ("macroenabled", "vbaproject", "activex", "oleobject")
        ):
            raise ValueError("invalid_file")
        if item.tag == TYPES + "Default":
            continue
        name = item.attrib["PartName"].removeprefix("/")
        if item.tag != TYPES + "Override" or not valid_path(name) or name in found:
            raise ValueError("invalid_file")
        found[name] = content
    return found


def target(folder: str, raw: str) -> str:
    name = posixpath.normpath(posixpath.join(folder, raw))
    if (
        not raw
        or not valid_path(name.lstrip("/"))
        or any(c in raw for c in "%?#:")
        or raw.startswith("//")
        or "\\" in raw
        or name.startswith("../")
    ):
        raise ValueError("invalid_file")
    return name.lstrip("/")


@dataclass(frozen=True)
class Link:
    kind: str
    path: str


def relationships(archive: ZipFile) -> dict[str, dict[str, Link]]:
    result: dict[str, dict[str, Link]] = {}
    for path in archive.namelist():
        if "/embeddings/" in path.casefold() or path.casefold().endswith(
            (".vba", ".exe", ".dll")
        ):
            raise ValueError("invalid_file")
        if not path.endswith(".rels"):
            continue
        folder, leaf = posixpath.split(path[:-5])
        base, directory = posixpath.split(folder)
        if directory != "_rels" or not leaf and path != "_rels/.rels":
            raise ValueError("invalid_file")
        owner = posixpath.join(base, leaf)
        links: dict[str, Link] = {}
        for item in part(archive, path, LINKS + "Relationships"):
            key = item.attrib["Id"]
            kind = item.attrib["Type"]
            if (
                item.tag != LINKS + "Relationship"
                or not key
                or key in links
                or item.get("TargetMode", "Internal") != "Internal"
                or any(
                    x in kind.casefold()
                    for x in ("macro", "vba", "oleobject", "activex", "hyperlink")
                )
            ):
                raise ValueError("invalid_file")
            links[key] = Link(kind, target(base, item.attrib["Target"]))
        result[owner] = links
    return result


class Package:
    def __init__(self, archive: ZipFile) -> None:
        self.archive = archive
        self.types = types(archive)
        self.rels = relationships(archive)
        document = self.single("", "document")
        doc = self.read(document, "drawing.main", "VisioDocument")
        settings = doc.findall(V + "DocumentSettings")
        if len(settings) > 1:
            raise ValueError("invalid_file")
        self.defaults = settings[0].attrib if settings else {}
        style_sets = doc.findall(V + "StyleSheets")
        if len(style_sets) > 1:
            raise ValueError("invalid_file")
        self.styles = index(style_sets[0], "StyleSheet") if style_sets else {}
        self.colors: dict[str, str] = {"0": "#000000", "1": "#ffffff"}
        for item in doc.findall(V + "Colors/" + V + "ColorEntry"):
            self.colors[ident(item, "IX")] = item.attrib["RGB"]
        self.pages = self.entries(document, "Page")
        if not self.pages or len(self.pages) > MAX_PAGES:
            raise ValueError("parser_limit" if self.pages else "invalid_file")
        self.masters: dict[str, tuple[Element, str]] = {}
        if self.targets(document, "masters"):
            self.masters = self.entries(document, "Master")
        self.loaded: dict[str, Element] = {}

    def targets(self, base: str, kind: str) -> dict[str, str]:
        return {
            key: link.path
            for key, link in self.rels.get(base, {}).items()
            if link.kind == REL + kind
        }

    def single(self, base: str, kind: str) -> str:
        choices = self.targets(base, kind)
        if len(choices) != 1:
            raise ValueError("invalid_file")
        return next(iter(choices.values()))

    def read(self, name: str, kind: str, tag: str) -> Element:
        if (
            not name.startswith("visio/")
            or self.types.get(name) != MEDIA + kind + "+xml"
        ):
            raise ValueError("invalid_file")
        root = part(self.archive, name, V + tag)
        for i, node in enumerate(root.iter()):
            if i >= 100000 or len(node.attrib) > 128:
                raise ValueError("parser_limit")
            if node.tag in {
                V + "ForeignData",
                V + "EventList",
                V + "DataRecordSets",
            } or (
                node.tag == V + "Section"
                and node.get("N") in {"Action", "Actions", "Hyperlink"}
            ):
                raise ValueError("invalid_file")
        return root

    def entries(self, document: str, tag: str) -> dict[str, tuple[Element, str]]:
        kind = tag.lower()
        base = self.single(document, kind + "s")
        listing = self.read(base, kind + "s", tag + "s")
        paths = self.targets(base, kind)
        used = set()
        found = {}
        for key, node in index(listing, tag).items():
            ref = one(node, "Rel").attrib[R + "id"]
            path = paths[ref]
            if path in used or not path.startswith("visio/" + kind + "s/"):
                raise ValueError("invalid_file")
            used.add(path)
            found[key] = (node, path)
        return found

    def master(self, page: str, key: str) -> Element:
        path = self.masters[key][1]
        if path not in self.targets(page, "master").values():
            raise ValueError("invalid_file")
        if key not in self.loaded:
            body = self.read(path, "master", "MasterContents")
            shape = one(one(body, "Shapes"), "Shape")
            if (
                shape.get("Type") != "Shape"
                or shape.find(V + "Shapes") is not None
                or "Master" in shape.attrib
            ):
                raise ValueError("invalid_file")
            self.loaded[key] = shape
        return self.loaded[key]
