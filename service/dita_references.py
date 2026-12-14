"""Read local DITA pointers in isolation. Never open a path from the document."""

import hashlib
import re
import unicodedata
from urllib.parse import unquote
from uuid import UUID

from pydantic import Field

from service.blocks import Source
from service.dita_tree import NAME, NAVIGATION, SKIP, TOPICS, read_tree
from service.xml_tree import Element


class Reference(Source):
    source: list[str] = Field(min_length=1, max_length=64)
    path: str = Field(max_length=1400)
    fragment: str = Field(max_length=257)
    key: str = Field(max_length=128, default="")
    defines: list[str] = Field(max_length=32, default_factory=list)


def descend(parent: str, part: str) -> str:
    return hashlib.sha256(bytes.fromhex(parent) + part.encode()).hexdigest()


def address(batch: UUID, path: str) -> list[str]:
    # The receipt may be erased before a worker runs. Retain the batch root
    # and a one-way digest per ancestor for ../, never a copy of the path.
    result = [hashlib.sha256(batch.bytes).hexdigest()]
    for part in path.split("/"):
        result.append(descend(result[-1], part))
    return result


def resolve(base: list[str], path: str) -> str | None:
    if not path:
        return base[-1]
    result = base[:-1]
    for part in path.split("/"):
        if part == "..":
            if len(result) <= 1:
                return None
            result.pop()
        elif part != ".":
            result.append(descend(result[-1], part))
    return result[-1]


def decode(value: str) -> str | None:
    # Decode once. Reserved characters may not become delimiters through
    # encoding. Dot segments must be explicit, never percent encoded.
    if (
        not value
        or value.strip() != value
        or len(value) > 4200
        or re.search(r"%(?![0-9a-f]{2})|%(?:2f|5c|2e|25)", value, flags=re.IGNORECASE)
    ):
        return None
    try:
        decoded = unicodedata.normalize("NFC", unquote(value, errors="strict"))
    except UnicodeError:
        return None
    if any(c in ":\\?#%" or not c.isprintable() for c in decoded):
        return None
    return decoded


def local(value: str, topic: str) -> tuple[str, str] | None:
    raw, sep, frag = value.partition("#")
    path = decode(raw) if raw else ""
    if path is None or len(path) > 1400:
        return None
    if path and (
        not path.lower().endswith((".dita", ".ditamap"))
        or len(path.split("/")) > 32
        or any(not p or p.strip() != p for p in path.split("/"))
    ):
        return None
    fragment = decode(frag) if sep else ""
    if fragment is None or not (path or fragment):
        return None
    if fragment.startswith("./"):
        if path or not topic:
            return None
        fragment = topic + fragment[1:]
    if fragment and (
        fragment.count("/") > 1
        or not all(NAME.fullmatch(p) for p in fragment.split("/"))
    ):
        return None
    return path, fragment


def pointer(node: Element, source: list[str], topic: str) -> Reference | None:
    props = node.props
    if "conaction" in props or "conrefend" in props:
        return None
    reuse = "conref" in props or "conkeyref" in props
    if not reuse and node.tag not in NAVIGATION | {"xref", "link"}:
        return None
    key = props.get("conkeyref" if reuse else "keyref")
    if key is not None:
        parts = key.split("/")
        if len(parts) > 2 or not all(NAME.fullmatch(part) for part in parts):
            return None
        return Reference(
            source=source,
            path="",
            fragment=parts[1] if len(parts) > 1 else "",
            key=parts[0],
        )
    target = local(props.get("conref" if reuse else "href", ""), topic)
    if target is None:
        return None
    names = (
        props.get("keys", "").split() if node.tag in NAVIGATION and not reuse else []
    )
    if len(names) > 32 or any(not NAME.fullmatch(name) for name in names):
        names = []
    return Reference(source=source, path=target[0], fragment=target[1], defines=names)


def read(raw: str, fmt: str) -> list[Reference]:
    root = read_tree(raw, fmt)
    result: list[Reference] = []

    def visit(node: Element, parents: list[str], topic: str) -> None:
        props = node.props
        if (
            node.has_base
            or "keyscope" in props
            or "copy-to" in props
            or props.get("scope", "local") != "local"
            or props.get("format", "dita") not in {"dita", "ditamap"}
            or node.tag in SKIP
            or node.tag in {"topicmeta", "titlealts"}
            or any(c.split("/")[-1] in SKIP for c in props.get("class", "").split())
        ):
            return
        if node.tag in TOPICS:
            topic = props.get("id", "")
        path = [*parents, node.address]
        item = pointer(node, parents if node.tag in {"xref", "link"} else path, topic)
        if item:
            if len(result) >= 512 or sum(map(len, item.source)) > 1024:
                raise ValueError("parser_limit")
            result.append(item)
        if {"conref", "conkeyref", "conaction"} & props.keys():
            return
        for part in node.parts:
            if isinstance(part, Element):
                visit(part, path, topic)

    visit(root, [], "")
    return result
