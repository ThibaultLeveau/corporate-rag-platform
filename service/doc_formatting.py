"""Join active Word text offsets to checked FKP runs and inherited styles."""

from bisect import bisect_right
from dataclasses import dataclass

from service.doc_binary import File, integer, plex, short, take

type Properties = dict[int, bytes]
WIDTHS = (1, 1, 2, 4, 2, 2, 0, 3)
HIDDEN = {0x0800, 0x0802, 0x0811, 0x0818, 0x083C, 0x2A90}
UNSUPPORTED = {0xC601, 0xC80A, 0xCA31, 0xCA47, 0x6645, 0x6646, 0x646B, 0x664A}
KEYS = {
    0x260A,
    0x460B,
    0x2640,
    0x2416,
    0x2417,
    0x6649,
    0x4A30,
    0x6A03,
    0x0855,
    0x080A,
    0x0806,
    0x0856,
    0xD608,
}


def number(props: Properties, key: int, default: int = 0) -> int:
    return int.from_bytes(props[key], "little") if key in props else default


def hidden(props: Properties) -> bool:
    return any(number(props, key) for key in HIDDEN)


def modifiers(data: bytes, *, padded: bool = False) -> Properties:
    result: Properties = {}
    at = 0
    while at < len(data):
        if padded and at + 1 == len(data) and data[at] == 0:
            break
        code = short(data, at)
        at += 2
        if code in UNSUPPORTED:
            raise ValueError("invalid_file")
        width = WIDTHS[code >> 13]
        if code == 0xD608:
            width = short(data, at) - 1
            at += 2
        elif not width:
            width = integer(data, at, 1)
            at += 1
            if code == 0xC615 and width == 255:
                raise ValueError("invalid_file")
        value = take(data, at, width)
        if code in KEYS or code in HIDDEN:
            if code in result:
                raise ValueError("invalid_file")
            result[code] = value
        at += width
    return result


@dataclass(frozen=True)
class Style:
    kind: int
    base: int
    hidden: bool
    paragraph: Properties


class Styles:
    def __init__(self, data: bytes):
        self.items: dict[int, Style] = {}
        size = short(data, 4)
        at = short(data) + 2
        if size not in (10, 18) or short(data, 2) > 4095:
            raise ValueError("invalid_file")
        for index in range(short(data, 2)):
            body = take(data, at + 2, short(data, at))
            at += 2 + len(body)
            if not body:
                continue
            kind = short(body, 2) & 15
            if kind not in (1, 2):
                continue
            base = short(body, 2) >> 4
            if (short(body, 4) & 15) != (2 if kind == 1 else 1):
                raise ValueError("invalid_file")
            pos = size + 4 + 2 * short(body, size)
            if short(body, pos - 2):
                raise ValueError("invalid_file")
            para: Properties = {}
            if kind == 1:
                raw = take(body, pos + 2, short(body, pos))
                if short(raw) != index:
                    raise ValueError("invalid_file")
                pos += 2 + len(raw) + len(raw) % 2
                para = modifiers(raw[2:])
                builtin = short(body) & 0xFFF
                if 1 <= builtin <= 9:
                    para.setdefault(0x2640, bytes([builtin - 1]))
            char = modifiers(take(body, pos + 2, short(body, pos)))
            if 0x4A30 in char:
                raise ValueError("invalid_file")
            self.items[index] = Style(kind, base, hidden(char), para)
        self.cache: dict[tuple[int, int], Style] = {}

    def resolve(self, kind: int, index: int) -> Style:
        key = kind, index
        if key in self.cache:
            return self.cache[key]
        chain: list[Style] = []
        while index != 0xFFF:
            child = self.items.get(index)
            if child is None or child.kind != kind or len(chain) >= 32:
                raise ValueError("invalid_file")
            chain.append(child)
            index = child.base
        if not chain:
            raise ValueError("invalid_file")
        props: Properties = {}
        for style in reversed(chain):
            props.update(style.paragraph)
        result = Style(kind, 0xFFF, any(v.hidden for v in chain), props)
        self.cache[key] = result
        return result


@dataclass(frozen=True)
class Format:
    hidden: bool
    props: Properties


def formatting(raw: bytes, styles: Styles, paragraph: bool) -> Format:
    if paragraph:
        style = styles.resolve(1, short(raw) if raw else 0)
        return Format(style.hidden, style.paragraph | modifiers(raw[2:], padded=True))
    props = modifiers(raw)
    invisible = hidden(props)
    if 0x4A30 in props:
        invisible |= styles.resolve(2, number(props, 0x4A30)).hidden
    return Format(invisible, props)


class Runs:
    def __init__(self, file: File, styles: Styles, *, paragraph: bool):
        self.starts: list[int] = []
        self.values: list[Format] = []
        indexes, entries = plex(file.item(13 if paragraph else 12), 4)
        if len(entries) > 16384:
            raise ValueError("parser_limit")
        self.last = indexes[-1]
        width = 13 if paragraph else 1
        visited: set[int] = set()
        for i, start in enumerate(indexes[:-1]):
            offset = 512 * integer(entries, i * 4)
            if offset < file.stop or offset in visited:
                raise ValueError("invalid_file")
            visited.add(offset)
            page = take(file.word, offset, 512)
            count = page[-1]
            end = 4 * (count + 1)
            minimum = end + count * width
            if (
                not count
                or minimum > 511
                or integer(page) != start
                or integer(page, end - 4) != indexes[i + 1]
            ):
                raise ValueError("invalid_file")
            for j in range(count):
                at = integer(page, j * 4)
                if at >= integer(page, j * 4 + 4):
                    raise ValueError("invalid_file")
                pointer = 2 * page[end + j * width]
                if pointer and pointer < minimum:
                    raise ValueError("invalid_file")
                raw = b""
                if pointer:
                    size = page[pointer]
                    if paragraph:
                        # PapxInFkp has two length encodings for odd and even sizes.
                        if not size:
                            pointer += 1
                            size = 2 * page[pointer]
                        else:
                            size = 2 * size - 1
                        if size < 2:
                            raise ValueError("invalid_file")
                    raw = take(page[:511], pointer + 1, size)
                if len(self.starts) >= 100000:
                    raise ValueError("parser_limit")
                self.starts.append(at)
                self.values.append(formatting(raw, styles, paragraph))

        # A run through half of a wide code unit could expose the first
        # character in a hidden span. Validate all active piece boundaries.
        for piece in file.pieces:
            if piece.step == 1:
                continue
            start = piece.offset
            end = start + (piece.last - piece.first) * 2
            left = bisect_right(self.starts, start)
            right = bisect_right(self.starts, end)
            if any((v - start) % 2 for v in self.starts[left:right]) or (
                start < self.last < end and (self.last - start) % 2
            ):
                raise ValueError("invalid_file")

    def at(self, offset: int) -> Format:
        index = bisect_right(self.starts, offset) - 1
        if index < 0 or offset >= self.last:
            raise ValueError("invalid_file")
        return self.values[index]
