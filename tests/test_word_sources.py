"""Keep identically named sections separate in Word and Writer."""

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
from service.schemas import Search
from service.visibility import visibility
from tests import fixtures, xlsb
from tests.test_access import add, create, organization
from tests.test_knowledge import assign, configured, drain, publish

FR = "Quel délai pour le support P1 France ?"
EN = "France P1 support delay?"
PATH = ["Atlas France", "Escalade"]
LABEL = "Atlas France › Escalade"
PROOF = "Support P1 sous 15 minutes."


def document(fmt: str) -> bytes:
    if fmt == "latex":
        fmt = "tex"
    return Path(__file__).with_name("data").joinpath("support." + fmt).read_bytes()


@pytest.mark.parametrize("fmt", ["docx", "odt", "rtf", "doc", "pages"])
def test_word_sources(fmt: str) -> None:
    chunks = ingestion.extract(fmt, document(fmt))
    assert "MASKED" not in str(chunks)
    assert [c.body for c in chunks[:10]] == [
        "Atlas Belgique",
        "Escalade",
        "Support P1 sous 45 minutes.",
        "Atlas France",
        "Escalade",
        PROOF,
        "Référence INC-0427",
        "Contacter la permanence.",
        "Archiver le dossier.",
        "Conservation 90 jours",
    ]
    for number, (chunk, role) in enumerate(
        zip(
            chunks[:10],
            [
                "heading",
                "heading",
                "paragraph",
                "heading",
                "heading",
                "paragraph",
                "footnote",
                "list",
                "list",
                "footnote" if fmt == "pages" else "endnote",
            ],
            strict=True,
        ),
        1,
    ):
        info = chunk.model_dump()["location"]
        assert (
            info["kind"] == "section"
            and info["role"] == role
            and info["block"] == number
        )
        if number >= 5:
            assert info["path"] == PATH and info["heading"] == 5
            assert chunk.section == LABEL
    assert len(chunks) == 14
    cell = chunks[-1].location
    assert isinstance(cell, Cell) and cell.table == "1"
    assert cell.address == "B2" and cell.value == "12 heures" and cell.label == "Opale"
    assert cell.heading == "Délai / Delay" and chunks[-1].section == LABEL


def changed(fmt: str, filename: str, before: str, after: str) -> bytes:
    with ZipFile(BytesIO(document(fmt))) as source:
        entries = {name: source.read(name) for name in source.namelist()}
    assert before.encode() in entries[filename]
    entries[filename] = entries[filename].replace(before.encode(), after.encode(), 1)
    return xlsb.package(entries)


@pytest.mark.parametrize(
    "fmt",
    [
        "docx",
        "odt",
        "rtf",
        "doc",
        "pages",
        "tex",
        "latex",
        "txt",
        "md",
        "html",
        "htm",
        "xhtml",
        "epub",
        "adoc",
        "asciidoc",
        "rst",
    ],
)
@pytest.mark.parametrize("question", [FR, EN])
def test_scoped_section(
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
        "France P1 support",
        b"Support P1 France 400 minutes",
        team_id=other,
    )
    doc = publish(author, org, "Atlas", document(fmt), fmt, team_id=team)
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
            positions = [
                i
                for i, p in enumerate(hits[:5], 1)
                if p.body == PROOF and p.section == LABEL
            ]
            print("Word source", fmt, question, hybrid, positions[:1])
            ranks.append(positions)
        assert ranks == [[1], [1]]
        first = hits[0]
    with patch.object(generation, "complete", wraps=generation.complete) as outbound:
        turn = (
            reader.post(org + "/answers", json={"question": question})
            .raise_for_status()
            .json()["turns"][0]
        )
    sent = str(outbound.call_args.args[-1])
    assert "MASKED" not in sent and "400 minutes" not in sent
    assert "15 minutes" in turn["answer"] and "45 minutes" not in turn["answer"]
    assert turn["citations"] == [str(first.id)]
    proof = org + "/citations/" + str(first.id)
    data = reader.get(proof).raise_for_status().json()
    assert data["location"]["path"] == PATH and data["location"]["block"] == 6
    context = reader.get(proof + "/section").raise_for_status().json()
    assert [item["block"] for item in context["items"]] == [5, 6, 7, 8, 9, 10]
    assert context["items"][1]["text"] == PROOF
    if fmt in ("txt", "md", "html", "htm", "xhtml", "epub"):
        assert data["location"]["lines"] == {"kind": "lines", "start": 11, "end": 11}
        assert context["items"][2]["lines"]["start"] == 13
        assert "VDD_IO" not in str(context)
    if fmt in ("adoc", "asciidoc", "rst"):
        line = 15 if fmt == "rst" else 14
        assert data["location"]["lines"] == {
            "kind": "lines",
            "start": line,
            "end": line,
        }
        assert context["items"][2]["lines"]["start"] == line + 2
        assert "VDD_IO" not in str(context)
    if fmt == "epub":
        assert context["anchor"]["chapter"] == 2
        assert "OPS-001" not in str(context)
        assert all(
            it["text"] != "Introduction au référentiel." for it in context["items"]
        )
    if fmt in ("tex", "latex"):
        lines = {"kind": "lines", "start": 13, "end": 14}
        assert data["location"]["lines"] == context["anchor"]["lines"] == lines
        assert context["items"][1]["lines"] == lines
        assert context["items"][2]["lines"]["start"] == 14
        assert "Calcul" not in str(context)
    assert "MASKED" not in str(context) and "Belgique" not in str(context)
    assert owner.get(proof + "/section").status_code == 404
    assign(owner, org, reader, [other])
    assert (
        reader.get(proof).status_code
        == reader.get(proof + "/section").status_code
        == 404
    )
