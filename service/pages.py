"""Read the Pages body graph, including referenced footnotes and inline media."""

from collections.abc import Iterator
from dataclasses import dataclass
from zipfile import ZipFile

from service import numbers
from service.iwork import Archive, Message, Object
from service.iwork_images import Media
from service.keynote import scalar, size
from service.pages_styles import Attributes, Styles
from service.sheet_issues import SheetIssues
from service.word_blocks import Graphic, Paragraph, Part, Table
from service.word_drawing import fitted

MARK = "\ufffc"


@dataclass
class Text:
    value: str
    paragraphs: Attributes
    lists: Attributes
    levels: Attributes
    calls: dict[int, int]
    pictures: dict[int, int]

    @classmethod
    def read(cls, data: Message, kind: int, styles: Styles) -> "Text":
        # A tracked version, dynamic field or vertical layout needs a renderer.
        if (
            data.number(1, 3) != kind
            or not data.number(10, 1)
            or (2 in data.fields and data.reference(2) != styles.sheet)
            or any(k in data.fields and data.data(k) for k in (11, 21, 22))
        ):
            raise ValueError("invalid_file")
        pieces = data.fields.get(3, [])
        if not pieces or not all(isinstance(p, bytes) for p in pieces):
            raise ValueError("invalid_file")
        value = "".join(p.decode("utf-8") for p in pieces if isinstance(p, bytes))
        if len(value) > 500000:
            raise ValueError("parser_limit")
        offsets = {0: 0}
        at = 0
        for i, char in enumerate(value, 1):
            at += 1 + (ord(char) > 65535)
            offsets[at] = i

        def runs(key: int, *, levels: bool = False) -> Attributes:
            return Attributes.read(data, key, offsets, levels=levels)

        for ident in set(runs(8).values.values()):
            styles.chain(ident, 2021)

        def anchors(field: int) -> dict[int, int]:
            return {k: v for k, v in runs(field).values.items() if v}

        calls, attachments = anchors(16), anchors(9)
        if calls.keys() & attachments.keys() or calls.keys() | attachments.keys() != {
            i for i, c in enumerate(value) if c == MARK
        }:
            raise ValueError("invalid_file")
        return cls(value, runs(5), runs(7), runs(6, levels=True), calls, attachments)


class Document:
    def __init__(self, package: ZipFile):
        self.graph = Archive.load(package)
        self.media = Media(package, self.graph)
        self.used: set[int] = set()
        self.tables = 0
        root = self.graph.read(1, 10000)
        self.component = self.graph.objects[1].component
        if (
            self.component not in ("Index/Document.iwa", "Document.iwa")
            or root.number(39, 0)
            or root.number(40, 0)
        ):
            raise ValueError("invalid_file")
        if 3 in root.fields and self.claim(1, root.reference(3), 10010).fields:
            raise ValueError("invalid_file")
        self.styles = Styles(self.graph, root.reference(2))
        self.body = root.reference(4)
        self.data = self.claim(1, self.body, 2001)
        self.kind = (
            self.claim(1, root.reference(7), 10012).number(30, 0)
            if 7 in root.fields
            else 0
        )
        if self.kind > 2:
            raise ValueError("invalid_file")

    def claim(self, owner: int, ident: int, kind: int) -> Message:
        if (
            ident in self.used
            or ident not in self.graph.objects[owner].links
            or self.graph.objects[ident].component != self.component
        ):
            raise ValueError("invalid_file")
        self.used.add(ident)
        return self.graph.read(ident, kind)

    def note(self, ident: int) -> Paragraph:
        ref = self.claim(self.body, ident, 2008)
        key = ref.reference(2)
        text = Text.read(self.claim(ident, key, 2001), 2, self.styles)
        if text.calls:
            raise ValueError("invalid_file")
        if text.pictures:
            if set(text.pictures) != {0}:
                raise ValueError("invalid_file")
            self.claim(key, text.pictures[0], 2004)
        return Paragraph(
            text.value.removeprefix(MARK).strip(),
            "footnote" if not self.kind else "endnote",
        )

    def inline(self, ident: int) -> Graphic | Table:
        attachment = self.claim(self.body, ident, 2003)
        key = attachment.reference(1)
        kind = self.graph.objects[key].kind
        if kind not in (3005, 6000):
            raise ValueError("invalid_file")
        info = self.claim(ident, key, kind)
        shape = info.child(1)
        geometry = shape.child(1)
        if (
            shape.reference(2) != self.body
            or geometry.number(3, 3) != 3
            or (4 in geometry.fields and scalar(geometry, 4))
        ):
            raise ValueError("invalid_file")
        width, height = size(geometry.child(2))
        target = fitted(width, height)
        if kind == 3005:
            return Graphic(self.media.picture(1, key, info), target)
        if 15 in info.fields or info.number(16, 0):
            raise ValueError("invalid_file")
        model_id = info.reference(2)
        model = self.claim(key, model_id, 6001)
        self.tables += 1
        issues = SheetIssues()
        table = numbers.Table(
            self.table_graph(model_id, model), model, str(self.tables), str(self.tables)
        )
        return Table(table.rows(issues), issues)

    def table_graph(self, owner: int, model: Message) -> Archive:
        # A table can have its own cells, rich text and category metadata.
        # A broken pointer must not read another table's string pool.
        visible: dict[int, Object] = {}
        pending = [owner]
        while pending:
            parent = pending.pop()
            for ident in self.graph.objects[parent].links:
                if ident in visible or ident == owner:
                    continue
                item = self.graph.objects.get(ident)
                if item is None or item.kind not in (
                    2001,
                    6002,
                    6005,
                    6006,
                    6218,
                    6220,
                    6267,
                    6372,
                    6373,
                ):
                    continue
                if ident == self.body or (
                    item.kind == 2001 and self.graph.read(ident, 2001).number(1, 3) != 5
                ):
                    raise ValueError("invalid_file")
                visible[ident] = item
                if item.kind in (6005, 6218, 6372):
                    pending.append(ident)
        store = model.child(4)
        if any(
            store.reference(key) not in visible
            for key in (2, 4, 17, 22)
            if key in store.fields
        ):
            raise ValueError("invalid_file")
        return Archive(visible)

    def read(self) -> Iterator[Part]:
        text = Text.read(self.data, 0, self.styles)
        pos = 0
        for line in text.value.split("\n"):
            start = pos
            notes = []
            run = start

            def paragraph(value: str, at: int = start) -> Paragraph:
                return self.styles.paragraph(
                    value, text.paragraphs.at(at), text.lists.at(at), text.levels.at(at)
                )

            for _ in line:
                if pos in text.calls:
                    notes.append(self.note(text.calls[pos]))
                elif pos in text.pictures:
                    before = text.value[run:pos].replace(MARK, "")
                    if before.strip():
                        yield paragraph(before)
                    yield self.inline(text.pictures[pos])
                    run = pos + 1
                pos += 1
            end = text.value[run:pos].replace(MARK, "")
            if end.strip():
                yield paragraph(end)
            yield from notes
            pos += 1
