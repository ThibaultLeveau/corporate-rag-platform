"""BIFF12 visibility, stored results, broken structures and archive imports."""

from struct import pack

import pytest
from fastapi.testclient import TestClient

from service import embeddings, ingestion
from service.blocks import Cell
from service.errors import Problem
from tests import fixtures, xlsb
from tests.price_book import workbook
from tests.publications import msg
from tests.test_access import organization
from tests.test_imports import archive, zipped
from tests.test_knowledge import drain, file


@pytest.mark.parametrize(
    "source", [xlsb.SOURCE.read_bytes(), xlsb.workbook()], ids=["compact", "standard"]
)
def test_visible_cells_only(source: bytes) -> None:
    chunks = ingestion.extract("xlsb", source)
    assert [c.location for c in chunks] == [
        c.location for c in ingestion.extract("xlsx", workbook())
    ]
    assert len(chunks) == 22
    assert "MASKED" not in str(chunks) and "999 €" not in str(chunks)
    assert "955" not in str(chunks) and "300 €" not in str(chunks)
    report = chunks[-1].cell_issues
    assert report and report.errors == 2 and report.missing == 0
    assert [item.address for item in report.samples] == ["F12", "F12"]
    assert isinstance(chunks[-2].location, Cell)
    assert chunks[-2].location.value == "149 € HT"


def encrypted_package() -> bytes:
    raw = bytearray(msg())
    for source, replacement in [
        ("__properties_version1.0", "EncryptionInfo"),
        ("__substg1.0_001A001F", "EncryptedPackage"),
    ]:
        index = raw.index(source.encode("utf-16le"))
        label = (replacement + "\0").encode("utf-16le")
        raw[index : index + 66] = pack("<64sH", label, len(label))
    return bytes(raw)


def test_refuse_compound_envelope(operator: TestClient) -> None:
    owner, org = organization(operator)
    data = encrypted_package()
    with pytest.raises(Problem, match="encrypted"):
        ingestion.extract("xlsb", data)
    doc = (
        owner.post(
            org + "/documents", json={"title": "Protected", **file(data, "xlsb")}
        )
        .raise_for_status()
        .json()
    )
    drain()
    report = (
        owner.get(org + "/documents/" + doc["id"] + "/versions/1/diagnostic")
        .raise_for_status()
        .json()
    )
    assert report["state"] == "failed" and report["error"] == "encrypted"
    assert not report["retryable"]


@pytest.mark.parametrize(
    "variant",
    [
        "name",
        "outside",
        "record",
        "index",
        "macro",
        "styles",
        "repeat",
        "after",
        "reference",
        "visibility",
        "limit",
    ],
)
def test_invalid_structure(variant: str) -> None:
    parts = xlsb.parts()
    name = "xl/workbook.bin"
    links = "xl/_rels/workbook.bin.rels"
    sheet = "xl/worksheets/sheet2.bin"
    if variant == "name":
        parts[name] = parts[name].replace(
            "2026".encode("utf-16le"), "2025".encode("utf-16le")
        )
    elif variant == "outside":
        parts[links] = parts[links].replace(
            b'Id="rId2"', b'Id="rId2" TargetMode="External"'
        )
    elif variant == "record":
        parts[sheet] = parts[sheet][:-3] + b"\x80\x80\x80"
    elif variant == "index":
        parts[sheet] = parts[sheet].replace(
            pack("<BBIII", 7, 12, 0, 0, 7), pack("<BBIII", 7, 12, 0, 0, 9876)
        )
    elif variant == "macro":
        parts["xl/vbaProject.bin"] = b"macro"
    elif variant == "styles":
        del parts["xl/styles.bin"]
    elif variant == "repeat":
        parts[sheet] = parts[sheet].replace(
            pack("<BBI", 0, 25, 11), pack("<BBI", 0, 25, 10)
        )
    elif variant == "after":
        parts[sheet] += b"\x00\x00"
    elif variant == "reference":
        parts[links] = parts[links].replace(b"sheet2.bin", b"sheet1.bin")
    elif variant == "visibility":
        parts[name] = parts[name].replace(
            pack("<II", 2, 3) + pack("<I", 4), pack("<III", 4, 3, 4)
        )
    else:
        parts[sheet] = parts[sheet].replace(
            pack("<BBI", 0, 25, 12), pack("<BBI", 0, 25, 1048576)
        )
    with pytest.raises(
        Problem, match="parser_limit" if variant == "limit" else "invalid_file"
    ):
        ingestion.extract("xlsb", xlsb.package(parts))


def test_wrong_format() -> None:
    for fmt, data in [("xlsb", workbook()), ("xlsx", xlsb.workbook()), ("xlsb", msg())]:
        with pytest.raises(Problem, match="invalid_file"):
            ingestion.extract(fmt, data)


def test_xlsb_in_archive(operator: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(embeddings, "remote", fixtures.vectors)
    owner, org = organization(operator)
    blob = xlsb.workbook()
    plan = zipped(archive({"Rates/Atlas.xlsb": blob}))
    batch = (
        org
        + "/imports/"
        + owner.post(org + "/imports/zip", json=plan).raise_for_status().json()["id"]
    )
    owner.put(batch + "/items/1", json={}).raise_for_status()
    drain()
    item = owner.get(batch).raise_for_status().json()["items"][0]
    assert item["state"] == "ready" and "cell_issues" in item["progress"]["warnings"]
    doc = org + "/documents/" + item["document_id"]
    assert owner.get(doc).json()["latest"]["details"]["format"] == "xlsb"
    original = owner.get(doc + "/versions/1/file?original=true")
    assert (
        original.content == blob
        and original.headers["content-type"] == "application/octet-stream"
        and original.headers["content-disposition"].endswith("Atlas.xlsb")
    )
    legacy = owner.get(doc + "/versions/1/file")
    assert "149 € HT" in legacy.text and "MASKED" not in legacy.text
