"""Distinguish a requested cell from its label and other values on that row."""

from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from service import embeddings, identity, probes, retrieval
from service.blocks import Cell
from service.db import engine
from service.schemas import Search
from service.visibility import visibility
from tests import fixtures
from tests.test_access import add, create, organization
from tests.test_folders import folder
from tests.test_knowledge import assign, drain, file, publish


@pytest.fixture(autouse=True)
def deterministic(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(embeddings, "remote", fixtures.vectors)


def table(header: str, value: str, width: int = 40, sep: str = ",") -> bytes:
    columns = [f"Incident {n}" for n in range(width)]
    rows = [
        ["Service", *columns, header],
        ["Incident P1", *(str(n) for n in range(width)), value],
        ["Incident P10", *("0" for _ in columns), "90 minutes"],
    ]
    return "\n".join(sep.join(row) for row in rows).encode()


@pytest.mark.parametrize(
    ("heading", "question", "value"),
    [
        ("Delay", "Quel délai pour un incident P1 ?", "15 minutes"),
        ("Délai", "What is the P1 incident delay?", "15 minutes"),
        ("Taux", "Incident P1 rate?", "15 %"),
        ("Taux de remise", "Incident P1 discount rate?", "15 %"),
        ("Rate", "Quel taux pour l’incident P1 ?", "15 %"),
        ("Délai", "Quel délai pour un incident P1 ?", "15 minutes"),
        ("Price", "What is the price for incident P1?", "149 €"),
    ],
)
def test_wide_row(
    operator: TestClient, heading: str, question: str, value: str
) -> None:
    owner, org = organization(operator)
    doc = publish(owner, org, "Atlas", table(heading, value), "csv")
    drain()
    ranks = []
    with Session(engine) as db:
        actor = identity.identify(db, owner.cookies["corporate"])
        rights = visibility(db, UUID(org.split("/")[-1]), actor)
        for hybrid in (False, True):
            rows = retrieval.search(
                db, rights, Search(question=question), hybrid=hybrid
            )
            assert all(str(p.document_id) == doc for p in rows)
            cells = [p.location for p in rows if isinstance(p.location, Cell)]
            found = next(
                (
                    i
                    for i, c in enumerate(cells, 1)
                    if c.address == "AP2" and c.value == value and c.heading == heading
                ),
                None,
            )
            print(
                "wide",
                heading,
                question[:3],
                hybrid,
                found,
                [c.address for c in cells[:5]],
            )
            ranks.append(found)
    assert ranks == [1, 1]


@pytest.mark.parametrize(("fmt", "sep"), [("csv", ","), ("tsv", "\t")])
def test_label_does_not_replace_the_requested_value(
    operator: TestClient, fmt: str, sep: str
) -> None:
    owner, org = organization(operator)
    branch = create(owner, org, "branches", "Sales")
    team = create(owner, org, "teams", "Atlas", branch)
    other = create(owner, org, "teams", "Other", branch)
    writer = add(owner, org)
    reader = add(owner, org)
    assign(owner, org, writer, [team, other])
    assign(owner, org, reader, [team])
    scope = folder(writer, org, "Incidents", team_id=team)
    doc = publish(
        writer,
        org,
        "Response",
        table("Delay", "15 minutes", 0, sep),
        fmt,
        team_id=team,
        folder_id=scope,
    )
    publish(
        writer, org, "Délai P1", table("Délai", "400 minutes", 0), "csv", team_id=other
    )
    publish(
        writer, org, "Délai P1", table("Délai", "500 minutes", 0), "csv", team_id=team
    )
    drain()
    query = {
        "team_id": team,
        "folder_id": scope,
        "question": "Quel délai pour un incident P1 ?",
    }
    url = org + "/documents/" + doc
    source = next(
        p
        for p in writer.get(url + "/passages").raise_for_status().json()
        if p["location"]["address"] == "B2"
    )
    checks = org + "/search-checks"
    saved = (
        writer.post(checks, json={**query, "passage_id": source["id"]})
        .raise_for_status()
        .json()
    )
    assert probes.process()
    check = checks + "/" + saved["id"]
    hits = reader.post(org + "/search", json=query).raise_for_status().json()
    print("cells", fmt, [h["location"]["address"] for h in hits])
    assert all(p["document_id"] == doc for p in hits)
    assert hits[0] == source and source["location"]["heading"] == "Delay"
    assert writer.get(check).raise_for_status().json()["rank"] == 1
    proof = org + "/citations/" + source["id"]
    assert reader.get(proof).raise_for_status().json() == source
    row = reader.get(proof + "/row").raise_for_status().json()
    assert row["items"][row["target"] - row["offset"]]["cell"] == source["location"]
    writer.post(
        url + "/versions", json=file(table("Delay", "35 minutes", 0, sep), fmt)
    ).raise_for_status()
    drain()
    assert reader.get(proof).status_code == 404
    assert (
        reader.post(org + "/search", json=query)
        .raise_for_status()
        .json()[0]["location"]["value"]
        == "35 minutes"
    )
    assert probes.process()
    assert writer.get(check).raise_for_status().json()["state"] == "changed"
    writer.delete(check).raise_for_status()
    assign(owner, org, reader, [])
    assert reader.post(org + "/search", json=query).status_code == 404


@pytest.mark.parametrize(
    ("heading", "question", "value"),
    [
        ("Duration", "Quelle durée pour un incident P1 ?", "10 h"),
        ("Amount", "Quel montant pour un incident P1 ?", "85 €"),
        ("Quantité", "What is the quantity for incident P1?", "25"),
        ("Tarif", "What is the price for incident P1?", "125 €"),
        ("Price", "Quel prix pour un incident P1 ?", "125 €"),
    ],
)
def test_column_coordinates(
    operator: TestClient, heading: str, question: str, value: str
) -> None:
    owner, org = organization(operator)
    publish(owner, org, "Atlas", table(heading, value), "csv")
    drain()
    first = (
        owner.post(org + "/search", json={"question": question})
        .raise_for_status()
        .json()[0]
    )
    assert first["location"] == {
        "kind": "cell",
        "address": "AP2",
        "sheet": None,
        "label": "Incident P1",
        "heading": heading,
        "value": value,
    }


def test_literal_header_qualifiers_and_year(operator: TestClient) -> None:
    owner, org = organization(operator)
    source = """Product,Price 2026,Tarif 2026,Price 2025,Rate,Taux de remise
Pro,149 €,165 €,2026 €,15 %,9 %
Enterprise,299 €,330 €,700 €,12 %,6 %"""
    publish(owner, org, "2026 Pro price", source.encode(), "csv")
    drain()
    for question, expected in [
        ("Quel tarif Pro 2026 ?", "C2"),
        ("Pro price 2026", "B2"),
        ("Quel tarif Pro 2025 ?", "D2"),
        ("Enterprise discount rate", "F3"),
        ("Quel taux de remise pour Pro ?", "F2"),
        ("Enterprise price 2026", "B3"),
    ]:
        first = (
            owner.post(org + "/search", json={"question": question})
            .raise_for_status()
            .json()[0]
        )
        assert first["location"]["address"] == expected, question
    empty = folder(owner, org, "Empty")
    query = {"question": "Pro price 2026", "folder_id": empty}
    assert owner.post(org + "/search", json=query).raise_for_status().json() == []
    foreign, other = organization(operator)
    hidden = publish(foreign, other, "Tarif 2026", source.encode(), "csv")
    drain()
    invalid = owner.post(
        org + "/search", json={"document_ids": [hidden], "question": "Pro price 2026"}
    )
    assert invalid.status_code == 404
    assert invalid.json() == {"code": "not_found"}


def test_no_heading_signal_without_a_row_or_known_words() -> None:
    assert retrieval.cell_terms(["delay"])["column_terms"] == ""
    assert retrieval.cell_terms(["inc", "p1", "amounts"])["column_terms"] == ""
