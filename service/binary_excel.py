"""Read stored BIFF values in the isolated parser. No macros or recalculation."""

import io
from collections.abc import Iterator

import xlrd  # type: ignore[import-untyped]

from service.blocks import CellIssueKind, Chunk
from service.excel import formatted, visible_text
from service.segments import Row, cells, sheet_name
from service.sheet_issues import SheetIssues


def rows(
    sheet: xlrd.sheet.Sheet, book: xlrd.book.Book, issues: SheetIssues
) -> Iterator[Row]:
    hidden = {
        i for i, info in sheet.colinfo_map.items() if info.hidden or info.width == 0
    }
    for index in range(sheet.nrows):
        info = sheet.rowinfo_map.get(index)
        if info and (
            info.hidden or (info.has_default_height == 0 and info.height == 0)
        ):
            continue
        values = {}
        absent: dict[int, CellIssueKind] = {}
        for column, cell in enumerate(sheet.row(index)):
            if column in hidden or cell.ctype in {
                xlrd.XL_CELL_EMPTY,
                xlrd.XL_CELL_BLANK,
            }:
                continue
            key = book.xf_list[cell.xf_index].format_key
            code = book.format_map[key].format_str
            if cell.ctype == xlrd.XL_CELL_ERROR:
                if visible_text("error", code):
                    absent[column + 1] = "error"
                continue
            if cell.ctype in {xlrd.XL_CELL_NUMBER, xlrd.XL_CELL_DATE}:
                number = float(cell.value)
                raw = str(int(number)) if number.is_integer() else str(number)
                value = formatted(raw, code, bool(book.datemode))
            else:
                value = str(cell.value)
                if cell.ctype == xlrd.XL_CELL_BOOLEAN:
                    value = "TRUE" if cell.value else "FALSE"
                value = visible_text(value, code)
            values[column + 1] = value
        issues.record(sheet.name, index + 1, absent)
        if values:
            yield index + 1, values


def workbook(data: bytes) -> Iterator[Chunk]:
    issues = SheetIssues()
    yield from issues.extract(read_sheets(data, issues))


def read_sheets(data: bytes, issues: SheetIssues) -> Iterator[Chunk]:
    log = io.StringIO()
    container = xlrd.compdoc.CompDoc(data, logfile=log)
    directory = [node.name.casefold() for node in container.dirlist if node.name]
    if "encryptedpackage" in directory or "encryptioninfo" in directory:
        raise ValueError("encrypted")
    if len(directory) > 128 or any(
        name in {"macros", "vba", "_vba_project_cur", "objectpool"}
        for name in directory
    ):
        raise ValueError("invalid_file")
    if directory.count("workbook") + directory.count("book") != 1:
        raise ValueError("invalid_file")
    try:
        with xlrd.open_workbook(
            file_contents=data,
            logfile=log,
            formatting_info=True,
            on_demand=True,
            ragged_rows=True,
        ) as book:
            if book.biff_version not in (50, 70, 80) or book.nsheets > 256:
                raise ValueError("invalid_file")
            names: set[str] = set()
            for index in range(book.nsheets):
                sheet = book.sheet_by_index(index)
                sheet_name(sheet.name, names)
                if not sheet.visibility:
                    yield from cells(rows(sheet, book, issues), sheet.name)
                book.unload_sheet(index)
    except xlrd.biffh.XLRDError as exc:
        if "encrypted" in str(exc).casefold():
            raise ValueError("encrypted") from None
        raise ValueError("invalid_file") from None
