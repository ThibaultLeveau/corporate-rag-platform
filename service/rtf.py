"""Visible RTF body in reading order. Never evaluate field results or embedded objects."""

from collections.abc import Iterator
from dataclasses import dataclass, replace
from typing import Literal

from service.rtf_drawing import graphic
from service.rtf_syntax import Binary, Control, Group, Styles, parse
from service.segments import MAX_CHARS, MAX_COL, MAX_ROW, Row
from service.word_blocks import Paragraph, Part, Table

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
        "nonshppict",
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
        "ftnsep",
        "ftnsepc",
        "aftnsep",
        "aftnsepc",
        "docvar",
        "userprops",
        "private",
        "upr",
        "atntime",
        "atnref",
        "protusertbl",
        "listpicture",
        "do",
        "pn",
        "pnseclvl",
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
    "line": "\n",
    "page": "\n",
    "sect": "\n",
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
    "\\": "\\",
    "{": "{",
    "}": "}",
    "~": " ",
    "_": "-",
    "\n": "\n",
    "\r": "\n",
}
ENCODINGS = {1252: "cp1252", 1250: "cp1250", 28591: "latin1"}


@dataclass
class State:
    encoding: str = "cp1252"
    fallback: int = 1
    hidden: bool = False
    webhidden: bool = False
    deleted: bool = False
    paragraph_mask: bool = False
    character_mask: bool = False
    outline: int | None = None
    listed: bool = False
    list_level: int = 1

    @property
    def visible(self) -> bool:
        return not (
            self.hidden
            or self.webhidden
            or self.deleted
            or self.paragraph_mask
            or self.character_mask
        )

    def format(self, control: Control, styles: Styles) -> None:
        name, value = control.name, control.value
        if name == "ansicpg":
            self.encoding = ENCODINGS[value]
        elif name == "mac":
            self.encoding = "mac_roman"
        elif name in ("pc", "pca"):
            raise ValueError("invalid_file")
        elif name == "uc":
            if not 0 <= value <= 16:
                raise ValueError("invalid_file")
            self.fallback = value
        elif name == "v":
            self.hidden = bool(value)
        elif name == "webhidden":
            self.webhidden = bool(value)
        elif name == "deleted":
            self.deleted = bool(value)
        elif name == "plain":
            self.character_mask = self.hidden = self.webhidden = False
        elif name == "cs":
            self.character_mask = styles.get("cs", value).hidden
        elif name in {"s", "pard"}:
            style = styles.get("s", value if name == "s" else 0)
            self.paragraph_mask = style.hidden
            self.outline = style.level
            self.listed = False
            self.list_level = 1
        elif name == "outlinelevel":
            self.outline = value
        elif name == "ilvl":
            if not 0 <= value < 10:
                raise ValueError("invalid_file")
            self.list_level = value + 1
        elif name == "ls":
            self.listed = value > 0

    def paragraph(self, text: str) -> Paragraph:
        if self.outline is not None:
            if not 0 <= self.outline <= 9:
                raise ValueError("invalid_file")
            if self.outline < 9:
                return Paragraph(text, "heading", self.outline + 1)
        return (
            Paragraph(text, "list", self.list_level) if self.listed else Paragraph(text)
        )


class Body:
    def __init__(self, styles: Styles, note: bool = False):
        self.styles = styles
        self.note = note
        self.parts: list[Part] = []
        self.notes: list[Paragraph] = []
        self.called = False
        self.size = 0
        self.buffer: list[str] = []
        self.start: State | None = None
        self.table: list[Row] = []
        self.columns: list[int] = []
        self.grid: list[int] = []
        self.row: list[str] | None = None

    def table_end(self) -> None:
        if self.table:
            self.parts.append(Table(self.table))
            self.table = []
            self.columns = []

    def text(self) -> str:
        # Supplementary characters use two signed UTF-16 units.
        result = (
            "".join(self.buffer)
            .encode("utf-16-le", "surrogatepass")
            .decode("utf-16-le")
        )
        self.buffer.clear()
        return result.strip()

    def flush(self) -> None:
        if self.row is not None:
            raise ValueError("invalid_file")
        line = self.text()
        if line and self.start:
            self.table_end()
            self.parts.append(self.start.paragraph(line))
        self.start = None
        self.parts.extend(self.notes)
        self.notes = []
        self.called = False

    def append(self, text: str, state: State) -> None:
        if text and state.visible:
            self.size += len(text)
            if self.size > MAX_CHARS:
                raise ValueError("parser_limit")
            if text.strip():
                self.called = False
                if self.start is None:
                    self.start = replace(state)
            self.buffer.append(text)

    def note_body(self, item: Group, state: State) -> None:
        if not self.called:
            return
        if self.note or self.row is not None:
            raise ValueError("invalid_file")
        self.called = False
        role: Literal["footnote", "endnote"] = (
            "endnote"
            if any(isinstance(c, Control) and c.name == "ftnalt" for c in item.items)
            else "footnote"
        )
        nested = Body(self.styles, True)
        nested.read(item, replace(state))
        nested.flush()
        for part in nested.parts:
            if not isinstance(part, Paragraph):
                raise TypeError("invalid_file")
            self.notes.append(Paragraph(part.text, role))

    def illustration(self, item: Group, state: State) -> None:
        if self.note or self.row is not None or state.outline not in (None, 9):
            raise ValueError("invalid_file")
        picture = graphic(item)
        if picture:
            self.flush()
            self.table_end()
            self.parts.append(picture)

    def child(self, item: Group, state: State) -> None:
        if not state.visible:
            return
        name = item.name
        if name == "footnote":
            self.note_body(item, state)
        elif name in ("pict", "shppict"):
            self.illustration(item, state)
        elif name == "shp":
            raise ValueError("invalid_file")
        elif name == "field":
            # Never treat a cached field value as native content. Some writers
            # store a floating graphic as a SHAPE field with two bitmaps.
            for sub in item.items:
                if (
                    isinstance(sub, Group)
                    and sub.name == "fldinst"
                    and any(
                        isinstance(raw, bytes)
                        and raw.strip().upper().startswith(b"SHAPE")
                        for raw in sub.items
                    )
                ):
                    raise ValueError("invalid_file")
        elif not item.optional and name not in SKIP:
            self.read(item, replace(state))

    def grid_control(self, name: str, value: int) -> None:
        if self.note:
            raise ValueError("invalid_file")
        if name == "trowd":
            self.flush()
            self.row = []
            self.grid = []
        elif self.row is None:
            raise ValueError("invalid_file")
        elif name == "cellx":
            if self.grid and value <= self.grid[-1]:
                raise ValueError("invalid_file")
            if len(self.grid) >= MAX_COL:
                raise ValueError("parser_limit")
            self.grid.append(value)
        elif name == "cell":
            self.row.append(self.text())
            self.start = None
            self.called = False
        elif name == "row":
            if not self.row or len(self.row) != len(self.grid) or self.text():
                raise ValueError("invalid_file")
            # Different boundaries may shift a value under the wrong header.
            if self.columns and self.columns != self.grid:
                raise ValueError("invalid_file")
            self.columns = self.grid
            if len(self.table) >= MAX_ROW:
                raise ValueError("parser_limit")
            self.table.append(
                (
                    len(self.table) + 1,
                    {col: val for col, val in enumerate(self.row, 1) if val},
                )
            )
            self.row = None
        else:
            raise ValueError("invalid_file")

    def read(self, group: Group, state: State) -> None:
        discard = 0
        for item in group.items:
            if isinstance(item, Group):
                self.child(item, state)
                discard = 0
                continue
            if isinstance(item, Binary):
                raise TypeError("invalid_file")
            if isinstance(item, bytes):
                text = item.decode(state.encoding)
            else:
                name, value = item.name, item.value
                if name == "par":
                    if self.row is None:
                        self.flush()
                        self.table_end()
                    else:
                        self.append("\n", state)
                    continue
                if name in {
                    "trowd",
                    "cellx",
                    "cell",
                    "row",
                    "nestrow",
                    "nestcell",
                    "clmgf",
                    "clmrg",
                    "clvmgf",
                    "clvmrg",
                }:
                    self.grid_control(name, value)
                    continue
                if name == "chftn":
                    self.called = state.visible
                    continue
                if name == "u":
                    if item.argument is None or not -32768 <= value <= 65535:
                        raise ValueError("invalid_file")
                    self.append(chr(value & 65535), state)
                    discard = state.fallback
                    continue
                if name in SKIP or name in {"pict", "shppict", "shp"}:
                    raise ValueError("invalid_file")
                state.format(item, self.styles)
                text = SYMBOLS.get(name, ESCAPES.get(name, ""))
            skip = min(discard, len(text))
            discard -= skip
            self.append(text[skip:], state)


def parts(data: bytes) -> Iterator[Part]:
    root = parse(data)
    styles = Styles(root)
    body = Body(styles)
    state = State()
    state.format(Control("pard", None), styles)
    body.read(root, state)
    body.flush()
    body.table_end()
    yield from body.parts
