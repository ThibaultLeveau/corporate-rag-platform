"""Retrieve a visible stored value with its own heading, year and physical address."""

import json
from unittest.mock import patch
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from service import embeddings, generation, identity, ingestion, retrieval
from service.blocks import Cell
from service.db import engine
from service.errors import Problem
from service.schemas import Search
from service.segments import cells
from service.visibility import visibility
from tests import excel, fixtures, office, xlsb
from tests.price_book import workbook
from tests.test_access import add, create, organization
from tests.test_folders import folder
from tests.test_knowledge import assign, configured, drain, file, publish
from tests.test_maintenance import elapse

FR = "Quel est le tarif Pro 2026 ?"
EN = "What is the Pro price for 2026?"


@pytest.fixture(autouse=True)
def deterministic(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(embeddings, "remote", fixtures.vectors)
    monkeypatch.setattr(generation, "request_provider", fixtures.reply)


def test_single_column_header_is_preserved() -> None:
    parts = list(cells([(1, {3: "Location"}), (3, {3: "Atlas"})], "Sales"))
    assert parts[1].location == Cell(
        sheet="Sales", address="C3", heading="Location", value="Atlas"
    )


def test_verifiable_stored_price_and_sheet_identity() -> None:
    rows = ingestion.extract("xlsx", workbook())
    assert len(rows) == 22
    assert "MASKED" not in str(rows) and "999 €" not in str(rows)
    assert "100+200" not in str(rows) and "148+1" not in str(rows)
    cells = {
        (c.location.sheet, c.location.address): c.location
        for c in rows
        if isinstance(c.location, Cell)
    }
    assert cells["Tarifs 2026", "D12"] == Cell(
        sheet="Tarifs 2026",
        address="D12",
        heading="Tarif / Price",
        label="Pro",
        value="149 € HT",
    )
    assert cells["Tarifs 2025", "D12"].value == "119 € HT"
    assert cells["Tarifs 2026", "B12"].value == "2026-01-01"
    with pytest.raises(Problem, match="invalid_file"):
        ingestion.extract("xlsx", workbook(duplicate=True))


@pytest.mark.parametrize("question", [FR, EN])
@pytest.mark.parametrize(
    ("fmt", "sample"),
    [("xlsx", workbook()), ("xlsb", xlsb.workbook())],
    ids=["xlsx", "xlsb"],
)
def test_sheet_ranking_and_opening(
    operator: TestClient, question: str, fmt: str, sample: bytes
) -> None:
    owner, org = organization(operator)
    outside, second = organization(operator, "Orion")
    configured(owner, org, "prices")
    author = add(owner, org)
    reader = add(owner, org)
    root = create(owner, org, "branches", "Sales")
    team = create(owner, org, "teams", "Api", root)
    sibling = create(owner, org, "teams", "Other", root)
    assign(owner, org, author, [team, sibling])
    assign(owner, org, reader, [team])
    parent = folder(author, org, "Pro", team_id=team)
    publish(
        author,
        org,
        "Pro price 2026 tarif",
        workbook(price=888),
        "xlsx",
        team_id=sibling,
    )
    publish(
        author, org, "Pro price 2026 tarif", workbook(price=777), "xlsx", team_id=team
    )
    doc = publish(author, org, "Atlas", sample, fmt, team_id=team, folder_id=parent)
    drain()
    base = org + "/documents/" + doc
    scope = {"folder_id": parent, "team_id": team, "question": question}
    query = Search.model_validate(scope)
    ranks = []
    receipts = []
    with Session(engine) as db:
        rights = visibility(
            db,
            UUID(org.split("/")[-1]),
            identity.identify(db, reader.cookies["corporate"]),
        )
        for hybrid in (False, True):
            hits = retrieval.search(db, rights, query, hybrid=hybrid)
            assert all(str(hit.document_id) == doc for hit in hits)
            ranks.append(
                next(
                    (
                        i
                        for i, h in enumerate(hits, 1)
                        if isinstance(h.location, Cell)
                        and h.location.sheet == "Tarifs 2026"
                        and h.location.address == "D12"
                    ),
                    None,
                )
            )
            receipts.append(int(any("149 € HT" in h.body for h in hits[:5])))
    print(
        "Price",
        fmt,
        question,
        "ranks",
        ranks,
        "full value Recall@5 lexical / hybrid",
        receipts,
    )
    assert ranks == [1, 1] and receipts == [1, 1]
    result = reader.post(org + "/search", json=scope).raise_for_status().json()[0]
    assert result["location"]["address"] == "D12"
    assert result["location"]["sheet"] == "Tarifs 2026"
    with patch.object(generation, "complete", wraps=generation.complete) as outbound:
        chat = reader.post(org + "/answers", json=scope).raise_for_status().json()
        prompt = json.loads(outbound.call_args.args[-1])
        assert "149 € HT" in str(prompt)
        for word in ("MASKED", "888 €", "777 €", "999 €", "100+200"):
            assert word not in str(prompt)
    answer = chat["turns"][0]
    assert "149 € HT" in answer["answer"] and answer["citations"] == [result["id"]]
    path = org + "/citations/" + result["id"] + "/row"
    proof = reader.get(path).raise_for_status().json()
    assert (
        proof["row"] == 12
        and proof["sheet"] == "Tarifs 2026"
        and proof["range"] == "A12:E12"
    )
    assert proof["offset"] == 0 and proof["total"] == 4 and proof["target"] == 2
    assert [c["cell"]["address"] for c in proof["items"]] == [
        "A12",
        "B12",
        "D12",
        "E12",
    ]
    assert proof["items"][2]["passage_id"] == result["id"]
    assert proof["items"][2]["cell"] == result["location"]
    assert proof["items"][1]["cell"]["value"] == "2026-01-01"
    assert "119 €" not in str(proof) and "MASKED" not in str(proof)
    page = reader.get(path + "?limit=2").json()
    assert page["offset"] == 2 and page["items"] == proof["items"][2:]
    assert reader.get(path + "?offset=0&limit=2").json()["items"] == proof["items"][:2]
    assert reader.get(path + "?limit=21").status_code == 422
    assert (
        outside.get(path.replace(org, second)).status_code
        == owner.get(path).status_code
        == 404
    )
    assign(owner, org, reader, [sibling])
    assert reader.get(path).status_code == 404
    author.post(
        base + "/versions", json=file(workbook(price=169), "xlsx")
    ).raise_for_status()
    drain()
    assert author.get(path).status_code == 404
    changed = author.post(org + "/search", json=scope).raise_for_status().json()[0]
    assert "169 € HT" in changed["body"]
    latest = org + "/citations/" + changed["id"] + "/row"
    assert author.get(latest).is_success
    elapse(doc)
    assert author.get(latest).status_code == 404


@pytest.mark.parametrize(
    ("fmt", "data", "address", "value"),
    [
        ("xlsx", office.spreadsheet(), "C7", "15 minutes"),
        ("xls", excel.binary(), "B2", "15 %"),
        ("ods", office.odf("ods"), "AA5", "Atlas"),
        ("csv", b"Items,Values\nAtlas,15 minutes", "B2", "15 minutes"),
        ("tsv", b"Items\tValues\nAtlas\t15 minutes", "B2", "15 minutes"),
    ],
)
def test_rows_across_spreadsheet_readers(
    operator: TestClient, fmt: str, data: bytes, address: str, value: str
) -> None:
    owner, org = organization(operator)
    doc = publish(owner, org, "Atlas", data, fmt)
    drain()
    url = org + "/documents/" + doc + "/passages"
    passages = owner.get(url).raise_for_status().json()
    cited = next(p for p in passages if p["location"]["address"] == address)
    proof = (
        owner.get(org + "/citations/" + cited["id"] + "/row").raise_for_status().json()
    )
    target = proof["items"][proof["target"] - proof["offset"]]
    assert target["passage_id"] == cited["id"]
    assert target["cell"] == cited["location"] and target["cell"]["value"] == value
    # The forbidden numeric value can also occur in a random passage UUID.
    for item in proof["items"]:
        identifier = item.pop("passage_id")
        assert str(UUID(identifier)) == identifier
    assert "MASKED" not in str(proof) and "12345" not in str(proof)


def test_long_cells_keep_segment_identity(operator: TestClient) -> None:
    owner, org = organization(operator)
    doc = publish(
        owner, org, "Atlas", b"Items,Values\nAtlas," + b"same text " * 150, "csv"
    )
    drain()
    body = owner.get(org + "/documents/" + doc + "/passages").raise_for_status().json()
    targets = [p for p in body if p["location"]["address"] == "B2"]
    assert len(targets) > 2
    url = org + "/citations/" + targets[1]["id"] + "/row"
    proof = owner.get(url).raise_for_status().json()
    assert proof["target"] == 2
    assert proof["items"][2]["segment"] == 2
    assert proof["items"][2]["segments"] == len(targets)
    assert proof["items"][2]["passage_id"] == targets[1]["id"]
