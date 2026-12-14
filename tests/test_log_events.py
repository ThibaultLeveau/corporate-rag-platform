"""Cite a single event and every physical line of its continuation."""

from unittest.mock import patch
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from service import embeddings, generation, identity, retrieval
from service.db import engine
from service.extract import parse
from service.schemas import Search
from service.visibility import visibility
from tests import fixtures
from tests.test_access import add, create, organization
from tests.test_knowledge import assign, configured, drain, publish
from tests.test_word_sources import EN, FR, document

EVENT = "2026-03-16T08:12:07Z INFO INC-0427 France\n  Support P1 sous 15 minutes.\n  Équipe de Lyon"


def test_identical_timestamps_and_leading_blanks() -> None:
    raw = document("log")
    for variant in (
        raw,
        raw.replace(b"\n", b"\r\n"),
        raw.replace(b"\n", b"\r"),
        raw.decode().encode("utf-16"),
    ):
        chunks = parse("log", variant)
        assert [c.body for c in chunks][1] == EVENT and len(chunks) == 3
        assert [
            (a["block"], a["lines"]["start"], a["lines"]["end"])
            for a in (c.model_dump()["location"] for c in chunks)
        ] == [(1, 2, 3), (2, 5, 7), (3, 8, 8)]
        assert all(c.model_dump()["location"]["role"] == "event" for c in chunks)
        assert chunks[1].fragment and chunks[1].fragment.text


@pytest.mark.parametrize(
    ("data", "reason"),
    [
        (b"%PDF-1.6", "invalid_file"),
        (b"{\\rtf1 HELLO}", "invalid_file"),
        (b"WARN \x1b[8msecret", "invalid_file"),
        ("INFO x\u202e.txt".encode(), "invalid_file"),
        (b"INFO \0bin", "invalid_file"),
        (b"INFO 123\n" * 1201, "parser_limit"),
        (b"x" * 320001, "parser_limit"),
    ],
)
def test_control_or_excessive_input(data: bytes, reason: str) -> None:
    with pytest.raises(ValueError, match=reason):
        parse("log", data)


def test_separate_headers_even_when_indented() -> None:
    raw = b"INFO first\n  at 0:12\n  [WARN] second\n  2026-03-17 01:02:03 third\nfourth\n\n  fifth\n"
    chunks = parse("log", raw)
    assert [c.body for c in chunks] == [
        "INFO first\n  at 0:12",
        "[WARN] second",
        "2026-03-17 01:02:03 third",
        "fourth",
        "fifth",
    ]
    assert [c.model_dump()["location"]["lines"]["start"] for c in chunks] == [
        1,
        3,
        4,
        5,
        7,
    ]


@pytest.mark.parametrize("question", [FR, EN])
def test_log_event(
    operator: TestClient, monkeypatch: pytest.MonkeyPatch, question: str
) -> None:
    monkeypatch.setattr(embeddings, "remote", fixtures.vectors)
    monkeypatch.setattr(generation, "request_provider", fixtures.reply)
    owner, org = organization(operator)
    outsider, _ = organization(operator, "Orion")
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
    doc = publish(author, org, "Atlas", document("log"), "log", team_id=team)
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
            positions = [i for i, p in enumerate(hits[:5], 1) if p.body == EVENT]
            print("Log event", question, hybrid, positions[:1])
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
    loc = data["location"]
    assert loc["role"] == "event" and loc["block"] == 2
    assert loc["lines"] == {"kind": "lines", "start": 5, "end": 7}
    context = reader.get(proof + "/section").raise_for_status().json()
    assert context["anchor"] == loc
    assert [item["text"] for item in context["items"]] == [EVENT]
    assert outsider.get(proof + "/section").status_code == 404
    assert owner.get(proof + "/section").status_code == 404
    assign(owner, org, reader, [other])
    assert (
        reader.get(proof).status_code
        == reader.get(proof + "/section").status_code
        == 404
    )


def test_long_event_does_not_open_neighbor(
    operator: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(embeddings, "remote", fixtures.vectors)
    owner, org = organization(operator)
    source = "INFO first\n  " + "résumé 😀 " * 160 + "INC-0427"
    doc = publish(owner, org, "Atlas", (source + "\nINFO unrelated").encode(), "log")
    drain()
    items = owner.get(org + "/documents/" + doc + "/passages").raise_for_status().json()
    assert len(items) > 3
    for part in items[:-1]:
        detail = (
            owner.get(org + "/citations/" + part["id"] + "/section")
            .raise_for_status()
            .json()
        )
        assert len(detail["items"]) == 1 and detail["items"][0]["text"] == source
        assert source[detail["start"] : detail["end"]] == part["body"]
        assert detail["anchor"]["lines"] == {"kind": "lines", "start": 1, "end": 2}


def test_identical_log_positions_in_two_attachments(
    operator: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from tests.test_articles import start
    from tests.test_attachment_citations import attach
    from tests.test_attachment_citations import publish as publish_article

    monkeypatch.setattr(embeddings, "remote", fixtures.vectors)
    author, org = organization(operator)
    path = start(author, org, markdown="## Atlas\n\nEscalade")
    raw = document("log")
    left = attach(author, path, raw, "First.log")
    right = attach(author, path, raw.replace(b"INC-0427", b"INC-0528"), "Second.log", 2)
    doc = publish_article(author, path, 3)
    drain()
    base = org + "/documents/" + doc
    passages = author.get(base + "/passages").raise_for_status().json()
    hit = [p for p in passages if "15 minutes" in p["body"]]
    assert len(hit) == 2
    assert {p["origin"]["attachment"]["id"] for p in hit} == {left, right}
    for item in hit:
        context = (
            author.get(org + "/citations/" + item["id"] + "/section")
            .raise_for_status()
            .json()
        )
        assert [x["text"] for x in context["items"]] == [item["body"]]
        assert context["anchor"]["block"] == 2
        expected = (
            "INC-0427" if item["origin"]["attachment"]["id"] == left else "INC-0528"
        )
        assert expected in item["body"]
