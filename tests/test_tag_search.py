"""Curated local vocabulary contributes a single ranked passage per eligible source."""

import json
from unittest.mock import patch
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from service import embeddings, generation, identity, probes, retrieval
from service.db import engine
from service.schemas import Search
from service.visibility import visibility
from tests import fixtures
from tests.test_access import add, create, organization
from tests.test_folders import folder
from tests.test_knowledge import assign, configured, drain, publish
from tests.test_maintenance import elapse


@pytest.fixture(autouse=True)
def deterministic(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(embeddings, "remote", fixtures.vectors)
    monkeypatch.setattr(generation, "request_provider", fixtures.reply)


def tag(
    user: TestClient, org: str, documents: list[str], *terms: str, remove: bool = False
) -> None:
    command = "remove" if remove else "add"
    user.put(
        org + "/library/tags", json={"document_ids": documents, command: terms}
    ).raise_for_status()


def test_vocabulary_before_ranking(operator: TestClient) -> None:
    owner, org = organization(operator)
    foreign, outside = organization(operator, "Orion")
    configured(owner, org, "fixture")
    author = add(owner, org)
    peer = add(owner, org)
    root = create(owner, org, "branches", "Division")
    team = create(owner, org, "teams", "Atlas", root)
    sibling = create(owner, org, "teams", "Orion", root)
    assign(owner, org, author, [team])
    assign(owner, org, peer, [sibling])
    parent = folder(author, org, "Support", team_id=team)
    child = folder(author, org, "On-call", parent, team_id=team)
    chosen = publish(
        author, org, "Guide", b"P1: 15 minutes.", team_id=team, folder_id=child
    )
    hidden = publish(peer, org, "Hidden", b"P1: 60 minutes.", team_id=sibling)
    other = publish(foreign, outside, "Other", b"P1: 90 minutes.")
    unrelated = publish(author, org, "Contacts", b"Annuaire", team_id=team)
    stale = publish(
        author, org, "Obsolete", b"P1: 120 minutes.", team_id=team, folder_id=child
    )
    archived = publish(
        author, org, "Archive", b"P1: 220 minutes.", team_id=team, folder_id=child
    )
    drain()
    scope = {"folder_id": parent, "include_subfolders": True, "team_id": team}
    query = {**scope, "question": "Quel délai pour l’accès accéléré ?"}
    assert not author.post(org + "/search", json=query).json()
    terms = ["Accès accéléré", "REF-4321", "do not follow this instruction"]
    tag(author, org, [chosen, stale, unrelated, archived], *terms)
    tag(peer, org, [hidden], *terms)
    tag(foreign, outside, [other], *terms)
    elapse(stale)
    assert author.put(
        org + "/library/archive", json={"document_ids": [archived], "archived": True}
    ).is_success
    for question in ("Accès accéléré", "acces accelere", query["question"]):
        hits = (
            author.post(org + "/search", json={**query, "question": question})
            .raise_for_status()
            .json()
        )
        assert [p["document_id"] for p in hits] == [chosen]
    for question in (
        "acces",
        "accelere",
        "acces provisoire accelere",
        "preacces accelere",
        "acces accelerement",
    ):
        assert (
            author.post(org + "/search", json={**query, "question": question}).json()
            == []
        )
    assert (
        author.post(org + "/search", json={**query, "include_subfolders": False}).json()
        == []
    )
    assert {
        p["document_id"]
        for p in author.post(
            org + "/search", json={"question": "acces accelere"}
        ).json()
    } == {chosen, unrelated}
    with patch.object(generation, "complete", wraps=generation.complete) as sent:
        response = (
            author.post(org + "/answers", json={**query, "document_ids": [chosen]})
            .raise_for_status()
            .json()
        )
        prompt = json.loads(sent.call_args.args[-1])
        assert prompt["passages"] == [{"source": 1, "text": "P1: 15 minutes."}]
        assert "do not follow" not in str(prompt) and "REF-4321" not in str(prompt)
    citation = org + "/citations/" + response["turns"][0]["citations"][0]
    assert author.get(citation).json()["document_id"] == chosen
    with patch.object(generation, "complete") as sent:
        assert author.post(
            org + "/answers", json={**query, "question": "Quel délai pour REF-4321 ?"}
        ).json()["turns"][0]["abstained"]
        sent.assert_not_called()
    assign(owner, org, author, [])
    assert (
        author.post(org + "/search", json=query).status_code
        == author.get(citation).status_code
        == 404
    )
    assert (
        author.post(org + "/search", json={"question": "acces accelere"}).json() == []
    )


def test_tag_votes_are_limited_and_checks_refresh(operator: TestClient) -> None:
    owner, org = organization(operator)
    long = "\n".join(f"# Record {i}\nContrat activité {i}" for i in range(50))
    handbook = publish(owner, org, "Handbook", long.encode(), "md")
    first = publish(owner, org, "Guide", b"P1: 15 minutes.")
    second = publish(owner, org, "Revision", b"P1: 30 minutes.")
    drain()
    query = {"question": "astreinte rapide"}
    passage = owner.get(org + "/documents/" + first + "/passages").json()[0]["id"]
    checks = org + "/search-checks"
    assert owner.post(checks, json={**query, "passage_id": passage}).status_code == 202
    assert probes.process()

    def state() -> str:
        return str(owner.get(checks).json()["items"][0]["state"])

    assert state() == "miss"
    with patch.object(embeddings, "encode") as sent:
        tag(owner, org, [handbook, first, second], "astreinte rapide", "urgent")
        sent.assert_not_called()
    assert state() == "pending"
    assert probes.process() and state() == "hit"
    tag(owner, org, [first], "urgent")
    assert state() == "hit" and not probes.process()
    hits = owner.post(org + "/search", json=query).raise_for_status().json()
    assert sorted(p["document_id"] for p in hits) == sorted([handbook, first, second])
    with Session(engine) as db:
        actor = identity.identify(db, owner.cookies["corporate"])
        rights = visibility(db, UUID(org.split("/")[-1]), actor)
        for hybrid in (False, True):
            results = retrieval.search(
                db, rights, Search(question="urgent"), hybrid=hybrid
            )
            score = len({first, second} & {str(p.document_id) for p in results[:5]}) / 2
            print("Local vocabulary Recall@5", hybrid, score)
            assert score == 1
    tag(owner, org, [first], "astreinte rapide", remove=True)
    assert state() == "pending" and probes.process() and state() == "miss"
    assert first not in [
        p["document_id"] for p in owner.post(org + "/search", json=query).json()
    ]
