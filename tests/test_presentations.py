"""Preserve slide reading order and table coordinates without indexing hidden or speaker text."""

from io import BytesIO
from pathlib import Path
from unittest.mock import patch
from uuid import UUID
from zipfile import ZipFile

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from service import embeddings, generation, identity, ingestion, retrieval
from service.blocks import Cell, Slide
from service.db import engine
from service.errors import Problem
from service.schemas import Search
from service.visibility import visibility
from tests import fixtures, xlsb
from tests.test_access import add, create, organization
from tests.test_knowledge import assign, configured, drain, publish

FR = "Quel est le tarif Pro France 2026 ?"
EN = "What is the Pro France price for 2026?"


def deck(fmt: str) -> bytes:
    return Path(__file__).with_name("data").joinpath("atlas." + fmt).read_bytes()


@pytest.mark.parametrize("fmt", ["pptx", "odp", "ppt"])
def test_visible_blocks_and_duplicate_coordinates(fmt: str) -> None:
    chunks = ingestion.extract(fmt, deck(fmt))
    assert "MASKED" not in str(chunks) and "809 €" not in str(chunks)
    assert len(chunks) == 15
    assert chunks[0].location == Slide(number=1)
    assert chunks[1].location == Slide(number=3, block=1)
    assert chunks[-1].location == Slide(number=3, block=4)
    assert chunks[-1].body == "ATLAS-CATALOGUE"
    prices = [
        c.location
        for c in chunks
        if isinstance(c.location, Cell) and c.location.address == "B2"
    ]
    assert [(p.slide, p.block, p.label, p.heading, p.value) for p in prices] == [
        (3, 2, "Pro Belgique", "Tarif 2026 / Price 2026", "179 € HT"),
        (3, 3, "Pro France", "Tarif 2026 / Price 2026", "149 € HT"),
    ]


def changed(fmt: str, filename: str, before: str, after: str) -> bytes:
    with ZipFile(BytesIO(deck(fmt))) as source:
        entries = {name: source.read(name) for name in source.namelist()}
    assert before.encode() in entries[filename]
    entries[filename] = entries[filename].replace(before.encode(), after.encode(), 1)
    return xlsb.package(entries)


def test_saved_price_inside_a_slide_table_list() -> None:
    data = changed(
        "odp",
        "content.xml",
        "<text:p>149 € HT</text:p>",
        "<text:list><text:list-header><text:p><text:span>149 € HT</text:span></text:p>"
        '</text:list-header><text:list-item text:display="none">'
        "<text:p>MASKED</text:p></text:list-item></text:list>",
    )
    chunks = ingestion.extract("odp", data)
    assert "MASKED" not in str(chunks)
    assert any(
        isinstance(c.location, Cell)
        and c.location.address == "B2"
        and c.location.block == 3
        and c.location.value == "149 € HT"
        for c in chunks
    )


def test_hidden_shape_and_zero_width_column() -> None:
    name = "ppt/slides/slide3.xml"
    hidden = changed("pptx", name, '<p:cNvPr id="18"', '<p:cNvPr hidden="1" id="18"')
    shown = ingestion.extract("pptx", hidden)
    assert "Belgique" not in str(shown) and "179 €" not in str(shown)
    narrow = changed("pptx", name, '<a:gridCol w="2880000"/>', '<a:gridCol w="0"/>')
    shown = ingestion.extract("pptx", narrow)
    assert "Belgique" not in str(shown)
    assert any(
        isinstance(c.location, Cell)
        and c.location.address == "B2"
        and c.location.value == "179 € HT"
        for c in shown
    )


def test_native_navigation_and_hidden_groups() -> None:
    with ZipFile(BytesIO(deck("odp"))) as data:
        entries = {name: data.read(name) for name in data.namelist()}
    source = entries["content.xml"].decode()
    start = source.index('<draw:page draw:name="Tarifs"')
    end = source.index("</draw:page>", start)
    scene = """<draw:page draw:name="Ordered" draw:nav-order="second first">
        <draw:g xml:id="first"><draw:frame><draw:text-box><text:p>Last</text:p></draw:text-box></draw:frame>
        <draw:frame draw:display="none"><text:p>MASKED</text:p></draw:frame></draw:g>
        <draw:frame xml:id="second"><draw:text-box><text:p>First</text:p></draw:text-box></draw:frame>"""
    entries["content.xml"] = (source[:start] + scene + source[end:]).encode()
    chunks = ingestion.extract("odp", xlsb.package(entries))
    assert [c.body for c in chunks] == ["Atlas", "First", "Last"]
    entries["content.xml"] = entries["content.xml"].replace(
        b"second first", b"second second"
    )
    with pytest.raises(Problem, match="invalid_file"):
        ingestion.extract("odp", xlsb.package(entries))


def test_invalid_slide_relationship_and_repetition() -> None:
    external = changed(
        "pptx",
        "ppt/_rels/presentation.xml.rels",
        'Target="slides/slide3.xml"',
        'Target="https://invalid.example/a" TargetMode="External"',
    )
    repeated = changed(
        "odp",
        "content.xml",
        "<table:table-row ",
        '<table:table-row table:number-rows-repeated="0" ',
    )
    with pytest.raises(Problem, match="invalid_file"):
        ingestion.extract("pptx", external)
    with pytest.raises(Problem, match="parser_limit"):
        ingestion.extract("odp", repeated)


@pytest.mark.parametrize("fmt", ["pptx", "odp", "ppt", "key"])
@pytest.mark.parametrize("question", [FR, EN])
def test_scoped_slide_table(
    operator: TestClient, monkeypatch: pytest.MonkeyPatch, question: str, fmt: str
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
    slide = block = 2 if fmt == "key" else 3
    doc = publish(author, org, "Atlas", deck(fmt), fmt, team_id=team)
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
            positions = [
                i
                for i, p in enumerate(hits[:5], 1)
                if isinstance(p.location, Cell)
                and p.location.address == "B2"
                and p.location.value == "149 € HT"
            ]
            print(
                "Slide price",
                fmt,
                question,
                hybrid,
                "rank",
                positions[:1],
                "Recall@5",
                int(bool(positions)),
            )
            assert positions == [1]
            first = hits[0]
            assert isinstance(first.location, Cell)
            assert first.location.address == "B2" and first.location.block == block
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
    assert cell["slide"] == slide and cell["block"] == block
    row = reader.get(proof + "/row").raise_for_status().json()
    assert row["slide"] == slide and row["block"] == block and row["range"] == "A2:C2"
    assert [item["cell"]["value"] for item in row["items"]] == [
        "Pro France",
        "149 € HT",
        "12 mois",
    ]
    assert "Belgique" not in str(row) and "179 €" not in str(row)
    assert owner.get(proof + "/row").status_code == 404
    assign(owner, org, reader, [other])
    assert (
        reader.get(proof).status_code == reader.get(proof + "/row").status_code == 404
    )
