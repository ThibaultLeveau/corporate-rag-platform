"""Numbers tables reuse coordinates. A citation must never join them together."""

from io import BytesIO
from pathlib import Path
from unittest.mock import patch
from uuid import UUID
from zipfile import ZipFile

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from service import embeddings, generation, identity, ingestion, retrieval
from service.blocks import Cell
from service.db import engine
from service.errors import Problem
from service.iwork import Archive, Message, Object, snappy
from service.number_values import Values
from service.numbers import hidden, tables
from service.schemas import Search
from service.sheet_issues import SheetIssues
from service.visibility import visibility
from tests import fixtures, xlsb
from tests.test_access import add, create, organization
from tests.test_knowledge import assign, configured, drain, publish

BOOK = Path(__file__).with_name("data").joinpath("atlas.numbers").read_bytes()
FR = "Quel est le tarif Pro France 2026 ?"
EN = "What is the France Pro price for 2026?"


def test_hidden_sheet_and_ambiguous_names() -> None:
    with ZipFile(BytesIO(BOOK)) as archive:
        bundle = Archive.load(archive)
    sheet = bundle.read(1, 1).reference(1)
    original = bundle.objects[sheet]
    assert original.body
    bundle.objects[sheet] = Object(2, original.body + bytes.fromhex("c80101"))
    assert not list(tables(bundle, SheetIssues()))
    bundle.objects[sheet] = original
    models = [
        bundle.read(ref.number(1), 6000).reference(2)
        for ref in bundle.read(sheet, 2).children(2)
    ]
    model = bundle.objects[models[1]]
    assert model.body
    bundle.objects[models[1]] = Object(
        6001, model.body.replace(b"\x06France", b"\x08Belgique")
    )
    with pytest.raises(ValueError, match="invalid_file"):
        list(tables(bundle, SheetIssues()))


def test_hidden_positions_and_diagnostics() -> None:
    # UID (11, 12) is the second column, independently of record order.
    header = Object(6006, bytes.fromhex("12020800 12020801"))
    mapping = Object(6267, bytes.fromhex("0a04080b100c 1001"))
    bundle = Archive({1: header, 2: mapping})
    state = bytes.fromhex("120c120a12080a04080b100c1001")
    model = Message({7: [2], 15: [1], 46: [b"\x08\x02"], 70: [state]})
    store = Message({2: [b"\x08\x01"]})
    assert hidden(bundle, model, store, columns=True) == {1}
    model.fields[15] = [2]
    with pytest.raises(ValueError, match="invalid_file"):
        hidden(bundle, model, store, columns=True)
    values = Values(bundle, {}, {}, {})
    assert values.decode(bytes.fromhex("05040000000000000002000001000000")) == (
        "",
        "missing",
    )
    assert values.decode(bytes.fromhex("05080000000000000008000001000000")) == (
        "",
        "error",
    )
    # Saved zero, followed by a formula ID. No formula table is needed.
    assert values.decode(
        bytes.fromhex("050200000000000001020000")
        + (6176 << 113).to_bytes(16, "little")
        + b"\x01\0\0\0"
    ) == ("0", None)
    issues = SheetIssues()
    issues.record("Tarifs", 12, {4: "error"}, table="France")
    assert issues.samples[0].table == "France" and issues.samples[0].address == "D12"


def test_invalid_back_reference_and_overlapping_copy() -> None:
    assert snappy(bytes.fromhex("060461620e0200"), 6) == b"ababab"
    with pytest.raises(ValueError, match="invalid_file"):
        snappy(bytes.fromhex("060461620e0300"), 6)


def test_visible_numbers_tables() -> None:
    chunks = ingestion.extract("numbers", BOOK)
    assert "MASKED" not in str(chunks) and "955" not in str(chunks)
    values = {
        (x.location.table, x.location.address): x.location.value
        for x in chunks
        if isinstance(x.location, Cell)
    }
    assert len(values) == len(chunks) == 26
    assert values["Belgique", "D12"] == "179 €"
    assert values["France", "D12"] == "149 €"
    assert values["France", "B12"] == "2026-01-01"
    assert values["France", "F12"] == "15 %"
    assert all(c.section == "Tarifs 2026" for c in chunks)


@pytest.mark.parametrize(
    ("damage", "reason"),
    [
        ("wrong", "invalid_file"),
        ("broken", "invalid_file"),
        ("protected", "encrypted"),
        ("duplicate", "invalid_file"),
        ("overflow", "parser_limit"),
        ("incomplete", "invalid_file"),
    ],
)
def test_bad_numbers(damage: str, reason: str) -> None:
    with ZipFile(BytesIO(BOOK)) as archive:
        parts = {entry: archive.read(entry) for entry in archive.namelist()}
    document = "Index/Document.iwa"
    if damage == "wrong":
        raw = xlsb.workbook()
    else:
        if damage == "protected":
            parts[".iwpv2"] = b"protected"
        elif damage == "broken":
            parts[document] = parts[document][:-3]
        elif damage == "overflow":
            # 2 GiB advertised inside a tiny block, before any allocation.
            parts[document] = bytes.fromhex("000500008080808008")
        elif damage == "duplicate":
            parts["Index/Duplicate.iwa"] = parts[document]
        else:
            del parts[document]
        raw = xlsb.package(parts)
    with pytest.raises(Problem, match=reason):
        ingestion.extract("numbers", raw)


@pytest.mark.parametrize("question", [FR, EN])
def test_scoped_table_identity(
    operator: TestClient, monkeypatch: pytest.MonkeyPatch, question: str
) -> None:
    monkeypatch.setattr(embeddings, "remote", fixtures.vectors)
    monkeypatch.setattr(generation, "request_provider", fixtures.reply)
    owner, org = organization(operator)
    configured(owner, org, "prices")
    author = add(owner, org)
    reader = add(owner, org)
    branch = create(owner, org, "branches", "Sales")
    team = create(owner, org, "teams", "Atlas", branch)
    other = create(owner, org, "teams", "Other", branch)
    assign(owner, org, author, [team, other])
    assign(owner, org, reader, [team])
    publish(
        author,
        org,
        "France Pro 2026",
        b"Pro France 2026 Tarif Price 400 EUR",
        team_id=other,
    )
    doc = publish(author, org, "Atlas", BOOK, "numbers", team_id=team)
    drain()
    with Session(engine) as db:
        rights = visibility(
            db,
            UUID(org.split("/")[-1]),
            identity.identify(db, reader.cookies["corporate"]),
        )
        for hybrid in (False, True):
            hits = retrieval.search(
                db, rights, Search(question=question), hybrid=hybrid
            )
            assert all(str(p.document_id) == doc for p in hits)
            first = hits[0]
            assert isinstance(first.location, Cell)
            assert first.location.address == "D12" and first.location.table == "France"
            print("Numbers", question, hybrid, "Recall@5", int("149 €" in first.body))
    with patch.object(generation, "complete", wraps=generation.complete) as outbound:
        turn = (
            reader.post(org + "/answers", json={"question": question})
            .raise_for_status()
            .json()["turns"][0]
        )
    sent = str(outbound.call_args.args[-1])
    assert "MASKED" not in sent and "400 EUR" not in sent
    assert "149 €" in turn["answer"] and "179 €" not in turn["answer"]
    assert turn["citations"] == [str(first.id)]
    proof = org + "/citations/" + str(first.id)
    cell = reader.get(proof).raise_for_status().json()["location"]
    assert cell["sheet"] == "Tarifs 2026" and cell["table"] == "France"
    row = reader.get(proof + "/row").raise_for_status().json()
    assert row["table"] == "France" and row["range"] == "A12:F12"
    assert [item["cell"]["value"] for item in row["items"]] == [
        "Pro",
        "2026-01-01",
        "149 €",
        "12 mois",
        "15 %",
    ]
    assert "Belgique" not in str(row) and "179 €" not in str(row)
    assert owner.get(proof + "/row").status_code == 404
    assign(owner, org, reader, [other])
    assert (
        reader.get(proof).status_code == reader.get(proof + "/row").status_code == 404
    )
