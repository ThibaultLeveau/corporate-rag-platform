"""Read local DITA topics without expanding conrefs, maps or external DTDs."""

import re
from collections.abc import Iterator
from xml.etree.ElementTree import Element

from service.blocks import Chunk
from service.segments import Block, split
from service.text_sources import structured

TOPICS = {
    "dita",
    "topic",
    "reference",
    "task",
    "concept",
    "troubleshooting",
    "glossentry",
    "glossgroup",
    "learningContent",
    "learningOverview",
}
SKIP = {
    "svg",
    "mxfile",
    "mxGraphModel",
    "script",
    "style",
    "metadata",
    "prolog",
    "draft-comment",
    "required-cleanup",
    "data",
    "foreign",
    "unknown",
    "object",
    "indexterm",
}
LINES = {
    "p",
    "cmd",
    "step",
    "substep",
    "li",
    "section",
    "shortdesc",
    "info",
    "stepresult",
    "result",
    "note",
    "example",
    "row",
    "strow",
    "codeblock",
    "pre",
    "screen",
    "topicref",
    "topichead",
    "topicgroup",
    "dlentry",
    "dt",
    "dd",
}
PREFORMATTED = {"codeblock", "pre", "screen"}


def topic(text: str, fmt: str) -> Iterator[Chunk]:
    root = structured(text)
    if root.tag.split("}")[-1] not in (TOPICS if fmt == "dita" else {"map", "bookmap"}):
        raise ValueError("invalid_file")
    section = None
    content: list[str] = []

    def flush() -> Iterator[Chunk]:
        joined = "".join(content)
        content.clear()
        if joined.strip():
            yield from split(Block(joined.strip(), section))

    def line_break() -> None:
        if content and not content[-1].endswith("\n"):
            content.append("\n")

    def visit(node: Element, depth: int, preserve: bool = False) -> Iterator[Chunk]:
        nonlocal section
        if depth > 64:
            raise ValueError("parser_limit")
        name = node.tag.split("}")[-1]
        if name in SKIP or node.get("processing-role") == "resource-only":
            return
        preserve = (
            preserve
            or name in PREFORMATTED
            or node.get("{http://www.w3.org/XML/1998/namespace}space") == "preserve"
        )
        heading = name in ("title", "navtitle", "mainbooktitle")
        if heading:
            yield from flush()
        elif name in LINES:
            line_break()
        elif name in ("entry", "stentry"):
            content.append(" | ")
        if name in ("topicref", "topichead", "topicgroup") and node.get("navtitle"):
            content.append(node.attrib["navtitle"] + "\n")

        def add(value: str | None) -> None:
            if value and (preserve or value.strip() or "\n" not in value):
                content.append(value if preserve else re.sub(r"\s+", " ", value))

        add(node.text)
        for child in node:
            yield from visit(child, depth + 1, preserve)
            add(child.tail)
        if heading:
            section = "".join(content).strip() or None
            line_break()
        if name in LINES:
            line_break()

    yield from visit(root, 1)
    yield from flush()
