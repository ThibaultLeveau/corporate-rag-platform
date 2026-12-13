"""Static RTF 1.x body text. Never interpret fields, linked objects or binary data."""

import re
from collections.abc import Iterator
from dataclasses import dataclass, replace

from service.blocks import Chunk
from service.segments import MAX_CHARS, Block, split

TOKEN = re.compile(
    rb"\\(?:([a-zA-Z]{1,32})(-?[0-9]{1,9})? ?|'([a-fA-F0-9]{2})|([^a-zA-Z']))|([{}])|([^\\{}\r\n]+)|[\r\n]+"
)
SKIP = frozenset(
    [
        "fonttbl",
        "filetbl",
        "colortbl",
        "stylesheet",
        "info",
        "generator",
        "listtable",
        "listoverridetable",
        "revtbl",
        "rsidtbl",
        "xmlnstbl",
        "themedata",
        "colorschememapping",
        "datastore",
        "pict",
        "nonshppict",
        "shppict",
        "shp",
        "object",
        "objdata",
        "objclass",
        "objname",
        "objtime",
        "field",
        "fldinst",
        "fldrslt",
        "formfield",
        "datafield",
        "annotation",
        "atnid",
        "atnauthor",
        "header",
        "headerl",
        "headerr",
        "headerf",
        "footer",
        "footerl",
        "footerr",
        "footerf",
        "footnote",
        "ftnsep",
        "ftnsepc",
        "aftnsep",
        "aftnsepc",
        "docvar",
        "userprops",
        "private",
        "latentstyles",
        "background",
        "bkmkstart",
        "bkmkend",
        "xe",
        "tc",
        "pntext",
        "listtext",
        "xmlopen",
        "xmlclose",
        "xmlattrname",
        "xmlattrvalue",
    ]
)
SYMBOLS = {
    "par": "\n",
    "line": "\n",
    "page": "\n",
    "sect": "\n",
    "row": "\n",
    "cell": "\t",
    "tab": "\t",
    "emdash": "—",
    "endash": "–",
    "bullet": "•",
    "lquote": "‘",
    "rquote": "’",
    "ldblquote": "“",
    "rdblquote": "”",
}
ESCAPES = {
    b"\\": "\\",
    b"{": "{",
    b"}": "}",
    b"~": " ",
    b"_": "-",
    b"\n": "\n",
    b"\r": "\n",
}
ENCODINGS = {1252: "cp1252", 1250: "cp1250", 28591: "latin1"}


@dataclass
class State:
    ignored: bool = False
    hidden: bool = False
    deleted: bool = False
    fallback: int = 1
    encoding: str = "cp1252"


def rich_text(data: bytes) -> Iterator[Chunk]:
    if not re.match(rb"^\{\\rtf1(?=[\\\s{}])", data):
        raise ValueError("invalid_file")
    state = State()
    stack: list[State] = []
    parts: list[str] = []
    offset = discard = size = 0
    while offset < len(data):
        token = TOKEN.match(data, offset)
        if token is None:
            raise ValueError("invalid_file")
        offset = token.end()
        command, arg, escaped, symbol, group, raw = token.groups()
        if group:
            discard = 0
            if group == b"{":
                if len(stack) >= 128:
                    raise ValueError("parser_limit")
                stack.append(state)
                state = replace(state)
            else:
                state = stack.pop()
                if not stack:
                    if data[offset:].strip():
                        raise ValueError("invalid_file")
                    break
            continue
        if not stack:
            raise ValueError("invalid_file")
        name = command.decode("ascii") if command else ""
        value = int(arg) if arg else 1
        if name == "bin":
            if not arg or not 0 <= value <= len(data) - offset:
                raise ValueError("invalid_file")
            offset += value
            continue
        if name in SKIP or symbol == b"*":
            state.ignored = True
        if state.ignored:
            continue
        if name == "ansicpg":
            state.encoding = ENCODINGS[value]
        elif name == "mac":
            state.encoding = "mac_roman"
        elif name in ("pc", "pca"):
            raise ValueError("invalid_file")
        elif name == "uc":
            if not 0 <= value <= 16:
                raise ValueError("invalid_file")
            state.fallback = value
        elif name == "v":
            state.hidden = bool(value)
        elif name == "deleted":
            state.deleted = bool(value)
        elif name == "plain":
            state.hidden = False
        if state.hidden or state.deleted:
            continue
        if name == "u":
            if not arg or not -32768 <= value <= 65535:
                raise ValueError("invalid_file")
            text = chr(value & 0xFFFF)
            discard = state.fallback
        else:
            if raw:
                text = raw.decode(state.encoding)
            elif escaped:
                text = bytes([int(escaped, 16)]).decode(state.encoding)
            elif symbol:
                text = ESCAPES.get(symbol, "")
            else:
                text = SYMBOLS.get(name, "")
            skip = min(discard, len(text))
            discard -= skip
            text = text[skip:]
        if text:
            size += len(text)
            if size > MAX_CHARS:
                raise ValueError("parser_limit")
            parts.append(text)
    if stack:
        raise ValueError("invalid_file")
    # RTF represents supplementary characters using two signed UTF-16 units.
    content = "".join(parts).encode("utf-16-le", "surrogatepass").decode("utf-16-le")
    yield from split(Block(content))
