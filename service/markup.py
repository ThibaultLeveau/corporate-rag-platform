"""Static text only. Never resolve DITA references, MIME attachments or HTML URLs."""

import re
from collections.abc import Iterator
from email import policy
from email.parser import BytesParser
from html.parser import HTMLParser
from xml.etree.ElementTree import Element

from defusedxml.ElementTree import fromstring

from service.blocks import Chunk
from service.segments import Block, clean, split

BLOCKS = {
    "div",
    "p",
    "li",
    "br",
    "hr",
    "section",
    "tr",
    "article",
    "pre",
    "blockquote",
    "dd",
    "dt",
}
HEADINGS = {"h1", "h2", "h3", "h4", "h5", "h6"}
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
    "form",
    "nav",
}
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


class StaticHtml(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[tuple[str | None, list[str]]] = [(None, [])]
        self.skip: list[str] = []
        self.title: list[str] | None = None
        self.tags = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.tags += 1
        props = dict(attrs)
        style = re.sub(r"\s", "", props.get("style") or "").lower()
        if (
            self.skip
            or tag in IGNORE
            or "hidden" in props
            or props.get("aria-hidden") == "true"
            or "display:none" in style
            or "visibility:hidden" in style
        ):
            if tag not in VOID:
                self.skip.append(tag)
            return
        if tag in HEADINGS:
            self.title = []
        if tag in BLOCKS:
            self.parts[-1][1].append("\n")
        if tag in ("td", "th"):
            self.parts[-1][1].append(" | ")

    def handle_endtag(self, tag: str) -> None:
        if self.skip:
            if self.skip[-1] == tag:
                self.skip.pop()
            return
        if tag in HEADINGS and self.title is not None:
            heading = "".join(self.title).strip()
            self.parts.append((heading, [heading, "\n"]))
            self.title = None
        elif tag in BLOCKS:
            self.parts[-1][1].append("\n")

    def handle_data(self, data: str) -> None:
        if self.skip:
            return
        target = self.title if self.title is not None else self.parts[-1][1]
        target.append(re.sub(r"\s+", " ", data))


def html(text: str, subject: str | None = None) -> Iterator[Chunk]:
    parser = StaticHtml()
    parser.feed(text)
    parser.close()
    if not parser.tags:
        raise ValueError("invalid_file")
    for title, lines in parser.parts:
        content = "\n".join(
            line.strip() for line in "".join(lines).splitlines() if line.strip()
        )
        if content:
            yield from split(
                Block((subject + "\n" if subject else "") + content, title or subject)
            )


def mail(data: bytes) -> Iterator[Chunk]:
    message = BytesParser(policy=policy.default).parsebytes(data)
    if message.defects or not any(
        name in message for name in ("from", "to", "subject", "message-id")
    ):
        raise ValueError("invalid_file")
    if sum(1 for _ in message.walk()) > 100:
        raise ValueError("parser_limit")
    part = message.get_body(preferencelist=("plain", "html"))
    if part is None or part.get_filename() or part.is_attachment():
        raise ValueError("no_text")
    payload = part.get_content()
    if not isinstance(payload, str) or "\ufffd" in payload:
        raise ValueError("invalid_file")
    subject = clean(str(message.get("subject", ""))).strip()[:160]
    if part.get_content_type() == "text/html":
        yield from html(payload, subject)
    elif payload.strip():
        yield from split(
            Block((subject + "\n" if subject else "") + payload, subject or None)
        )


DRAWINGS = {"svg", "mxfile", "mxGraphModel"}


def xml(text: str) -> Iterator[Chunk]:
    root = fromstring(text, forbid_dtd=True)
    # Never route a diagram through the generic XML text walker:
    # inactive or covered labels require the visual evidence checks.
    if root.tag.split("}")[-1] in DRAWINGS:
        raise ValueError("invalid_file")
    for n in root.iter():
        if n.tag.split("}")[-1] in DRAWINGS:
            tail = n.tail
            n.clear()
            n.tail = tail
    section = None
    paragraphs: list[str] = []

    def walk(node: Element, depth: int) -> Iterator[Chunk]:
        nonlocal section, paragraphs
        if depth > 64:
            raise ValueError("parser_limit")
        name = node.tag.split("}")[-1]
        if name in {
            "script",
            "style",
            "metadata",
            "prolog",
            "draft-comment",
            "required-cleanup",
        }:
            return
        if name in {"title", "navtitle"}:
            yield from split(Block(" ".join(paragraphs), section))
            section = " ".join(node.itertext()).strip()
            paragraphs = [section]
            return
        if node.get("navtitle"):
            paragraphs.append(node.attrib["navtitle"])
        if node.text and node.text.strip():
            paragraphs.append(name + " " + node.text.strip())
        for child in node:
            yield from walk(child, depth + 1)
            if child.tail and child.tail.strip():
                paragraphs.append(child.tail.strip())

    yield from walk(root, 0)
    yield from split(Block(" ".join(paragraphs), section))
