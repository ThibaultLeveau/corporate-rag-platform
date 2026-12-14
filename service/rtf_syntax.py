"""Tokenize RTF including counted binary runs before inspecting any destinations."""

import re
from dataclasses import dataclass, field

TOKEN = re.compile(
    rb"\\(?:([a-zA-Z]{1,32})(-?[0-9]{1,9})? ?|'([a-fA-F0-9]{2})|([^a-zA-Z']))|([{}])|([^\\{}\r\n]+)|[\r\n]+"
)


@dataclass(frozen=True, slots=True)
class Control:
    name: str
    argument: int | None

    @property
    def value(self) -> int:
        return 1 if self.argument is None else self.argument


@dataclass(frozen=True, slots=True)
class Binary:
    data: bytes


@dataclass(slots=True)
class Group:
    items: list["Control | Binary | Group | bytes"] = field(default_factory=list)

    @property
    def optional(self) -> bool:
        return bool(self.items and self.items[0] == Control("*", None))

    @property
    def name(self) -> str:
        index = int(self.optional)
        if index < len(self.items):
            item = self.items[index]
            if isinstance(item, Control):
                return item.name
        return ""


def parse(data: bytes) -> Group:
    if not re.match(rb"^\{\\rtf1(?=[\\\s{}])", data):
        raise ValueError("invalid_file")
    stack: list[Group] = []
    cursor = count = 0
    while cursor < len(data):
        count += 1
        if count > 250_000:
            raise ValueError("parser_limit")
        token = TOKEN.match(data, cursor)
        if token is None:
            raise ValueError("invalid_file")
        cursor = token.end()
        command, arg, escaped, symbol, group, raw = token.groups()
        if group == b"{":
            if len(stack) >= 128:
                raise ValueError("parser_limit")
            stack.append(Group())
        elif group:
            child = stack.pop()
            if not stack:
                if data[cursor:].strip():
                    raise ValueError("invalid_file")
                return child
            stack[-1].items.append(child)
        elif command:
            name = command.decode("ascii")
            value = int(arg) if arg else None
            if (
                (len(command) == 32 or (arg and len(arg.lstrip(b"-")) == 9))
                and data[cursor : cursor + 1].isalnum()
                and data[cursor - 1] != 32
            ):
                raise ValueError("invalid_file")
            if name == "bin":
                if value is None or value < 0 or value > len(data) - cursor:
                    raise ValueError("invalid_file")
                stack[-1].items.append(Binary(data[cursor : cursor + value]))
                cursor += value
            else:
                stack[-1].items.append(Control(name, value))
        elif escaped:
            stack[-1].items.append(bytes([int(escaped, 16)]))
        elif symbol:
            stack[-1].items.append(Control(symbol.decode("ascii"), None))
        elif raw:
            stack[-1].items.append(raw)
    raise ValueError("invalid_file")


@dataclass(frozen=True)
class Style:
    hidden: bool = False
    level: int | None = None


type Key = tuple[str, int]


class Styles:
    def __init__(self, body: Group):
        self.items: dict[Key, Style] = {}
        self.base: dict[Key, int] = {}
        sheets = [
            item
            for item in body.items
            if isinstance(item, Group) and item.name == "stylesheet"
        ]
        if len(sheets) > 1:
            raise ValueError("invalid_file")
        for sheet in sheets:
            for item in sheet.items:
                if isinstance(item, Group) and item.name in ("s", "cs"):
                    self.define(item)

    def define(self, group: Group) -> None:
        controls = [item for item in group.items if isinstance(item, Control)]
        key = (group.name, controls[int(group.optional)].value)
        if key in self.items:
            raise ValueError("invalid_file")
        hidden = False
        level = None
        for c in controls:
            if c.name in {"v", "webhidden", "deleted"} and c.value:
                hidden = True
            if c.name == "outlinelevel":
                level = c.value
            if c.name == "sbasedon" and c.value != 222:
                self.base[key] = c.value
        self.items[key] = Style(hidden, level)

    def get(self, kind: str, number: int) -> Style:
        hidden = False
        level = None
        current = number
        seen: set[int] = set()
        while True:
            if current in seen or len(seen) >= 32:
                raise ValueError("invalid_file")
            seen.add(current)
            key = kind, current
            style = self.items.get(key)
            if style is None:
                if current != 0:
                    raise ValueError("invalid_file")
                break
            hidden |= style.hidden
            if level is None:
                level = style.level
            if key not in self.base:
                break
            current = self.base[key]
        return Style(hidden, level)
