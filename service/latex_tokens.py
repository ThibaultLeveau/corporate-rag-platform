"""Bounded passive token stream. Never expand control sequences or read files."""

import re
from dataclasses import dataclass

LEXEME = re.compile(
    r"\\[a-zA-Z]+|\\[^\n]|%[^\n]*(?:\n[ \t]*)?|[ \t]+|\n|[a-zA-Z0-9]+|."
)
NAME = re.compile(r"[a-zA-Z0-9:_.-]{1,120}")
OPTIONS = re.compile(r"[a-zA-Z0-9,=.:_ +\-]{0,256}")
PACKAGES = frozenset(
    [
        "amsmath",
        "amssymb",
        "amsfonts",
        "mathtools",
        "fontenc",
        "inputenc",
        "babel",
        "geometry",
        "lmodern",
        "textcomp",
        "microtype",
        "hyperref",
        "graphicx",
        "enumitem",
    ]
)
CLASSES = {"article", "report", "book"}


@dataclass(frozen=True, slots=True)
class Token:
    value: str
    line: int


def tokens(text: str) -> list[Token]:
    if len(text) > 1_000_000:
        raise ValueError("parser_limit")
    if "^^" in text:
        raise ValueError("invalid_file")
    result: list[Token] = []
    line = 1
    depth = 0
    for hit in LEXEME.finditer(text):
        value = hit[0]
        if not value.startswith("%"):
            depth += int(value == "{") - int(value == "}")
            if depth < 0 or value == "\\":
                raise ValueError("invalid_file")
            if depth > 32 or len(result) >= 100_000:
                raise ValueError("parser_limit")
            result.append(Token(value, line))
        line += value.count("\n")
    if depth or not result:
        raise ValueError("invalid_file")
    return result


class Reader:
    def __init__(self, text: str) -> None:
        self.parts = tokens(text)
        self.index = 0

    def peek(self) -> str:
        return self.parts[self.index].value if self.index < len(self.parts) else ""

    def pop(self) -> str:
        if not self.peek():
            raise ValueError("invalid_file")
        self.index += 1
        return self.parts[self.index - 1].value

    def take(self, word: str) -> bool:
        if self.peek() != word:
            return False
        self.index += 1
        return True

    def expect(self, word: str) -> None:
        if self.pop() != word:
            raise ValueError("invalid_file")

    def skip(self) -> None:
        while self.peek().isspace():
            self.index += 1

    def until(self, stop: str) -> str:
        value = []
        while not self.take(stop):
            value.append(self.pop())
        return "".join(value)

    def name(self) -> str:
        self.skip()
        self.expect("{")
        value = self.until("}")
        if not NAME.fullmatch(value):
            raise ValueError("invalid_file")
        return value

    def options(self) -> None:
        self.skip()
        if self.take("["):
            if not OPTIONS.fullmatch(self.until("]")):
                raise ValueError("invalid_file")
            self.skip()

    def package(self) -> None:
        self.options()
        self.expect("{")
        names = self.until("}").split(",")
        if not all(name.strip() in PACKAGES for name in names):
            raise ValueError("invalid_file")

    def space(self) -> bool:
        """Consume spacing and indicate a paragraph break."""
        lines = 0
        while self.peek().isspace():
            lines += int(self.pop() == "\n")
        return lines > 1
