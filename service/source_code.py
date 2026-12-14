"""Read local syntax trees. No runtime, project configuration or dependency resolution."""

import re
from bisect import bisect_left
from collections.abc import Iterator
from importlib import import_module

from tree_sitter import Language, Node, Parser

from service.blocks import Chunk, Lines, Section
from service.formats import GRAMMARS, ProgramType
from service.segments import MAX_CHARS, MAX_PASSAGES, Block, clean, split

FUNCTIONS = {
    "function_definition",
    "function_declaration",
    "method_definition",
    "method_declaration",
    "function_item",
    "method",
    "singleton_method",
    "generator_function_declaration",
}
COMMENTS = {
    "comment",
    "block_comment",
    "line_comment",
    "doc_comment",
    "marginalia",
    "hash_bang_line",
    "shebang",
    "uninterpreted",
}
UNSAFE = re.compile(
    r"[\x80-\x9f\u00ad\u061c\u200b\u200e\u200f\u2028-\u202e\u2066-\u2069\ufeff]"
)


def grammar(fmt: ProgramType) -> Language:
    # Each module is a pinned wheel selected exclusively by the static registry.
    loader = {"ts": "language_typescript", "tsx": "language_tsx", "php": "language_php"}
    package = import_module("tree_sitter_" + GRAMMARS[fmt])
    capsule = getattr(package, loader.get(fmt, "language"), None)
    if not callable(capsule):
        raise TypeError("Unavailable source grammar")
    return Language(capsule())


def declaration(node: Node, fmt: ProgramType) -> Node | None:
    if node.type in FUNCTIONS:
        return node
    if fmt == "css" and node.type == "rule_set":
        return node
    if fmt == "sql" and node.type == "statement":
        return node
    if node.type in ("decorated_definition", "export_statement"):
        inner = node.child_by_field_name("definition") or node.child_by_field_name(
            "declaration"
        )
        if inner and inner.type in FUNCTIONS:
            return inner
    if fmt in ("js", "ts", "tsx", "jsx") and node.type == "variable_declarator":
        value = node.child_by_field_name("value")
        if value and value.type in ("arrow_function", "function_expression"):
            return node
    return None


def identifier(node: Node, fmt: ProgramType) -> Node | None:
    if node.type == "rule_set":
        return next((x for x in node.named_children if x.type == "selectors"), None)
    if fmt == "sql":
        # A statement with multiple projected terms has no single alias.
        for kind in ("select", "select_expression", "term"):
            choices = [x for x in node.named_children if x.type == kind]
            if len(choices) != 1:
                return None
            node = choices[0]
        return node.child_by_field_name("alias")
    if fmt in ("c", "cpp", "h"):
        while (child := node.child_by_field_name("declarator")) is not None:
            node = child
        return (
            node
            if node.type in ("identifier", "field_identifier", "qualified_identifier")
            else None
        )
    return node.child_by_field_name("name")


def regions(
    root: Node, data: bytearray, fmt: ProgramType
) -> Iterator[tuple[int, int, Node | None]]:
    if root.has_error:
        raise ValueError("invalid_file")
    if root.descendant_count > 60000:
        raise ValueError("parser_limit")
    stack = [(root, 0)]
    end = 0
    while stack:
        node, depth = stack.pop()
        if depth > 100:
            raise ValueError("parser_limit")
        start, stop = node.start_byte, node.end_byte
        if node.type in COMMENTS or node.type.endswith("_comment"):
            # Preserve byte offsets and newlines, even in a multibyte comment.
            data[start:stop] = re.sub(rb"[^\n]", b" ", data[start:stop])
            continue
        if (fmt == "php" and node.type == "text") or (
            node.type == "preproc_arg" and re.search(rb"//|/\*", data[start:stop])
        ):
            raise ValueError("invalid_file")
        # Visit nested code to erase its comments, but never emit overlapping
        # chunks for functions defined inside an outer declaration.
        if start >= end and (unit := declaration(node, fmt)) is not None:
            if start > end:
                yield end, start, None
            yield start, stop, identifier(unit, fmt)
            end = stop
        stack.extend((child, depth + 1) for child in reversed(node.named_children))
    if end < len(data):
        yield end, len(data), None


def chunks(raw: str, extension: str) -> Iterator[Chunk]:
    fmt = next((key for key in GRAMMARS if key == extension), None)
    if (
        fmt is None
        or UNSAFE.search(raw)
        or raw.lstrip().startswith(
            ("%PDF-", "%!PS-Adobe-", "{\\rtf", "<!DOCTYPE", "<html", "PK\x03\x04")
        )
    ):
        raise ValueError("invalid_file")
    if len(raw) > 2 * MAX_CHARS:
        raise ValueError("parser_limit")
    source = raw.replace("\r\n", "\n").replace("\r", "\n")
    # These translations run before tokenization and can change comment boundaries.
    if (fmt == "java" and re.search(r"\\u+[0-9a-fA-F]{4}", source)) or (
        fmt in ("c", "h", "cpp") and re.search(r"\\\n|\?\?/", source)
    ):
        raise ValueError("invalid_file")
    data = bytearray(source.encode())
    breaks = [m.start() for m in re.finditer(rb"\n", data)]
    if len(breaks) >= 50000:
        raise ValueError("parser_limit")
    root = Parser(grammar(fmt)).parse(bytes(data)).root_node
    # Finish comment removal before reading any name or excerpt.
    ranges = list(regions(root, data, fmt))
    count = 0
    for start, end, label in ranges:
        part = data[start:end]
        content = part.strip()
        if not content.strip(b" \n\t;{}") or content == b"<?php":
            continue
        count += 1
        if count > MAX_PASSAGES:
            raise ValueError("parser_limit")
        first = bisect_left(breaks, start + len(part) - len(part.lstrip())) + 1
        name = (
            clean(data[label.start_byte : label.end_byte].decode()).strip()
            if label
            else ""
        )
        if len(name) > 160 or not name.isprintable():
            name = ""
        anchor = Section(
            block=count,
            heading=0,
            path=[name] if name else [],
            role="code",
            program=fmt,
            lines=Lines(start=first, end=first + content.count(b"\n")),
        )
        code = re.sub(r"[ \t]+\n", "\n", content.decode())
        for chunk in split(Block(code, name or None)):
            yield chunk.model_copy(update={"location": anchor})
