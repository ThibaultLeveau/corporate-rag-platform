"""Keep simultaneous procedures separate and preserve both page identifiers."""

from io import BytesIO
from pathlib import Path
from unittest.mock import patch
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from PIL import Image
from pypdf import PdfWriter
from sqlalchemy.orm import Session

from service import embeddings, generation, identity, retrieval
from service.blocks import CaptureSettings, Region
from service.db import engine
from service.pdf_regions import pdf_page
from service.schemas import Search
from service.visibility import visibility
from tests import fixtures
from tests.test_access import add, create, organization
from tests.test_knowledge import assign, configured, drain, file, publish
from tests.test_preview_only import no_file
from tests.test_word_sources import EN, FR

SOURCE = Path(__file__).with_name("data") / "columns.pdf"
FRANCE = "France\nSupport P1 sous 15 minutes.\nRéférence INC-0427"


def test_print_order_and_crossing_title() -> None:
    raw = SOURCE.read_bytes()
    settings = CaptureSettings(enabled=False)
    cover = pdf_page(raw, settings, 1, 0)
    second = pdf_page(raw, settings, 2, 0)
    assert cover.status == second.status == "native"
    assert [c.body for c in second.chunks] == [
        "Permanence des équipes régionales",
        "Belgique\nSupport P1 sous 45 minutes.\nRéférence INC-0472",
        "Relais à Bruxelles\nJoindre le responsable belge.\nConsigner chaque relance.",
        FRANCE,
        "Relais à Lyon\nJoindre le responsable français.\nTransmettre le compte rendu.",
        "En cas de doute, consulter le registre des interventions.",
        "A-12",
    ]
    assert [c.model_dump()["location"].get("column") for c in second.chunks] == [
        None,
        1,
        1,
        2,
        2,
        None,
        None,
    ]
    for page, label in ((cover, "i"), (second, "A-12")):
        for chunk in page.chunks:
            assert chunk.page == page.number
            assert chunk.model_dump()["location"]["page_label"] == label
    region = second.chunks[3].location
    assert isinstance(region, Region)
    assert 0.53 < region.left < region.right < 0.84
    assert 0.25 < region.top < region.bottom < 0.40


@pytest.mark.parametrize(
    "label", ["Édition", "Q" * 97, "A\n12", "A\u202e12", " ", "A\u200b12"]
)
def test_duplicate_labels_cannot_change_physical_position(label: str) -> None:
    writer = PdfWriter(clone_from=SOURCE)
    for n in range(2):
        writer.set_page_label(n, n, prefix=label)
    buf = BytesIO()
    writer.write(buf)
    for index in (1, 2):
        page = pdf_page(buf.getvalue(), CaptureSettings(), index, 0)
        first = page.chunks[0]
        assert first.page == index
        loc = first.model_dump()["location"]
        assert loc.get("page_label") == ("Édition" if label == "Édition" else None)
        if label.strip():
            assert label not in first.body


@pytest.mark.parametrize("question", [FR, EN])
def test_country_and_reference_rank_and_revoke(
    operator: TestClient, monkeypatch: pytest.MonkeyPatch, question: str
) -> None:
    monkeypatch.setattr(embeddings, "remote", fixtures.vectors)
    monkeypatch.setattr(generation, "request_provider", fixtures.reply)
    owner, org = organization(operator)
    outside, _ = organization(operator, "Orion")
    configured(owner, org, "atlas")
    author, reader = add(owner, org), add(owner, org)
    branch = create(owner, org, "branches", "Europe")
    team = create(owner, org, "teams", "Support", branch)
    sibling = create(owner, org, "teams", "Sales", branch)
    assign(owner, org, author, [team, sibling])
    assign(owner, org, reader, [team])
    publish(
        author,
        org,
        "France P1 support",
        b"France P1 support INC-0427 400 minutes",
        team_id=sibling,
    )
    preview = question == EN
    doc = (
        author.post(
            org + "/documents",
            json={
                "title": "Atlas",
                "team_id": team,
                "preview_only": preview,
                **file(SOURCE.read_bytes(), "pdf"),
            },
        )
        .raise_for_status()
        .json()["id"]
    )
    drain()
    with Session(engine) as db:
        rights = visibility(
            db,
            UUID(org.split("/")[-1]),
            identity.identify(db, reader.cookies["corporate"]),
        )
        ranks = []
        for term in (question, "INC-0427"):
            for hybrid in (False, True):
                hits = retrieval.search(
                    db, rights, Search(question=term), hybrid=hybrid
                )
                assert all(str(p.document_id) == doc for p in hits)
                positions = [
                    i
                    for i, p in enumerate(hits[:5], 1)
                    if p.body == FRANCE and p.page == 2
                ]
                print("PDF columns", term, hybrid, positions)
                ranks.append(positions)
        assert ranks == [[1]] * 4
        first = hits[0]
    with patch.object(generation, "complete", wraps=generation.complete) as outbound:
        turn = (
            reader.post(org + "/answers", json={"question": question})
            .raise_for_status()
            .json()["turns"][0]
        )
    assert "400 minutes" not in str(outbound.call_args.args[-1])
    assert "15 minutes" in turn["answer"] and "45 minutes" not in turn["answer"]
    assert turn["citations"] == [str(first.id)]
    proof = org + "/citations/" + str(first.id)
    data = reader.get(proof).raise_for_status().json()
    assert data["page"] == 2 and data["location"]["page_label"] == "A-12"
    assert data["location"]["column"] == 2
    assert data["origin"]["method"] == "native"
    version = org + "/documents/" + doc + "/versions/1"
    crop = version + "/regions/" + str(data["position"])
    if preview:
        no_file(reader, version)
        assert reader.get(crop).status_code == 404
    else:
        response = reader.get(crop).raise_for_status()
        assert response.headers["content-type"] == "image/png"
        with Image.open(BytesIO(response.content)) as loaded:
            assert 511 < loaded.width < 750
    for client in (owner, outside):
        assert client.get(proof).status_code == client.get(crop).status_code == 404
    assign(owner, org, reader, [sibling])
    assert reader.get(proof).status_code == reader.get(crop).status_code == 404
    no_file(reader, version)


def test_equal_embeddings_prefer_the_matching_reference(
    operator: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(embeddings, "remote", fixtures.vectors)
    owner, org = organization(operator)
    configured(owner, org, "atlas")
    for n in range(10):
        publish(
            owner,
            org,
            "On call " + str(n),
            f"Belgique P1 support {n} minutes.".encode(),
        )
    target = publish(owner, org, "Atlas", SOURCE.read_bytes(), "pdf")
    drain()
    # The fixture vectors for every P1 line are identical. A random UUID
    # must not decide which regional office provides the first result.
    first = []
    for term in (FR, EN):
        hits = (
            owner.post(org + "/search", json={"question": term})
            .raise_for_status()
            .json()
        )
        ranks = [
            i
            for i, p in enumerate(hits, 1)
            if p["document_id"] == target and p["body"] == FRANCE
        ]
        print("PDF semantic ties", term, ranks)
        first.append(ranks)
    assert first == [[1], [1]]
