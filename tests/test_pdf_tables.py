"""A visible amount must point back to its grid, physical page and attachment."""

from io import BytesIO
from pathlib import Path
from unittest.mock import patch
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from PIL import Image
from pypdf import PdfWriter
from sqlalchemy.orm import Session

from service import (
    embeddings,
    generation,
    identity,
    ingestion,
    page_jobs,
    pdf_grids,
    retrieval,
)
from service.blocks import CaptureSettings, Cell
from service.db import engine
from service.pdf_regions import pdf_page
from service.schemas import Search
from service.visibility import visibility
from tests import fixtures
from tests.test_access import add, create, organization
from tests.test_article_attachments import BINARY, reserve
from tests.test_articles import start
from tests.test_attachment_citations import attach
from tests.test_attachment_citations import publish as publish_article
from tests.test_knowledge import assign, configured, drain, file, publish
from tests.test_presentations import EN, FR
from tests.test_preview_only import no_file
from tests.test_scan_tables import SOURCE as SCAN
from tests.test_scan_tables import transcribe

SOURCE = Path(__file__).with_name("data") / "tables.pdf"


def test_same_address_with_different_prices() -> None:
    chunks = ingestion.extract("pdf", SOURCE.read_bytes())
    all_cells = [c for c in chunks if isinstance(c.location, Cell)]
    assert len(all_cells) == 36
    amounts = []
    for chunk in all_cells:
        loc = chunk.model_dump()["location"]
        assert loc["region"]["page_label"] == "T-04"
        if loc["address"] == "B2":
            amounts.append((chunk.page, loc["table"], loc["value"]))
            assert loc["heading"] == "Tarif / Price " + str(2024 + (chunk.page or 0))
            assert loc["label"] == (
                "Pro France" if loc["table"] == "2" else "Pro Belgique"
            )
            assert 0.35 < loc["region"]["left"] < loc["region"]["right"] < 0.69
    assert amounts == [
        (1, "1", "159 € HT"),
        (1, "2", "119 € HT"),
        (2, "1", "179 € HT"),
        (2, "2", "149 € HT"),
    ]


@pytest.fixture(autouse=True)
def deterministic(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(embeddings, "remote", fixtures.vectors)
    monkeypatch.setattr(generation, "request_provider", fixtures.reply)


@pytest.mark.parametrize("question", [FR, EN])
@pytest.mark.parametrize("source", [SOURCE, SCAN])
def test_pdf_table_evidence_and_scope(
    operator: TestClient, question: str, source: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    if source == SCAN:
        monkeypatch.setattr(page_jobs, "parse_page", transcribe)
    owner, org = organization(operator)
    outside, other = organization(operator, "Orion")
    configured(owner, org, "prices")
    author = add(owner, org)
    reader = add(owner, org)
    branch = create(owner, org, "branches", "Sales")
    team = create(owner, org, "teams", "Atlas", branch)
    sibling = create(owner, org, "teams", "Private", branch)
    assign(owner, org, author, [team, sibling])
    assign(owner, org, reader, [team])
    publish(
        author,
        org,
        "France Pro 2026",
        b"Pro France 2026 Tarif Price 400 EUR",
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
                **file(source.read_bytes(), "pdf"),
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
        for hybrid in (False, True):
            hits = retrieval.search(
                db, rights, Search(question=question), hybrid=hybrid
            )
            assert all(str(p.document_id) == doc for p in hits)
            pos = [
                i
                for i, p in enumerate(hits[:5], 1)
                if isinstance(p.location, Cell)
                and p.page == 2
                and p.location.table == "2"
                and p.location.address == "B2"
                and p.location.value == "149 € HT"
            ]
            ranks.append(pos)
            print("PDF table", question, hybrid, pos)
        assert ranks == [[1], [1]]
        first = hits[0]
    with patch.object(generation, "complete", wraps=generation.complete) as outbound:
        turn = (
            reader.post(org + "/answers", json={"question": question})
            .raise_for_status()
            .json()["turns"][0]
        )
    assert "400 EUR" not in str(outbound.call_args.args[-1])
    assert "149 € HT" in turn["answer"] and "179 €" not in turn["answer"]
    assert turn["citations"] == [str(first.id)]
    proof = "/citations/" + str(first.id)
    data = reader.get(org + proof).raise_for_status().json()
    assert data["page"] == 2 and data["location"]["region"]["page_label"] == "T-04"
    assert (
        data["origin"]["method"] == ("ocr" if source == SCAN else "native")
        and data["origin"]["kind"] == "cell"
    )
    row = reader.get(org + proof + "/row").raise_for_status().json()
    assert (
        row["page"] == 2
        and row["table"] == "2"
        and row["range"] == "A2:C2"
        and row["target"] == 1
    )
    assert [i["cell"]["value"] for i in row["items"]] == [
        "Pro France",
        "149 € HT",
        "12 mois",
    ]
    only = reader.get(org + proof + "/row?limit=1").raise_for_status().json()
    assert (
        only["offset"] == 1
        and only["total"] == 3
        and only["items"] == row["items"][1:2]
    )
    version = "/documents/" + doc + "/versions/1"
    crop = version + "/regions/" + str(data["position"])
    if preview:
        no_file(reader, org + version)
        assert reader.get(org + crop).status_code == 404
    else:
        response = reader.get(org + crop).raise_for_status()
        assert response.headers["content-type"] == "image/png"
        with Image.open(BytesIO(response.content)) as loaded:
            assert 140 < loaded.width < 610 and loaded.height < 240
    assign(owner, org, reader, [sibling])
    for route in [proof, proof + "/row", crop, version + "/file?original=true"]:
        for client, base in [
            (owner, org),
            (reader, org),
            (outside, org),
            (outside, other),
        ]:
            assert client.get(base + route).status_code == 404


def test_identical_attachment_tables_never_share_rows(operator: TestClient) -> None:
    owner, org = organization(operator)
    draft = start(owner, org, markdown="Policy")
    first = attach(owner, draft, SOURCE.read_bytes(), "One.pdf")
    slot = reserve(owner, draft, SOURCE.read_bytes(), "Two.pdf", 2, True)
    owner.put(
        slot + "/file?revision=3", content=SOURCE.read_bytes(), headers=BINARY
    ).raise_for_status()
    drain()
    second = slot.rsplit("/", 1)[1]
    doc = publish_article(owner, draft, revision=3)
    drain()
    path = org + "/documents/" + doc
    page = [
        p
        for off in range(0, 120, 20)
        for p in owner.get(path + "/passages?offset=" + str(off))
        .raise_for_status()
        .json()
        if p["body"].endswith("149 € HT")
    ]
    assert len(page) == 2
    assert {p["origin"]["attachment"]["id"] for p in page} == {first, second}
    for p in page:
        proof = org + "/citations/" + p["id"]
        row = owner.get(proof + "/row").raise_for_status().json()
        assert row["total"] == 3 and row["items"][1]["passage_id"] == p["id"]
        crop = path + "/versions/1/regions/" + str(p["position"])
        if p["origin"]["attachment"]["id"] == first:
            assert owner.get(crop).status_code == 404
        else:
            assert owner.get(crop).headers["content-type"] == "image/png"


def changed(old: bytes, new: bytes) -> bytes:
    writer = PdfWriter(clone_from=SOURCE)
    page = writer.pages[1]
    content = page.get_contents()
    assert content is not None
    original = content.get_data()
    assert old in original
    content.set_data(original.replace(old, new, 1))
    page.replace_contents(content)
    result = BytesIO()
    writer.write(result)
    return result.getvalue()


@pytest.mark.parametrize(
    "old,new",
    [
        (b"n 420 197 m 420 89 l S", b""),
        (b"n 420 197 m 420 89 l S", b"n 420 161 m 420 89 l S"),
        (b"236 138 Tm", b"218 138 Tm"),
        (b"(Pro France)", b"()"),
    ],
)
def test_ambiguous_grid_never_assigns_the_price_to_a_cell(
    old: bytes, new: bytes
) -> None:
    result = pdf_page(changed(old, new), CaptureSettings(enabled=False), 2, 0)
    assert result.status == "native"
    assert any("149 € HT" in c.body for c in result.chunks)
    assert not any(
        isinstance(c.location, Cell) and "149" in c.body for c in result.chunks
    )
    assert any(
        isinstance(c.location, Cell) and c.location.value == "179 € HT"
        for c in result.chunks
    )


def test_overpainted_cell_never_becomes_evidence() -> None:
    writer = PdfWriter(clone_from=SOURCE)
    page = writer.pages[1]
    content = page.get_contents()
    assert content is not None
    content.set_data(content.get_data() + b"\n1 g 232 130 155 26 re f\n")
    page.replace_contents(content)
    output = BytesIO()
    writer.write(output)
    result = pdf_page(output.getvalue(), CaptureSettings(enabled=False), 2, 0)
    assert result.layer_warning == "hidden"
    assert "149" not in str([c.body for c in result.chunks])


def test_table_graphics_have_a_work_limit() -> None:
    image = Image.new("L", (800, 1300), 1)
    for n in range(0, 1300, 2):
        image.paste(0, (0, n, 800, n + 1))
    with pytest.raises(ValueError, match="parser_limit"):
        pdf_grids.strokes(image, 100)


def test_approval_allows_private_visual_review_only_for_author(
    operator: TestClient,
) -> None:
    owner, org = organization(operator)
    user = add(owner, org)
    owner.put(org + "/capture", json={"validation": "all"}).raise_for_status()
    doc = (
        owner.post(
            org + "/documents",
            json={
                "title": "Rates",
                "preview_only": True,
                **file(SOURCE.read_bytes(), "pdf"),
            },
        )
        .raise_for_status()
        .json()["id"]
    )
    drain()
    base = org + "/documents/" + doc + "/versions/1"
    reviews = [
        owner.get(base + "/review", params={"offset": offset, "limit": 20})
        .raise_for_status()
        .json()
        for offset in range(0, 60, 20)
    ]
    target = next(
        p
        for batch in reviews
        for p in batch["items"]
        if p["chunk"]["body"].endswith("149 € HT")
    )
    crop = base + "/regions/" + str(target["position"])
    assert owner.get(crop).headers["content-type"] == "image/png"
    assert user.get(crop).status_code == 403
    owner.post(
        base + "/review", json={"revision": reviews[0]["revision"], "action": "approve"}
    ).raise_for_status()
    drain()
    assert owner.get(crop).status_code == user.get(crop).status_code == 404
