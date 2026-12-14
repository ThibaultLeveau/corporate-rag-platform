"""Bounded HTML and namespace-aware XHTML trees with original source lines."""

from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from html.parser import HTMLParser
from xml.sax import SAXException
from xml.sax.handler import ContentHandler
from xml.sax.xmlreader import AttributesNSImpl

from defusedxml.expatreader import DefusedExpatParser

from service import web_styles
from service.blocks import INLINE_SIZE
from service.text_sources import PUBLIC

XHTML = "http://www.w3.org/1999/xhtml"
VOID = {
    "area",
    "base",
    "br",
    "col",
    "embed",
    "hr",
    "img",
    "input",
    "link",
    "meta",
    "param",
    "source",
    "track",
    "wbr",
}
IGNORE = {
    "head",
    "script",
    "style",
    "object",
    "iframe",
    "embed",
    "svg",
    "mxfile",
    "mxgraphmodel",
    "canvas",
    "template",
    "noscript",
    "rp",
    "slot",
    "form",
    "nav",
    "del",
    "s",
    "strike",
    "audio",
    "video",
    "foreign",
    "title",
    "textarea",
    "button",
    "select",
    "option",
    "datalist",
}
OPTIONAL = {
    "html",
    "head",
    "body",
    "p",
    "li",
    "dt",
    "dd",
    "tr",
    "th",
    "td",
    "thead",
    "tbody",
    "tfoot",
    "colgroup",
}
PARAGRAPH_BREAKS = {
    "address",
    "article",
    "aside",
    "blockquote",
    "div",
    "dl",
    "fieldset",
    "footer",
    "form",
    "h1",
    "h2",
    "h3",
    "h4",
    "h5",
    "h6",
    "header",
    "hr",
    "main",
    "menu",
    "nav",
    "ol",
    "p",
    "pre",
    "section",
    "table",
    "ul",
}


@dataclass
class Text:
    value: str
    line: int


@dataclass
class Element:
    tag: str
    attrs: dict[str, str]
    start: int
    end: int
    children: list["Element|Text"] = field(default_factory=list)
    visible: bool = True

    def elements(self) -> Iterator["Element"]:
        return (c for c in self.children if isinstance(c, Element))

    def mark(
        self, rules: web_styles.Visibility, path: tuple[web_styles.Names, ...] = ()
    ) -> None:
        current = (*path, web_styles.names(self.tag, self.attrs))
        if (
            self.tag in IGNORE
            or rules.excluded(self.attrs, current)
            or (self.tag == "dialog" and "open" not in self.attrs)
        ):
            self.visible = False
            return
        if self.tag == "details" and "open" not in self.attrs:
            summary = next((c for c in self.elements() if c.tag == "summary"), None)
            self.children = [summary] if summary else []
        for child in self.elements():
            child.mark(rules, current)


class Document:
    def __init__(self) -> None:
        self.root = Element("root", {}, 1, 1)
        self.stack = [self.root]
        self.count = 0
        self.text_length = 0
        self.text_nodes = 0
        self.styles: list[Element] = []

    def push(self, tag: str, props: dict[str, str], line: int) -> None:
        self.count += 1
        if self.count > 16000 or len(self.stack) > 64 or len(props) > 128:
            raise ValueError("parser_limit")
        node = Element(tag, props, line, line)
        if tag in {"style", "link"}:
            self.styles.append(node)
        self.stack[-1].children.append(node)
        self.stack.append(node)

    def pop(self, line: int) -> None:
        if len(self.stack) < 2:
            raise ValueError("invalid_file")
        node = self.stack.pop()
        node.end = max(line, node.start)

    def text(self, data: str, line: int) -> None:
        if data:
            self.text_length += len(data)
            self.text_nodes += 1
            if self.text_length > 1_000_000 or self.text_nodes > 64000:
                raise ValueError("parser_limit")
            self.stack[-1].children.append(Text(data, line))

    def finish(self, stylesheet: Callable[[str], str] | None) -> Element:
        if not self.count or len(self.stack) != 1:
            raise ValueError("invalid_file")
        styles: list[str] = []
        for item in self.styles:
            if len(styles) >= 64:
                raise ValueError("parser_limit")
            if item.tag == "style":
                if any(item.elements()):
                    raise ValueError("invalid_file")
                styles.append(
                    "".join(c.value for c in item.children if isinstance(c, Text))
                )
            elif "stylesheet" in item.attrs.get("rel", "").lower().split():
                if not stylesheet:
                    raise ValueError("invalid_file")
                styles.append(stylesheet(item.attrs["href"]))
        self.root.mark(web_styles.Visibility.load(styles))
        return self.root


class Html(HTMLParser):
    def __init__(self, tree: Document) -> None:
        super().__init__(convert_charrefs=True)
        self.tree = tree

    def implied(self) -> None:
        # Selectors may hide descendants of optional containers supplied
        # by an HTML browser. Keep source coordinates on the real children.
        parent = self.tree.root
        for tag in ("html", "body"):
            named = [c for c in parent.elements() if c.tag == tag]
            if len(named) > 1:
                raise ValueError("invalid_file")
            if named:
                if any(
                    c is not named[0] and c.tag not in IGNORE | VOID
                    for c in parent.elements()
                ):
                    raise ValueError("invalid_file")
                parent = named[0]
            else:
                implied = Element(tag, {}, 1, self.getpos()[0], parent.children)
                parent.children = [implied]
                parent = implied

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        line = self.getpos()[0]
        props = {key: value or "" for key, value in attrs}
        if len(props) != len(attrs):
            raise ValueError("invalid_file")
        previous = self.tree.stack[-1].tag
        if (previous == "p" and tag in PARAGRAPH_BREAKS) or (previous, tag) == (
            "head",
            "body",
        ):
            self.tree.pop(line - 1)
        if self.tree.stack[-1].tag in {"th", "td"} and tag in {"th", "td", "tr"}:
            self.tree.pop(line - 1)
        if self.tree.stack[-1].tag == tag and tag in {"li", "tr"}:
            self.tree.pop(line - 1)
        if tag == "tr" and self.tree.stack[-1].tag == "table":
            self.tree.push("tbody", {}, line)
        self.tree.push(tag, props, line)
        if tag in VOID:
            self.tree.pop(line)

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag not in VOID:
            raise ValueError("invalid_file")
        self.handle_starttag(tag, attrs)

    def handle_endtag(self, tag: str) -> None:
        line = self.getpos()[0]
        while self.tree.stack[-1].tag != tag and self.tree.stack[-1].tag in OPTIONAL:
            self.tree.pop(line)
        if self.tree.stack[-1].tag != tag:
            raise ValueError("invalid_file")
        self.tree.pop(line)

    def handle_data(self, data: str) -> None:
        self.tree.text(data, self.getpos()[0])

    def handle_decl(self, decl: str) -> None:
        if decl.strip().lower() != "doctype html":
            raise ValueError("invalid_file")

    def handle_pi(self, data: str) -> None:
        raise ValueError("invalid_file")


def html(text: str) -> Element:
    # Preserve large uploads with long ignored comments. Limit the text
    # actually stored in the tree separately from the input size.
    if len(text) > INLINE_SIZE:
        raise ValueError("parser_limit")
    tree = Document()
    reader = Html(tree)
    reader.feed(text)
    reader.close()
    while tree.stack[-1].tag in OPTIONAL:
        tree.pop(reader.getpos()[0])
    reader.implied()
    return tree.finish(None)


class Xhtml(ContentHandler):
    def __init__(self, tree: Document, reader: DefusedExpatParser) -> None:
        super().__init__()
        self.tree = tree
        self.reader = reader

    def startElementNS(
        self, name: tuple[str | None, str], qname: str | None, attrs: AttributesNSImpl
    ) -> None:
        namespace, tag = name
        if namespace != XHTML:
            tag = "foreign"
        elif tag != tag.lower():
            raise ValueError("invalid_file")
        props = {key: value for (ns, key), value in attrs.items() if not ns}
        self.tree.push(tag, props, self.reader.getLineNumber() or 1)

    def endElementNS(self, name: tuple[str | None, str], qname: str | None) -> None:
        self.tree.pop(self.reader.getLineNumber() or 1)

    def characters(self, content: str) -> None:
        self.tree.text(content, self.reader.getLineNumber() or 1)

    def processingInstruction(self, target: str, data: str) -> None:
        raise ValueError("invalid_file")


def xhtml(text: str, stylesheet: Callable[[str], str] | None = None) -> Element:
    if len(text) > 1_000_000:
        raise ValueError("parser_limit")
    declaration = PUBLIC.match(text)
    if declaration:
        if declaration[2] != "html" or (
            declaration[3] and "W3C//DTD XHTML" not in declaration[3]
        ):
            raise ValueError("invalid_file")
        # Never pass a DTD to Expat. Preserve its physical lines.
        text = (
            declaration[1]
            + "\n" * text.count("\n", declaration.end(1), declaration.end())
            + text[declaration.end() :]
        )
    tree = Document()
    reader = DefusedExpatParser(namespaceHandling=True, forbid_dtd=True)
    reader.setContentHandler(Xhtml(tree, reader))
    try:
        reader.feed(text)
        reader.close()
    except SAXException as exc:
        raise ValueError("invalid_file") from exc
    root = tree.finish(stylesheet)
    page = next(root.elements())
    if page.tag != "html" or sum(c.tag == "body" for c in page.elements()) != 1:
        raise ValueError("invalid_file")
    return root
