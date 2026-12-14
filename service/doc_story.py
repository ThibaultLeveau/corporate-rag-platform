"""Read the current main story and only the notes and pictures it references."""

from collections.abc import Iterator
from dataclasses import dataclass
from struct import unpack_from
from typing import Literal

from service.doc_binary import File, plex
from service.doc_drawing import Drawings
from service.doc_formatting import Properties, Runs, Styles, number
from service.segments import Row
from service.word_blocks import Graphic, Paragraph, Part, Table


def visible(text: str) -> str:
    return text.encode("utf-16le", "surrogatepass").decode("utf-16le").strip()


def paragraph(text: str, props: Properties) -> Paragraph:
    outline = number(props, 0x2640, 9)
    if outline < 9:
        return Paragraph(text, "heading", outline + 1)
    if number(props, 0x460B) not in (0, 0x7FF):
        return Paragraph(text, "list", number(props, 0x260A) + 1)
    return Paragraph(text)


def grid(data: bytes) -> tuple[int, ...]:
    if not data or not 1 <= data[0] <= 63:
        raise ValueError("invalid_file")
    count = data[0]
    bounds = unpack_from(f"<{count + 1}h", data, 1)
    if any(v >= bounds[i + 1] for i, v in enumerate(bounds[:-1])):
        raise ValueError("invalid_file")
    style = 3 + 2 * count
    if len(data) not in (style, style + count * 20) or any(
        data[i] & 0x63 for i in range(style, len(data), 20)
    ):
        raise ValueError("invalid_file")
    return tuple(int(v) for v in bounds)


class Cells:
    def __init__(self) -> None:
        self.rows: list[Row] = []
        self.columns: tuple[int, ...] = ()
        self.row: list[str] = []
        self.lines: list[str] = []

    def add(self, text: str, marker: str, props: Properties) -> None:
        if number(props, 0x6649, 1) != 1:
            raise ValueError("invalid_file")
        if number(props, 0x2417):
            if self.lines or text or marker != "\x07":
                raise ValueError("invalid_file")
            current = grid(props.get(0xD608, b""))
            if (self.columns and self.columns != current) or len(current) != len(
                self.row
            ) + 1:
                raise ValueError("invalid_file")
            self.columns = current
            self.rows.append(
                (len(self.rows) + 1, {i: v for i, v in enumerate(self.row, 1) if v})
            )
            self.row = []
        else:
            if text:
                self.lines.append(text)
            if marker == "\x07":
                self.row.append("\n".join(self.lines))
                self.lines = []
                if len(self.row) > 63:
                    raise ValueError("parser_limit")

    def finish(self) -> Iterator[Part]:
        if self.row or self.lines:
            raise ValueError("invalid_file")
        if self.rows:
            yield Table(self.rows)
            self.rows = []
            self.columns = ()


type Note = Literal["footnote", "endnote"]


@dataclass(frozen=True)
class Reference:
    first: int
    last: int
    kind: Note


def notes(file: File) -> dict[int, Reference]:
    result: dict[int, Reference] = {}

    def add(kind: Note, number: int, start: int, size: int) -> None:
        if not size:
            return
        positions, _ = plex(file.item(number), 2)
        offsets, _ = plex(file.item(number + 1), 0)
        if len(positions) > 1201:
            raise ValueError("parser_limit")
        if len(offsets) != len(positions) + 1 or offsets[0] or offsets[-1] != size:
            raise ValueError("invalid_file")
        for i, cp in enumerate(positions[:-1]):
            if cp >= file.text or cp in result:
                raise ValueError("invalid_file")
            result[cp] = Reference(start + offsets[i], start + offsets[i + 1], kind)

    add("footnote", 2, file.text, file.footnotes)
    add("endnote", 46, file.endnote_start, file.endnotes)
    return result


class Story:
    def __init__(self, file: File):
        self.file = file
        styles = Styles(file.item(1))
        self.chars = Runs(file, styles, paragraph=False)
        self.paras = Runs(file, styles, paragraph=True)
        self.notes = notes(file)
        self.pictures = Drawings(file)
        self.fields: dict[int, tuple[int, int]] = {}
        if file.item(16):
            locations, fields = plex(file.item(16), 2)
            self.fields = {
                cp: (fields[2 * i] & 31, fields[2 * i + 1])
                for i, cp in enumerate(locations[:-1])
            }
            if locations[-2] >= file.text:
                raise ValueError("invalid_file")
        self.shapes: set[int] = set()

    def tokens(
        self, first: int, last: int, note: bool = False
    ) -> Iterator[tuple[int, str, Properties, Properties, bool]]:
        depth = 0
        picture = False
        command = ""
        separator: int | None = None
        for cp, at, char in self.file.coordinates(first, last):
            para = self.paras.at(at)
            if at == self.chars.last and char == "\r":
                yield cp, char, para.props, {}, False
                continue
            char_style = self.chars.at(at)
            props = char_style.props
            show = not (char_style.hidden or para.hidden)
            if any(number(props, key) for key in (0x0806, 0x080A, 0x0856)):
                raise ValueError("invalid_file")
            marker = char in "\x13\x14\x15"
            if not note:
                field = self.fields.get(cp)
                if marker != bool(field) or (field and field[0] != ord(char)):
                    raise ValueError("invalid_file")
            if marker and not number(props, 0x0855):
                raise ValueError("invalid_file")
            if char == "\x13":
                if picture:
                    raise ValueError("invalid_file")
                depth += 1
                if depth > 64:
                    raise ValueError("parser_limit")
                if not note and depth == 1 and self.fields[cp][1] == 95 and show:
                    picture = True
                    command = ""
                    separator = None
                continue
            if char == "\x15":
                if not depth or (
                    picture and (separator is None or cp != separator + 3)
                ):
                    raise ValueError("invalid_file")
                depth -= 1
                picture = False
                continue
            if char == "\x14":
                if not depth:
                    raise ValueError("invalid_file")
                if picture:
                    if separator is not None or command.strip().upper() != "SHAPE":
                        raise ValueError("invalid_file")
                    separator = cp
                continue
            if picture:
                if separator is None:
                    if len(command) >= 64:
                        raise ValueError("invalid_file")
                    command += char
                    continue
                # Accept only the adjacent shape anchor and inline placeholder.
                if (cp - separator, char) not in (
                    (1, "\x08"),
                    (2, "\x01"),
                ) or not number(props, 0x0855):
                    raise ValueError("invalid_file")
            elif depth:
                continue
            elif char == "\x08" and show:
                raise ValueError("invalid_file")
            yield cp, char, para.props, props, show
        if depth:
            raise ValueError("invalid_file")

    def note(self, ref: Reference) -> Paragraph:
        content = []
        for _, char, _, _, show in self.tokens(ref.first, ref.last, True):
            if show and char in ("\x08", "\x01", "\x07"):
                raise ValueError("invalid_file")
            if show and (char >= " " or char in "\t\r\n"):
                content.append(char)
        return Paragraph(visible("".join(content)), ref.kind)

    def read(self) -> Iterator[Part]:
        lines: list[str] = []
        calls: list[Paragraph] = []
        cells = Cells()
        anchor = None
        for cp, char, props, run, show in self.tokens(0, self.file.text):
            if anchor is not None and (char != "\x01" or cp != anchor + 1 or not show):
                raise ValueError("invalid_file")
            if char in ("\r", "\x07", "\x0c"):
                text = visible("".join(lines))
                if number(props, 0x2416):
                    if calls:
                        raise ValueError("invalid_file")
                    cells.add(text, char, props)
                else:
                    if char == "\x07":
                        raise ValueError("invalid_file")
                    yield from cells.finish()
                    if text:
                        yield paragraph(text, props)
                    yield from calls
                lines = []
                calls = []
                continue
            if char == "\x02":
                if cp not in self.notes:
                    raise ValueError("invalid_file")
                ref = self.notes.pop(cp)
                if show:
                    calls.append(self.note(ref))
                continue
            if not show:
                continue
            if char == "\x08":
                anchor = cp
            elif char == "\x01":
                if (
                    not number(run, 0x0855)
                    or 0x6A03 not in run
                    or number(props, 0x2416)
                    or number(props, 0x2640, 9) < 9
                ):
                    raise ValueError("invalid_file")
                offset = number(run, 0x6A03)
                drawing: Graphic | None
                if anchor is not None:
                    drawing = self.pictures.anchored(anchor, offset)
                    self.shapes.add(anchor)
                    anchor = None
                else:
                    drawing = self.pictures.inline(offset)
                if drawing:
                    yield from cells.finish()
                    before = visible("".join(lines))
                    if before:
                        yield paragraph(before, props)
                    lines = []
                    yield drawing
            elif char >= " ":
                lines.append(char)
            elif char in ("\t", "\x0b", "\x1e"):
                lines.append({"\t": "\t", "\x0b": "\n", "\x1e": "-"}[char])
        if (
            lines
            or calls
            or self.notes
            or anchor is not None
            or self.shapes != set(self.pictures.placements)
        ):
            raise ValueError("invalid_file")
        yield from cells.finish()


def parts(data: bytes) -> Iterator[Part]:
    yield from Story(File(data)).read()
