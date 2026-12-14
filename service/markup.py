"""Legacy Outlook HTML body reader. Never fetch linked resources."""

import re
from collections.abc import Iterator
from html.parser import HTMLParser

from service.blocks import Chunk
from service.segments import Block, split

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
