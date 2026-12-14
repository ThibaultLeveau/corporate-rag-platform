"""Bind only unambiguous text inside a visible grid to a PDF cell."""

from bisect import bisect_right
from collections.abc import Iterator
from dataclasses import dataclass

from service import pdf_layout
from service.blocks import Cell, Chunk, GridPosition, Region
from service.pdf_grids import Grid
from service.segments import MAX_PASSAGES, bounded, cells, column_name


@dataclass
class Table:
    indices: set[int]
    chunks: list[Chunk]
    top: float


def location(chunk: Chunk) -> Region:
    if not isinstance(chunk.location, Region):
        raise TypeError("invalid_file")
    return chunk.location


def read(
    grid: Grid, ordinal: int, chunks: list[Chunk], label: str | None, ruled: bool
) -> Table | None:
    indices: set[int] = set()
    grouped: dict[tuple[int, int], list[Chunk]] = {}
    for i, chunk in enumerate(chunks):
        r = location(chunk)
        if (
            r.right <= grid.xs[0]
            or r.left >= grid.xs[-1]
            or r.bottom <= grid.ys[0]
            or r.top >= grid.ys[-1]
        ):
            continue
        row = bisect_right(grid.ys, r.top)
        column = bisect_right(grid.xs, r.left)
        # Keep an uncertain grid as regular text. A split long passage,
        # tilted OCR line or label crossing a border cannot define a cell.
        if (
            row not in range(1, len(grid.ys))
            or column not in range(1, len(grid.xs))
            or r.right > grid.xs[column]
            or r.bottom > grid.ys[row]
            or r.field is not None
            or (r.confidence is not None and (not ruled or r.rotation != 0))
            or (
                r.confidence is None
                and (not chunk.fragment or chunk.fragment.text != chunk.body)
            )
        ):
            return None
        grouped.setdefault((row, column), []).append(chunk)
        indices.add(i)
    if len(grouped) < 4 or any((1, n) not in grouped for n in range(1, len(grid.xs))):
        return None
    if any(location(chunks[i]).confidence is not None for i in indices):
        # Keep each untrusted OCR value independent during review.
        # Missing or split cells could hide a second label or an amount.
        if len(grouped) != (len(grid.xs) - 1) * (len(grid.ys) - 1):
            return None
        editable = []
        for (row, column), items in sorted(grouped.items()):
            if len(items) != 1 or location(items[0]).confidence is None:
                return None
            address = GridPosition(
                table=ordinal,
                row=row,
                column=column,
                address=column_name(column) + str(row),
            )
            loc = location(items[0]).model_copy(
                update={"grid": address, "page_label": label}
            )
            editable.append(items[0].model_copy(update={"location": loc}))
        return Table(indices, editable, grid.ys[0])
    rows: dict[int, dict[int, str]] = {}
    zones: dict[str, Region] = {}
    for (row, column), parts in grouped.items():
        parts.sort(key=lambda c: (location(c).top, location(c).left))
        values = []
        previous = None
        for part in parts:
            where = location(part)
            if previous:
                # Independent runs on the same baseline can indicate
                # a missing vertical rule. Do not join adjacent values.
                if where.top < previous.bottom:
                    return None
                values.append("\n")
            values.append(part.body)
            previous = where
        rows.setdefault(row, {})[column] = "".join(values)
        zones[column_name(column) + str(row)] = Region(
            left=min(location(p).left for p in parts),
            top=min(location(p).top for p in parts),
            right=max(location(p).right for p in parts),
            bottom=max(location(p).bottom for p in parts),
            page_label=label,
        )
    # Do not silently use the first amount as a missing row label.
    if len(rows) < 2 or any(1 not in row for row in rows.values()):
        return None
    numbered: list[Chunk] = []
    for item in cells(sorted(rows.items()), table=str(ordinal)):
        if len(numbered) >= MAX_PASSAGES:
            raise ValueError("parser_limit")
        cell = item.location
        if not isinstance(cell, Cell):
            raise TypeError("invalid_file")
        marked = cell.model_copy(update={"region": zones[cell.address]})
        numbered.append(
            item.model_copy(update={"location": marked, "page": chunks[0].page})
        )
    return Table(indices, numbered, grid.ys[0])


def ordered(
    chunks: list[Chunk], label: str | None, grids: list[Grid], ruled: set[Grid]
) -> Iterator[Chunk]:
    candidates = []
    taken: set[int] = set()
    count = 0
    for i, grid in enumerate(grids, 1):
        table = read(grid, i, chunks, label, grid in ruled)
        if table is not None:
            count += len(table.chunks)
            if count > MAX_PASSAGES:
                raise ValueError("parser_limit")
            candidates.append(table)
            taken.update(table.indices)

    # Full grids interrupt the flow of ordinary paragraphs and columns.
    rest = [c for i, c in enumerate(chunks) if i not in taken]
    for table in candidates:
        yield from pdf_layout.order(
            [c for c in rest if location(c).top < table.top], label
        )
        yield from table.chunks
        rest = [c for c in rest if location(c).top >= table.top]
    yield from pdf_layout.order(rest, label)


def order(
    chunks: list[Chunk], label: str | None, grids: list[Grid], ruled: set[Grid]
) -> list[Chunk]:
    if len(chunks) > pdf_layout.MAX_LINES:
        raise ValueError("parser_limit")
    return bounded(ordered(chunks, label, grids, ruled), allow_empty=True)
