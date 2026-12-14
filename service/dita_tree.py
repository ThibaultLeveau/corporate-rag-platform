"""Bounded DITA topics and navigation maps. Never load an external definition."""

import re
from collections.abc import Iterator

from service.text_sources import PUBLIC
from service.xml_tree import HIDDEN, UNSAFE, Element, read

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
MAPS = {"map", "bookmap"}
NAVIGATION = {
    "topicref",
    "topichead",
    "topicgroup",
    "mapref",
    "chapter",
    "part",
    "appendix",
    "keydef",
}
SKIP = HIDDEN | {
    "data",
    "data-about",
    "unknown",
    "indexterm",
    "index-base",
    "foreign",
    "related-links",
    "resourceid",
    "image",
    "svg-container",
    "keywords",
    "audience",
    "author",
    "publisher",
    "reltable",
    "ditavalref",
    "draft-comment",
}
NAME = re.compile(r"[^\W\d][\w.-]{0,127}")


def omitted(item: Element) -> bool:
    # Specializations advertise their base classes as whitespace-separated
    # tokens. A local extension may still be a draft comment or metadata.
    bases = {part.split("/")[-1] for part in item.props.get("class", "").split()}
    return (
        item.tag in SKIP
        or bool(SKIP & bases)
        or bool({"conref", "conkeyref", "conaction"} & item.props.keys())
    )


def children(item: Element) -> Iterator[Element]:
    for child in item.parts:
        if isinstance(child, Element) and not omitted(child):
            yield child


def read_tree(raw: str, fmt: str) -> Element:
    text = raw.replace("\r\n", "\n").replace("\r", "\n")
    declaration = PUBLIC.match(text)
    if declaration:
        if "OASIS//DTD DITA" not in (declaration[3] or ""):
            raise ValueError("invalid_file")
        # Strip the public declaration before SAX sees it, retaining all
        # physical line breaks for the citation.
        text = (
            declaration[1]
            + "\n" * text.count("\n", declaration.end(1), declaration.end())
            + text[declaration.end() :]
        )
    root = read(text)
    if (declaration and root.tag != declaration[2]) or root.tag not in (
        TOPICS if fmt == "dita" else MAPS
    ):
        raise ValueError("invalid_file")
    topics: set[str] = set()

    def check(node: Element, local: set[str]) -> None:
        if (
            node.address.startswith("Q{")
            or (fmt == "dita" and node.tag in MAPS | NAVIGATION)
            or (fmt == "ditamap" and node.tag in TOPICS)
        ):
            raise ValueError("invalid_file")
        topic = node.tag in TOPICS and node.tag != "dita"
        if topic:
            local = set()
        label = node.props.get("id")
        if label is not None:
            seen = topics if topic else local
            if not NAME.fullmatch(label) or label in seen:
                raise ValueError("invalid_file")
            seen.add(label)
        if any(UNSAFE.search(v) for v in node.props.values()):
            raise ValueError("invalid_file")
        for child in children(node):
            check(child, local)

    check(root, set())
    return root
