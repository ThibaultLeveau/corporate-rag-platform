# /// script
# requires-python = ">=3.12,<3.13"
# dependencies = ["numbers-parser==4.23.2"]
# ///
"""Build two fictitious price tables and mark one row and one column as hidden."""

from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from numbers_parser import Document
from numbers_parser.iwafile import IWAFile


def build(path: Path) -> None:
    document = Document(
        sheet_name="Tarifs 2026", table_name="Belgique", num_rows=13, num_cols=6
    )
    sheet = document.sheets[0]
    sheet.add_table("France", num_rows=13, num_cols=6)
    for name, price in (("France", 149), ("Belgique", 179)):
        table = sheet.tables[name]
        for address, text in {
            "A2": "Atlas",
            "A10": "Offre",
            "B10": "Début",
            "C10": "MASKED",
            "D10": "Tarif / Price",
            "E10": "Durée",
            "F10": "Remise",
            "A11": "Essential",
            "A12": "Pro",
            "C12": "MASKED",
            "E12": "12 mois" if price == 149 else "18 mois",
            "A13": "MASKED-ROW",
        }.items():
            table.write(address, text)
        table.write("B12", datetime(2026, 1, 1))
        table.set_cell_formatting("B12", "datetime", date_time_format="yyyy-MM-dd")
        table.write("D11", 99)
        table.write("D12", price)
        table.write("D13", 955)
        for cell in ["D11", "D12", "D13"]:
            table.set_cell_formatting(
                cell, "currency", currency_code="EUR", decimal_places=0
            )
        table.write("F12", 0.15)
        table.set_cell_formatting("F12", "percentage", decimal_places=0)
    with TemporaryDirectory() as tmp:
        target = Path(tmp) / "source.numbers"
        document.save(target)
        with ZipFile(target) as source:
            parts = {
                name: source.read(name)
                for name in source.namelist()
                if not name.startswith("preview")
            }
    files = {
        name: IWAFile.from_buffer(raw)
        for name, raw in parts.items()
        if name.endswith(".iwa")
    }
    objects = {
        entry.header.identifier: (name, entry.objects[0])
        for name, data in files.items()
        for chunk in data.chunks
        for entry in chunk.archives
        if len(entry.objects) == 1 and hasattr(entry.objects[0], "DESCRIPTOR")
    }
    changed = set()
    for name, model in objects.values():
        if model.DESCRIPTOR.full_name != "TST.TableModelArchive":
            continue
        changed.add(name)
        store = model.base_data_store
        model.number_of_hidden_columns = model.number_of_user_hidden_columns = 1
        model.number_of_hidden_rows = model.number_of_user_hidden_rows = 1
        for ident, index in [
            (store.columnHeaders.identifier, 2),
            (store.rowHeaders.buckets[0].identifier, 12),
        ]:
            entry, bucket = objects[ident]
            assert bucket.headers[index].index == index
            bucket.headers[index].hidingState = 1
            changed.add(entry)
    with ZipFile(path, "w") as archive:
        for name, value in parts.items():
            archive.writestr(
                ZipInfo(name),
                files[name].to_buffer() if name in changed else value,
                compress_type=ZIP_DEFLATED,
            )
    copy = Document(path)
    assert copy.sheets[0].tables["France"].cell("D12").value == 149
    assert copy.sheets[0].tables["Belgique"].cell("D12").value == 179


if __name__ == "__main__":
    build(Path("tests/data/atlas.numbers"))
