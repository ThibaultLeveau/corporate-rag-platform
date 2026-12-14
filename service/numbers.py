"""Sparse, visible tables from the active sheet graph of a Numbers file."""

from collections.abc import Iterator
from dataclasses import dataclass
from struct import iter_unpack
from zipfile import ZipFile

from service.blocks import CellIssueKind, Chunk
from service.iwork import Archive, Message
from service.number_values import Values
from service.segments import MAX_COL, MAX_ROW, Row, cells, clean, sheet_name
from service.sheet_issues import SheetIssues


def uid(key: Message) -> tuple[int, int]:
    return key.number(1), key.number(2)


def positions(mapping: Message, field: int, maximum: int) -> dict[tuple[int, int], int]:
    indices: dict[tuple[int, int], int] = {}
    seen: set[int] = set()
    for key, index in zip(
        mapping.children(field), mapping.numbers(field + 1), strict=True
    ):
        if uid(key) in indices or index >= maximum or index in seen:
            raise ValueError("invalid_file")
        indices[uid(key)] = index
        seen.add(index)
    return indices


def reject_filters(archive: Archive, message: Message, field: int) -> None:
    if field in message.fields and archive.read(message.reference(field), 6220).number(
        2, 0
    ):
        raise ValueError("invalid_file")


def hidden(
    archive: Archive, model: Message, store: Message, *, columns: bool
) -> set[int]:
    count = model.number(7 if columns else 6)
    if not 1 <= count <= (MAX_COL if columns else MAX_ROW):
        raise ValueError("parser_limit")
    headers = (
        [store.reference(2)]
        if columns
        else [ref.number(1) for ref in store.child(1).children(2)]
    )
    masked: set[int] = set()
    seen: set[int] = set()
    for ident in headers:
        for header in archive.read(ident, 6006).children(2):
            index = header.number(1)
            if index >= count or index in seen:
                raise ValueError("invalid_file")
            seen.add(index)
            if header.number(3, 0) or not header.number(2, 1):
                masked.add(index)
    # Recent files also carry visibility by stable row/column UID. This
    # index is independent of the order of cells or the header buckets.
    if 70 in model.fields:
        for state in model.child(70).children(2):
            extent = state.child(2 if columns else 3)
            reject_filters(archive, extent, 8)
            if any(key in extent.fields for key in (7, 9, 10, 12)):
                raise ValueError("invalid_file")
            if 2 in extent.fields:
                mapping = archive.read(model.reference(46), 6267)
                ids = positions(mapping, 1 if columns else 4, count)
                for item in extent.children(2):
                    if any(item.number(n, 0) for n in (2, 3, 4)):
                        masked.add(ids[uid(item.child(1))])
    if max(
        model.number(15 if columns else 14, 0), model.number(42 if columns else 41, 0)
    ) > len(masked):
        raise ValueError("invalid_file")
    return masked


def records(row: Message, width: int) -> Iterator[tuple[int, bytes]]:
    if row.number(5) != 5:
        raise ValueError("invalid_file")
    raw = row.data(6)
    offsets = row.data(7)
    if len(offsets) > 2 * MAX_COL:
        raise ValueError("parser_limit")
    stride = 4 if row.number(8, 0) else 1
    starts = [
        (i, n * stride)
        for i, (n,) in enumerate(iter_unpack("<H", offsets))
        if n != 0xFFFF
    ]
    if not starts:
        if raw:
            raise ValueError("invalid_file")
        return
    if starts[0][1] != 0 or starts[-1][0] >= width:
        raise ValueError("invalid_file")
    for pos, (column, begin) in enumerate(starts):
        end = starts[pos + 1][1] if pos + 1 < len(starts) else len(raw)
        if not begin < end <= len(raw):
            raise ValueError("invalid_file")
        yield column, raw[begin:end]


@dataclass(frozen=True)
class Table:
    archive: Archive
    model: Message
    sheet: str
    name: str | None

    def rows(
        self, issues: SheetIssues, slide: int | None = None, block: int | None = None
    ) -> Iterator[Row]:
        model = self.model
        store = model.child(4)
        reject_filters(self.archive, model, 38)
        if 85 in model.fields or model.number(40, 0):
            raise ValueError("invalid_file")
        if 86 in model.fields and model.reference(86):
            categories = self.archive.read(model.reference(86), 6372)
            if any(
                self.archive.read(ref.number(1), 6373).number(6, 0)
                for ref in categories.children(1)
            ):
                raise ValueError("invalid_file")
        if 81 in model.fields and any(
            group.number(6, 0) for group in model.child(81).children(2)
        ):
            raise ValueError("invalid_file")
        skip_rows = hidden(self.archive, model, store, columns=False)
        skip_columns = hidden(self.archive, model, store, columns=True)
        values = Values.load(self.archive, store)
        tiles = store.child(3)
        size = tiles.number(2, 256)
        if not 1 <= size <= MAX_ROW:
            raise ValueError("parser_limit")
        previous = -1
        for ref in sorted(tiles.children(1), key=lambda x: x.number(1)):
            tile = self.archive.read(ref.reference(2), 6002)
            for row in tile.children(5):
                index = ref.number(1) * size + row.number(1)
                if row.number(1) >= size or not previous < index < model.number(6):
                    raise ValueError("invalid_file")
                previous = index
                if index in skip_rows:
                    continue
                visible: dict[int, str] = {}
                failures: dict[int, CellIssueKind] = {}
                for column, record in records(row, model.number(7)):
                    if column in skip_columns:
                        continue
                    text, issue = values.decode(record)
                    if issue:
                        failures[column + 1] = issue
                    elif text:
                        visible[column + 1] = text
                issues.record(
                    self.sheet,
                    index + 1,
                    failures,
                    table=self.name,
                    slide=slide,
                    block=block,
                )
                if visible:
                    yield index + 1, visible


def tables(archive: Archive, issues: SheetIssues) -> Iterator[Chunk]:
    names: set[str] = set()
    models: set[int] = set()
    for ref in archive.read(1, 1).children(1):
        sheet = archive.read(ref.number(1), 2)
        if sheet.number(25, 0):
            continue
        name = clean(sheet.text(1))
        sheet_name(name, names)
        table_names: set[str] = set()
        for drawable in sheet.children(2):
            ident = drawable.number(1)
            if archive.objects[ident].kind != 6000:
                continue
            info = archive.read(ident, 6000)
            model_id = info.reference(2)
            if (
                info.child(1).reference(2) != ref.number(1)
                or model_id in models
                or info.number(16, 0)
                or 15 in info.fields
            ):
                raise ValueError("invalid_file")
            models.add(model_id)
            model = archive.read(model_id, 6001)
            title = clean(model.text(8))
            sheet_name(title, table_names)
            table = Table(archive, model, name, title)
            yield from cells(table.rows(issues), name, table=title)


def workbook(package: ZipFile) -> Iterator[Chunk]:
    issues = SheetIssues()
    yield from issues.extract(tables(Archive.load(package), issues))
