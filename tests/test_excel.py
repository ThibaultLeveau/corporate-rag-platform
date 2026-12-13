from typing import Literal
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from service import embeddings, generation, ingestion
from service.blocks import Cell
from service.errors import Problem
from service.excel import formatted
from tests import fixtures
from tests.excel import binary, modern
from tests.test_access import add, create, organization
from tests.test_imports import archive, zipped
from tests.test_knowledge import assign, configured, drain, file, publish


@pytest.mark.parametrize("fmt", ["xls", "xlsx"])
@pytest.mark.parametrize("mac", [False, True])
def test_excel_origins(fmt: Literal["xls", "xlsx"], mac: bool) -> None:
    passages = ingestion.extract(fmt, (binary if fmt == "xls" else modern)(mac))
    assert "MASKED" not in str(passages)
    found = {
        c.location.address: c.location.value
        for c in passages
        if isinstance(c.location, Cell) and c.location.address.endswith("2")
    }
    assert found == {
        "A2": "Incident P1",
        "B2": "15 %",
        "C2": "2028-02-29",
        "D2": "2027-05-07 09:15",
        "E2": "1250.25 €",
        "F2": "000423",
        "G2": "15 minutes",
    }


@pytest.mark.parametrize(
    ("raw", "code", "expected"),
    [
        ("1.5", "[h]:mm:ss", "36:00:00"),
        ("0.625", "h:mm AM/PM", "15:00"),
        ("61", "yyyy-mm-dd", "1900-03-01"),
        ("59", "m/d/yy", "1900-02-28"),
        ("-0.12345", "0.00%;[Red](0.00%)", "-12.35 %"),
        ("0", "0.0%;-0.0%;;@", ""),
        ("12.5", '"$"#,##0.00', "12.50 $"),
        ("75.125", '0.00 "EUR"', "75.13 EUR"),
        ("149", '0" € HT"', "149 € HT"),
        ("-61", '0" € HT";0" € TTC"', "-61 € TTC"),
        ("1.5", '0.00" kg"', "1.50 kg"),
        ("12", '0" kWh"', "12 kWh"),
        ("7", '0" EXAMPLE"', "7"),
        ("7", "0\\%", "7"),
        ("03", "General", "03"),
        ("0.15", "0.0#%", "15.0 %"),
        ("1.55", "0.00", "1.55"),
    ],
)
def test_excel_formats(raw: str, code: str, expected: str) -> None:
    assert formatted(raw, code, False) == expected


def test_invalid_workbooks() -> None:
    blob = binary()
    # A BIFF FILEPASS record following the global BOF is never evaluated.
    assert blob[512:516] == b"\x09\x08\x10\x00"
    encrypted = blob[:532] + b"\x2f\x00\x04\x00" + blob[536:]
    with pytest.raises(Problem, match="encrypted"):
        ingestion.extract("xls", encrypted)
    for invalid in [
        blob[:548],
        blob.replace("Workbook".encode("utf-16le"), "NotExcel".encode("utf-16le")),
        modern(),
    ]:
        with pytest.raises(Problem, match="invalid_file"):
            ingestion.extract("xls", invalid)
    for raw, code in [
        ("60", "dd-mm-yyyy"),
        ("5e9999", "0%"),
        ("nan", "General"),
        ("2", "0" * 513),
    ]:
        with pytest.raises(ValueError):
            formatted(raw, code, False)


def test_workbook_permissions_and_provenance(
    operator: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(embeddings, "remote", fixtures.vectors)
    monkeypatch.setattr(generation, "request_provider", fixtures.reply)
    owner, org = organization(operator)
    lea = add(owner, org)
    root = create(owner, org, "branches", "Division")
    team = create(owner, org, "teams", "Atlas", root)
    assign(owner, org, lea, [team])
    configured(owner, org, "fixture")
    data = binary(True)
    for raw, kind in [(data, "xlsx"), (data, "txt"), (modern(), "xls")]:
        assert (
            lea.post(
                org + "/documents",
                json={"team_id": team, "title": "Wrong", **file(raw, kind)},
            ).status_code
            == 422
        )
    doc = publish(lea, org, "Tarifs", data, "xls", team_id=team)
    drain()
    base = org + "/documents/" + doc
    query = {"team_id": team, "question": "Quel taux pour l’incident P1 ?"}
    best = lea.post(org + "/search", json=query).json()[:5]
    assert any(
        p["location"]["address"] == "B2" and p["location"]["value"] == "15 %"
        for p in best
    )
    print("Excel rate Recall@5", 1.0)
    with patch.object(generation, "complete", wraps=generation.complete) as sent:
        response = lea.post(org + "/answers", json=query).raise_for_status().json()
        context = sent.call_args.args[-1]
        assert "15 %" in context and "MASKED" not in context and "12345" not in context
    turn = response["turns"][0]
    assert "15 %" in turn["answer"] and len(turn["citations"]) == 1
    ref = org + "/citations/" + turn["citations"][0]
    assert lea.get(ref).json()["location"] == {
        "kind": "cell",
        "address": "B2",
        "sheet": "Atlas",
        "heading": "Taux",
        "label": "Incident P1",
        "value": "15 %",
    }
    assert owner.get(ref).status_code == 404
    assert lea.post(base + "/versions", json=file(data[:548], "xls")).status_code == 202
    drain()
    assert lea.get(base).json()["latest"]["state"] == "failed"
    assert lea.get(ref).is_success
    assert lea.get(base + "/versions/1/file?original=true").content == data
    assign(owner, org, lea, [])
    for url in (base, ref, base + "/versions/1/file?original=true"):
        assert lea.get(url).status_code == 404
    assert not lea.get(org + "/conversations").json()
    batch = (
        owner.post(
            org + "/imports/zip", json=zipped(archive({"Rates/Atlas.XLS": data}))
        )
        .raise_for_status()
        .json()
    )
    item = (
        owner.put(org + "/imports/" + batch["id"] + "/items/1", json={})
        .raise_for_status()
        .json()
    )
    drain()
    published = org + "/documents/" + item["document_id"]
    assert owner.get(published).json()["published"] == 1
    assert owner.get(published + "/versions/1/file?original=true").content == data
