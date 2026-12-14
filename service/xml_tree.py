"""Read bounded XML with physical source lines. Do not fetch a schema or expand markup."""

import re
from collections import Counter
from dataclasses import dataclass, field
from xml.sax import SAXException
from xml.sax.handler import ContentHandler
from xml.sax.xmlreader import AttributesNSImpl

from defusedxml.common import DefusedXmlException
from defusedxml.expatreader import DefusedExpatParser

DRAWINGS = {"svg", "mxfile", "mxGraphModel"}
HIDDEN = {
    "script",
    "style",
    "metadata",
    "prolog",
    "draft-comment",
    "required-cleanup",
    "del",
    "deleted",
    "foreign",
    "object",
    "iframe",
    "template",
    "comment",
    "comments",
}
XML = "http://www.w3.org/XML/1998/namespace"
UNSAFE = re.compile(
    r"[\x80-\x9f\u00ad\u061c\u200b\u200e\u200f\u202a-\u202e\u2066-\u2069\ufeff]"
)


def hidden(props: dict[str, str]) -> bool:
    values = {k.lower(): v.strip().lower() for k, v in props.items()}
    if any(k.startswith("on") and len(k) > 2 for k in values):
        raise ValueError("invalid_file")
    if (
        "hidden" in values
        or values.get("aria-hidden") == "true"
        or values.get("processing-role") == "resource-only"
        or values.get("display") == "none"
        or values.get("visibility") in ("hidden", "collapse")
        or values.get("visible") in ("false", "0", "no")
    ):
        return True
    if "opacity" in values and not re.fullmatch(r"1(?:\.0+)?", values["opacity"]):
        return True
    if "style" in values:
        if re.fullmatch(
            r"(display\s*:\s*none|visibility\s*:\s*hidden)\s*;?", values["style"]
        ):
            return True
        raise ValueError("invalid_file")
    return False


@dataclass
class Element:
    tag: str
    props: dict[str, str]
    address: str
    start: int
    end: int
    preserve: bool
    has_base: bool = False
    parts: list["str | Element"] = field(default_factory=list)
    children: Counter[str] = field(default_factory=Counter)


class Tree(ContentHandler):
    def __init__(self, reader: DefusedExpatParser) -> None:
        super().__init__()
        self.reader = reader
        self.stack: list[Element | None] = []
        self.root: Element | None = None
        self.count = 0

    def startElementNS(
        self, name: tuple[str | None, str], qname: str | None, attrs: AttributesNSImpl
    ) -> None:
        self.count += 1
        if self.count > 20000 or len(self.stack) >= 64 or len(attrs) > 64:
            raise ValueError("parser_limit")
        parent = self.stack[-1] if self.stack else None
        if self.stack and not parent:
            self.stack.append(None)
            return
        ns, tag = name
        if ns == "http://www.w3.org/2001/XInclude" or (
            not parent
            and (
                tag.lower() == "html"
                or ns in ("http://www.w3.org/2000/svg", "http://www.w3.org/1999/xhtml")
            )
        ):
            raise ValueError("invalid_file")
        if ns and (not ns.isprintable() or "{" in ns or "}" in ns or UNSAFE.search(ns)):
            raise ValueError("invalid_file")
        # Use the expanded name, independent of prefix rebinding. Invisible
        # siblings still count toward the position in the original file.
        qualified = f"Q{{{ns}}}{tag}" if ns else tag
        if len(qualified) > 300:
            raise ValueError("parser_limit")
        index = 1
        if parent:
            parent.children[qualified] += 1
            index = parent.children[qualified]
        props = {key: value for (uri, key), value in attrs.items() if not uri}
        if (
            tag in DRAWINGS
            or tag.lower() in HIDDEN
            or hidden(props)
            or any(
                hidden({local: value}) for (uri, local), value in attrs.items() if uri
            )
        ):
            self.stack.append(None)
            return
        space = attrs.get((XML, "space"), None)
        if space not in (None, "default", "preserve"):
            raise ValueError("invalid_file")
        preserve = space == "preserve" if space else bool(parent and parent.preserve)
        line = self.reader.getLineNumber() or 1
        item = Element(
            tag,
            props,
            f"{qualified}[{index}]",
            line,
            line,
            preserve,
            has_base=(XML, "base") in attrs,
        )
        if parent:
            parent.parts.append(item)
        else:
            self.root = item
        self.stack.append(item)

    def endElementNS(self, name: tuple[str | None, str], qname: str | None) -> None:
        item = self.stack.pop()
        if item:
            item.end = self.reader.getLineNumber() or item.start

    def characters(self, content: str) -> None:
        if self.stack and (item := self.stack[-1]):
            if UNSAFE.search(content):
                raise ValueError("invalid_file")
            item.parts.append(content)

    def processingInstruction(self, target: str, data: str) -> None:
        raise ValueError("invalid_file")


def read(raw: str) -> Element:
    if len(raw) > 1_000_000:
        raise ValueError("parser_limit")
    text = raw.replace("\r\n", "\n").replace("\r", "\n")
    if text.count("\n") >= 50000:
        raise ValueError("parser_limit")
    if UNSAFE.search(text):
        raise ValueError("invalid_file")
    reader = DefusedExpatParser(namespaceHandling=True, forbid_dtd=True)
    tree = Tree(reader)
    reader.setContentHandler(tree)
    try:
        reader.feed(text)
        reader.close()
    except (SAXException, DefusedXmlException) as exc:
        raise ValueError("invalid_file") from exc
    if not tree.root:
        raise ValueError("invalid_file")
    return tree.root
