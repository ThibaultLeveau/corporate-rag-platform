"""Return the exact value at a path, even if a sibling team ranks first."""

import json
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

POSITIONS = {"json": 7, "jsonl": 2, "yaml": 6, "yml": 6, "ini": 6, "toml": 6}
VALUE = 'Support P1 = "15 minutes"'
POINTER = "/Atlas France/Support P1"


@pytest.mark.parametrize("fmt", POSITIONS)
def test_value_and_pointer(fmt: str) -> None:
    items = parse(fmt, document(fmt))
    assert len(items) == 5 and "MASKED" not in str(items)
    actual = items[2]
    assert actual.body == VALUE and actual.section == "Atlas France"
    loc = actual.model_dump()["location"]
    assert loc["data"]["pointer"] == POINTER and loc["block"] == 3
    assert loc["path"] == ["Atlas France"]
    assert loc["lines"]["start"] == loc["lines"]["end"] == POSITIONS[fmt]
    assert loc["data"].get("record") == (2 if fmt == "jsonl" else None)


@pytest.mark.parametrize("fmt", POSITIONS)
@pytest.mark.parametrize("question", [FR, EN])
def test_data_path(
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
                if p.body == VALUE and p.section == "Atlas France"
            ]
            print("Data path", fmt, question, hybrid, positions[:1])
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
    passage = json.loads(sent)["passages"][0]
    assert passage["text"] == VALUE
    assert passage["address"]["pointer"] == POINTER
    assert passage["address"].get("record") == (2 if fmt == "jsonl" else None)
    assert "15 minutes" in turn["answer"] and "45 minutes" not in turn["answer"]
    assert turn["citations"] == [str(first.id)]
    proof = org + "/citations/" + str(first.id)
    data = reader.get(proof).raise_for_status().json()
    loc = data["location"]
    assert loc["data"]["pointer"] == POINTER and loc["block"] == 3
    assert loc["lines"]["start"] == loc["lines"]["end"] == POSITIONS[fmt]
    context = reader.get(proof + "/section").raise_for_status().json()
    assert context["anchor"] == loc
    assert [item["block"] for item in context["items"]] == [3, 4]
    assert context["items"][0]["text"] == VALUE
    assert "INC-0427" in str(context) and "VDD_IO" not in str(context)
    assert "MASKED" not in str(context) and "Belgique" not in str(context)
    assert owner.get(proof + "/section").status_code == 404
    assign(owner, org, reader, [other])
    assert (
        reader.get(proof).status_code
        == reader.get(proof + "/section").status_code
        == 404
    )


@pytest.mark.parametrize(
    ("fmt", "payload"),
    [
        ("jsonl", b'{"cat":"old","delay":45}\n{"cat":"new","delay":15}\n'),
        ("yaml", b"---\ncat: old\ndelay: 45\n---\ncat: new\ndelay: 15\n"),
    ],
)
def test_neighbors_stay_in_one_record(
    operator: TestClient, monkeypatch: pytest.MonkeyPatch, fmt: str, payload: bytes
) -> None:
    monkeypatch.setattr(embeddings, "remote", fixtures.vectors)
    owner, org = organization(operator)
    doc = publish(owner, org, "Atlas", payload, fmt)
    drain()
    items = owner.get(org + "/documents/" + doc + "/passages").raise_for_status().json()
    assert len(items) == 4
    for i, record in enumerate((1, 1, 2, 2)):
        context = (
            owner.get(org + "/citations/" + items[i]["id"] + "/section")
            .raise_for_status()
            .json()
        )
        assert len(context["items"]) == 2 and all(
            r["data"]["record"] == record for r in context["items"]
        )
        assert context["anchor"]["data"]["pointer"] == ("/delay" if i % 2 else "/cat")
