"""Read the visible worksheet subset of a binary workbook in the parser sandbox."""

import io
from collections.abc import Iterator
from zipfile import ZipFile

import olefile  # type: ignore[import-untyped]

from service.biff12 import Values, formats, records, strings, unsigned, wide
from service.blocks import COMPOUND, CellIssueKind, Chunk
from service.ooxml import REL
from service.packages import office_package, part, valid_path
from service.segments import MAX_COL, MAX_ROW, Row, cells, sheet_name
from service.sheet_issues import SheetIssues

BOOK = "xl/workbook.bin"
MIME = "application/vnd.ms-excel."


def workbook(data: bytes) -> Iterator[Chunk]:
    if data.startswith(COMPOUND):
        with olefile.OleFileIO(
            io.BytesIO(data), raise_defects=olefile.DEFECT_INCORRECT
        ) as envelope:
            if envelope.exists("EncryptedPackage") and envelope.exists(
                "EncryptionInfo"
            ):
                raise ValueError("encrypted")
        raise ValueError("invalid_file")
    issues = SheetIssues()
    with office_package(data) as archive:
        yield from issues.extract(sheets(archive, issues))


def targets(archive: ZipFile) -> tuple[dict[str, str], dict[str, str]]:
    declared: dict[str, str] = {}
    for node in part(archive, "[Content_Types].xml"):
        media = node.attrib["ContentType"]
        if any(word in media.casefold() for word in ("vba", "macrosheet", "activex")):
            raise ValueError("invalid_file")
        if "PartName" in node.attrib:
            key = node.attrib["PartName"]
            if key in declared:
                raise ValueError("invalid_file")
            declared[key] = media
    # XLSB uses this main type even for workbooks containing no VBA project.
    if declared.get("/" + BOOK) != MIME + "sheet.binary.macroEnabled.main":
        raise ValueError("invalid_file")
    sheets: dict[str, str] = {}
    tables: dict[str, str] = {}
    seen: set[str] = set()
    paths: set[str] = set()
    for link in part(archive, "xl/_rels/workbook.bin.rels"):
        ident = link.attrib["Id"]
        relation = link.attrib["Type"]
        if ident in seen or any(
            t in relation.casefold() for t in ("vba", "macrosheet", "activex")
        ):
            raise ValueError("invalid_file")
        seen.add(ident)
        kind = relation.removeprefix(REL + "/")
        if kind not in {"worksheet", "styles", "sharedStrings"}:
            continue
        target = link.attrib["Target"]
        path = target[1:] if target.startswith("/") else "xl/" + target
        if (
            relation != REL + "/" + kind
            or link.get("TargetMode", "Internal") != "Internal"
            or not valid_path(path)
            or not path.startswith("xl/")
            or not path.endswith(".bin")
            or path in paths
            or declared.get("/" + path) != MIME + kind
        ):
            raise ValueError("invalid_file")
        archive.getinfo(path)
        paths.add(path)
        if kind == "worksheet":
            sheets[ident] = path
        elif kind not in tables:
            tables[kind] = path
        else:
            raise ValueError("invalid_file")
    for kind in ("styles", "sharedStrings"):
        if "/xl/" + kind + ".bin" in declared and kind not in tables:
            raise ValueError("invalid_file")
    return sheets, tables


def sheets(archive: ZipFile, issues: SheetIssues) -> Iterator[Chunk]:
    links, tables = targets(archive)
    names: set[str] = set()
    sheet_ids: set[int] = set()
    visible: list[tuple[str, str]] = []
    mac = False
    bundle = 0
    for kind, body in records(archive.read(BOOK), 131, 132):
        if kind == 153:
            mac = bool(unsigned(body) & 1)
        elif kind == 143 and bundle == 0:
            bundle = 1
        elif kind == 144 and bundle == 1:
            bundle = 2
        elif kind in (143, 144):
            raise ValueError("invalid_file")
        elif kind == 156:  # BrtBundleSh
            state = unsigned(body)
            sheet_id = unsigned(body, 4)
            if (
                bundle != 1
                or state > 2
                or sheet_id in sheet_ids
                or not 1 <= sheet_id <= 65535
            ):
                raise ValueError("invalid_file")
            sheet_ids.add(sheet_id)
            key, offset = wide(body, 8, 255)
            name, stop = wide(body, offset, 31)
            sheet_name(name, names)
            if stop != len(body):
                raise ValueError("invalid_file")
            path = links.pop(key)
            if state == 0:
                visible.append((name, path))
    if bundle != 2 or links:
        raise ValueError("invalid_file")
    values = Values(
        formats(archive.read(tables["styles"])) if "styles" in tables else [""],
        strings(archive.read(tables["sharedStrings"]))
        if "sharedStrings" in tables
        else [],
        mac,
    )
    for name, path in visible:
        yield from cells(rows(archive.read(path), name, values, issues), name)


def rows(data: bytes, name: str, values: Values, issues: SheetIssues) -> Iterator[Row]:
    hidden: set[int] = set()
    last_column = -1
    phase = 0
    current = 0
    skip = False
    column = -1
    content: dict[int, str] = {}
    errors: dict[int, CellIssueKind] = {}
    for kind, body in records(data, 129, 130):  # BrtBeginSheet / BrtEndSheet
        if kind == 60:  # BrtColInfo
            first, last = unsigned(body), unsigned(body, 4)
            if last >= MAX_COL:
                raise ValueError("parser_limit")
            if phase or not last_column < first <= last:
                raise ValueError("invalid_file")
            last_column = last
            if unsigned(body, 16, 2) & 1 or unsigned(body, 8) == 0:
                hidden.update(range(first, last + 1))
        elif kind == 145:  # BrtBeginSheetData
            if phase:
                raise ValueError("invalid_file")
            phase = 1
        elif kind in (0, 146):  # BrtRowHdr or BrtEndSheetData
            if phase != 1:
                raise ValueError("invalid_file")
            if current:
                issues.record(name, current, errors)
                if content:
                    yield current, content
            if kind == 146:
                phase = 2
                continue
            row = unsigned(body) + 1
            if row > MAX_ROW:
                raise ValueError("parser_limit")
            if row <= current or len(body) != 17 + unsigned(body, 13) * 8:
                raise ValueError("invalid_file")
            current = row
            column = -1
            content = {}
            errors = {}
            flags = body[11]
            skip = bool(flags & 16 or (flags & 32 and not unsigned(body, 8, 2)))
        elif 1 <= kind <= 18 or kind == 62:
            if phase != 1 or not current:
                raise ValueError("invalid_file")
            # Some writers omit the column on contiguous cells. Move even
            # over blanks or hidden cells to preserve physical addresses.
            if 12 <= kind <= 18:
                if column < 0:
                    raise ValueError("invalid_file")
                column += 1
                kind -= 11
            else:
                index = unsigned(body)
                if index <= column:
                    raise ValueError("invalid_file")
                column = index
                body = body[4:]
            if column >= MAX_COL:
                raise ValueError("parser_limit")
            if skip or column in hidden:
                continue
            style = unsigned(body, 0, 3)
            value = values.read(kind, style, body[4:])
            if value is None:
                errors[column + 1] = "error"
            elif value:
                content[column + 1] = value
    if phase != 2:
        raise ValueError("invalid_file")
