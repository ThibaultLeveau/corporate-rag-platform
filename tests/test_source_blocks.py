"""Inspectable provenance must obey the same version and scope rules as evidence."""

import hashlib
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import text

from service import embeddings, ingestion, scans
from service.blocks import CaptureSettings, Chunk, Region
from service.db import engine
from tests import fixtures
from tests.test_access import add, create, organization
from tests.test_knowledge import assign, drain, file, publish


@pytest.fixture(autouse=True)
def deterministic(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(embeddings, "remote", fixtures.vectors)


def test_normalized_ranges_and_two_identical_paragraphs(operator: TestClient) -> None:
    owner, org = organization(operator)
    first = (
        "Cafe\u0301\r\nProce\u0301\u00addure INC-0427.\r\n"
        + "PDK_3.4 – VDD_IO (3,3 V). " * 40
    )
    second = "Priorité P1 sous 15 minutes"
    raw = (first + "\r\n\r\n" + second + "\n\n" + second).encode()
    doc = publish(owner, org, "Support", raw)
    drain()
    url = org + "/documents/" + doc
    detail = url + "/versions/1/blocks"
    assert owner.get(detail + "?limit=21").status_code == 422
    result = owner.get(detail + "?limit=1").raise_for_status().json()
    assert result["total"] == 3 and len(result["items"]) == 1 and not result["legacy"]
    block = result["items"][0]
    assert block["kind"] == "paragraph" and block["method"] == "native"
    assert block["text"] == first
    assert block["normalized"].startswith(
        "Café\nProcédure INC-0427.\nPDK_3.4 – VDD_IO (3,3 V)."
    )
    assert set(block["transformations"]) == {
        "unicode_nfc",
        "line_endings",
        "soft_hyphen",
        "trim",
    }
    assert len(block["parts"]) >= 2
    for part in block["parts"]:
        value = block["normalized"][part["start"] : part["end"]]
        assert value == part["body"]
        assert part["sha256"] == hashlib.sha256(value.encode()).hexdigest()
        assert part["windows"] >= 1
        citation = owner.get(org + "/citations/" + part["id"]).raise_for_status().json()
        assert citation["origin"] == {
            "block_id": block["id"],
            "method": "native",
            "kind": "paragraph",
            "start": part["start"],
            "end": part["end"],
        }
        assert citation["body"] == value and "normalized" not in citation
    duplicate = owner.get(detail + "?offset=1").json()["items"]
    assert duplicate[0]["id"] != duplicate[1]["id"]
    hits = owner.post(org + "/search", json={"question": "INC-0427"}).json()
    assert hits[0]["origin"]["block_id"] == block["id"]
    owner.post(url + "/versions", json=file(raw)).raise_for_status()
    drain()
    again = owner.get(url + "/versions/2/blocks").json()["items"]
    assert [b["id"] for b in again] == [b["id"] for b in [block, *duplicate]]
    assert owner.get(org + "/citations/" + block["parts"][0]["id"]).status_code == 404
    assert owner.get(detail).json()["items"][0] == block
    owner.delete(url).raise_for_status()
    assert owner.get(detail).status_code == 404
    with engine.connect() as conn:
        assert not conn.scalar(
            text("SELECT 1 FROM source_blocks WHERE document_id=:doc"), {"doc": doc}
        )


def test_cell_context_is_not_source_text(operator: TestClient) -> None:
    owner, org = organization(operator)
    doc = publish(owner, org, "Rates", "Offre,Tarif HT\nPro,149 €".encode(), "csv")
    drain()
    path = org + "/documents/" + doc
    block = (
        owner.get(path + "/versions/1/blocks?offset=3")
        .raise_for_status()
        .json()["items"][0]
    )
    assert block["kind"] == "cell" and block["text"] == block["normalized"] == "149 €"
    assert block["location"]["address"] == "B2"
    assert block["parts"][0]["body"] == "Pro · Tarif HT\n149 €"
    assert block["parts"][0]["start"] == 0 and block["parts"][0]["end"] == 5
    assert owner.get(path + "/versions/1/diagnostic").json()["has_blocks"]


def test_block_counts_require_current_contribution(operator: TestClient) -> None:
    owner, org = organization(operator)
    other, elsewhere = organization(operator)
    team = create(
        owner, org, "teams", "API", create(owner, org, "branches", "Platform")
    )
    writer = add(owner, org)
    reader = add(owner, org)
    assign(owner, org, writer, [team])
    doc = publish(writer, org, "Restricted", b"Scoped proof", team_id=team)
    path = f"/documents/{doc}/versions/1/blocks"
    assert writer.get(org + path).status_code == 404
    drain()
    assert writer.get(org + path + "?offset=12").json() == {
        "legacy": False,
        "items": [],
        "total": 1,
    }
    for session, root in ((owner, org), (reader, org), (other, elsewhere)):
        result = session.get(root + path)
        assert result.status_code == 404 and "Scoped proof" not in result.text
    assign(owner, org, writer, [])
    assert writer.get(org + path).status_code == 404
    assert writer.get(org + path + "?offset=12").status_code == 404


def test_legacy_and_corrected_ocr_are_distinct(operator: TestClient) -> None:
    owner, org = organization(operator)
    doc = publish(owner, org, "Old", b"Existing")
    drain()
    path = org + "/documents/" + doc
    existing = owner.get(path + "/passages").json()[0]["id"]
    with engine.begin() as conn:
        conn.execute(
            text(
                "UPDATE passages SET location=NULL,block_id=NULL,source_start=NULL,source_end=NULL WHERE document_id=:doc"
            ),
            {"doc": doc},
        )
        conn.execute(
            text("DELETE FROM source_blocks WHERE document_id=:doc"), {"doc": doc}
        )
    assert owner.get(path + "/versions/1/blocks").json() == {
        "legacy": True,
        "items": [],
        "total": 0,
    }
    assert owner.get(org + "/citations/" + existing).json().get("origin") is None
    region = Region(left=0.1, top=0.1, right=0.8, bottom=0.2, confidence=60)
    owner.post(path + "/versions", json=file(b"Transcription")).raise_for_status()
    with patch.object(
        ingestion,
        "extract",
        return_value=[Chunk(body="I5 minutes", page=1, location=region)],
    ):
        drain()
    route = path + "/versions/2"
    assert owner.get(route + "/blocks").status_code == 404
    owner.post(
        route + "/review",
        json={"action": "correct", "position": 1, "body": "15 minutes", "revision": 1},
    ).raise_for_status()
    owner.post(
        route + "/review", json={"action": "approve", "revision": 2}
    ).raise_for_status()
    drain()
    block = owner.get(route + "/blocks").json()["items"][0]
    assert block["method"] == "corrected" and block["page"] == 1
    assert block["text"] == "15 minutes"


def test_correcting_a_long_ocr_line_leaves_each_other_piece_independent(
    operator: TestClient,
) -> None:
    owner, org = organization(operator)
    doc = publish(owner, org, "Atlas", b"Example")
    path = org + "/documents/" + doc + "/versions/1"
    image = Image.new("L", (1100, 100), 0)
    line = scans.Line("A" * 500 + " 51 minutes " + "B" * 120, (5, 5, 1095, 95), 61)
    with patch.object(scans, "orient", return_value=([line], 0, image.size)):
        chunks = list(scans.scan(image, 1, CaptureSettings()))
    assert len(chunks) == 2
    with patch.object(ingestion, "extract", return_value=chunks):
        drain()
    owner.post(
        path + "/review",
        json={
            "action": "correct",
            "position": 1,
            "body": chunks[0].body.replace("51 minutes", "15 minutes"),
            "revision": 1,
        },
    ).raise_for_status()
    owner.post(
        path + "/review", json={"action": "approve", "revision": 2}
    ).raise_for_status()
    drain()
    blocks = owner.get(path + "/blocks").raise_for_status().json()["items"]
    assert [b["method"] for b in blocks] == ["corrected", "ocr"]
    assert "15 minutes" in blocks[0]["text"] and "51 minutes" not in str(blocks)
    assert blocks[1]["text"] == "B" * 120
