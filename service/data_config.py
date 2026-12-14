"""Locate settings in the source and verify them against a complete inert parse."""

import configparser
import re
import tomllib
from collections.abc import Iterator
from datetime import date, time
from decimal import Decimal, InvalidOperation

from service.data_sources import Address, Value, depth, key, quoted
from service.segments import MAX_PASSAGES


def ini(text: str) -> Iterator[Value]:
    reader = configparser.ConfigParser(
        interpolation=None, inline_comment_prefixes=("#", ";")
    )
    try:
        reader.read_string(text)
    except configparser.Error:
        raise ValueError("invalid_file") from None
    sections = set(reader.sections())
    section = ""
    fields: list[tuple[str, str, int, int]] = []
    indent = -1
    for i, raw in enumerate(text.split("\n"), 1):
        line = re.split(r"(?<=\s)[;#]", raw, 1)[0].strip()
        if not line or line.startswith((";", "#")):
            continue
        spaces = len(raw) - len(raw.lstrip())
        if indent >= 0 and spaces > indent:
            group, label, first, _ = fields[-1]
            fields[-1] = group, label, first, i
            continue
        if line.startswith("["):
            if not re.fullmatch(r"\[[^\[\]]+\]", line):
                raise ValueError("invalid_file")
            section = key(line[1:-1])
            if section == reader.default_section or section not in sections:
                raise ValueError("invalid_file")
            indent = -1
        else:
            name = key(re.split(r"[:=]", line, 1)[0].strip())
            if not reader.has_option(section, name):
                raise ValueError("invalid_file")
            fields.append((section, name, i, i))
            indent = spaces
    if sum(len(reader.options(s)) for s in reader.sections()) != len(fields):
        raise ValueError("invalid_file")
    for group, label, first, last in fields:
        yield Value(
            (group, label), quoted(reader.get(group, label, raw=True)), first, last
        )


def leaves(value: object, path: Address) -> Iterator[tuple[Address, str]]:
    depth(path)
    if isinstance(value, dict):
        for name, element in value.items():
            if not isinstance(name, str):
                raise TypeError("invalid_file")
            yield from leaves(element, (*path, key(name)))
    elif isinstance(value, list):
        for i, item in enumerate(value):
            yield from leaves(item, (*path, i))
    elif isinstance(value, str):
        yield path, quoted(value)
    elif isinstance(value, bool):
        yield path, str(value).lower()
    elif isinstance(value, (date, time)):
        yield path, value.isoformat()
    elif isinstance(value, int) or isinstance(value, Decimal) and value.is_finite():
        yield path, str(value)
    else:
        raise ValueError("invalid_file")


def table_path(line: str, counts: dict[Address, int]) -> Address:
    # Each table header names one chain. Follow the active array-of-tables
    # indices as TOML does for subsequent nested headers.
    node: object = tomllib.loads(line)
    path: Address = ()
    while isinstance(node, dict) and node:
        name, node = next(iter(node.items()))
        if not isinstance(name, str):
            raise TypeError("invalid_file")
        path = (*path, key(name))
        if isinstance(node, list):
            counts[path] = counts.get(path, -1) + 1
        if path in counts:
            path = (*path, counts[path])
        depth(path)
    return path


def assignments(text: str) -> Iterator[Value]:
    # Validate the entire document first. Reading statements separately
    # recovers their line spans, which tomllib does not expose.
    expected = dict(leaves(tomllib.loads(text, parse_float=Decimal), ()))
    if len(expected) > MAX_PASSAGES:
        raise ValueError("parser_limit")
    counts: dict[Address, int] = {}
    path: Address = ()
    lines = text.split("\n")
    pos = 0
    while pos < len(lines):
        line = lines[pos].strip()
        pos += 1
        if not line or line.startswith("#"):
            continue
        if line.startswith("["):
            path = table_path(line, counts)
            continue
        start = pos
        while True:
            try:
                entry = tomllib.loads(
                    "\n".join(lines[start - 1 : pos]), parse_float=Decimal
                )
                break
            except tomllib.TOMLDecodeError:
                if pos - start >= 63:
                    raise ValueError("parser_limit") from None
                if pos == len(lines):
                    raise
                pos += 1
        for address, scalar in leaves(entry, path):
            if expected.pop(address, None) != scalar:
                raise ValueError("invalid_file")
            yield Value(address, scalar, start, pos)
    if expected:
        raise ValueError("invalid_file")


def toml(text: str) -> Iterator[Value]:
    try:
        yield from assignments(text)
    except (tomllib.TOMLDecodeError, InvalidOperation):
        raise ValueError("invalid_file") from None
