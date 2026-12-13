"""Check the full evidence lifecycle across review, expiry and access changes."""

import json
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from service import embeddings, generation, ingestion, library, probes
from service.db import engine
from tests import fixtures
from tests.test_access import add, create, organization
from tests.test_folders import folder
from tests.test_knowledge import assign, configured, drain, file, publish
from tests.test_maintenance import PLAN, revision


def test_restricted_evidence_lifecycle(
    operator: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(embeddings, "remote", fixtures.vectors)
    monkeypatch.setattr(generation, "request_provider", fixtures.reply)
    owner, org = organization(operator)
    configured(owner, org, "fixture")
    author, peer = add(owner, org), add(owner, org)
    root = create(owner, org, "branches", "Division")
    team = create(owner, org, "teams", "Atlas", root)
    other = create(owner, org, "teams", "Orion", root)
    assign(owner, org, author, [team])
    assign(owner, org, peer, [other])
    parent = folder(author, org, "Support", team_id=team)
    child = folder(author, org, "Procedures", parent, team_id=team)
    initial = b"Incident P1 REF-1234 : 15 minutes."
    updated = b"Incident P1 REF-1234 : 20 minutes."
    doc = publish(author, org, "Atlas", initial, team_id=team, folder_id=child)
    hidden = publish(
        peer,
        org,
        "REF-1234",
        b"REF-1234 P1 P1 P1 REF-1234 : 99 minutes.",
        team_id=other,
    )
    drain()
    url = org + "/documents/" + doc
    checks = org + "/search-checks"
    chats = org + "/conversations"
    policy = url + "/maintenance"
    scope = {
        "team_id": team,
        "folder_id": parent,
        "include_subfolders": True,
        "document_ids": [doc],
    }
    query = {**scope, "question": "P1 REF-1234"}
    assert author.put(
        org + "/library/tags", json={"document_ids": [doc], "add": ["ops"]}
    ).is_success
    detail = author.get(url).json()
    assert detail["tags"] == ["ops"] and detail["folder_id"] == child
    assert author.get(org + "/documents").json()["total"] == 1
    assert peer.get(url).status_code == 404
    with patch.object(embeddings, "encode") as embedded:
        mixed = {**query, "document_ids": [doc, hidden]}
        assert author.post(org + "/answers", json=mixed).status_code == 404
        assert peer.post(org + "/search", json=query).status_code == 404
        embedded.assert_not_called()
    with patch.object(generation, "complete", wraps=generation.complete) as sent:
        first = author.post(org + "/answers", json=query).raise_for_status().json()
        assert json.loads(sent.call_args.args[-1])["passages"] == [
            {"source": 1, "text": initial.decode()}
        ]
    conversation = chats + "/" + first["id"]
    continuation = {**query, "conversation_id": first["id"]}
    both = author.post(org + "/answers", json=continuation).raise_for_status().json()
    assert len(both["turns"]) == 2 and all(
        "15 minutes" in t["answer"] for t in both["turns"]
    )
    for value in (first, both, author.get(chats).json()[0]):
        assert scope.items() <= value.items()
    passage = first["turns"][0]["citations"][0]
    source = org + "/citations/" + passage
    assert author.post(checks, json={**query, "passage_id": passage}).status_code == 202
    assert probes.process()
    assert author.get(checks).json()["items"][0]["rank"] == 1

    assert owner.put(org + "/capture", json={"validation": "all"}).is_success
    assert author.post(url + "/versions", json=file(updated)).is_success
    drain()
    review = url + "/versions/2/review"
    pending = author.get(url).json()
    assert (
        pending["latest"]["details"]["state"] == "review" and pending["published"] == 1
    )
    assert author.get(source).json()["body"] == initial.decode()
    assert author.get(conversation).is_success
    assert [r["body"] for r in author.post(org + "/search", json=query).json()] == [
        initial.decode()
    ]
    approval = {"action": "approve", "revision": author.get(review).json()["revision"]}
    assert peer.post(review, json=approval).status_code == 404
    assert author.post(review, json=approval).is_success
    drain()
    assert author.get(url).json()["published"] == 2
    assert author.get(source).status_code == author.get(conversation).status_code == 404
    assert author.get(chats).json() == []
    assert author.post(org + "/answers", json=continuation).status_code == 404
    assert probes.process()
    assert author.get(checks).json()["items"][0]["state"] == "changed"
    fresh = author.post(org + "/answers", json=query).raise_for_status().json()
    turn = fresh["turns"][0]
    assert "20 minutes" in turn["answer"]
    current = org + "/citations/" + turn["citations"][0]
    assert author.get(current).json()["body"] == updated.decode()

    def check_closed() -> None:
        for target in (
            url,
            current,
            url + "/versions/2/file",
            chats + "/" + fresh["id"],
        ):
            assert author.get(target).status_code == 404
        for target in (
            checks,
            org + "/documents",
            org + "/imports",
            org + "/library/tags",
        ):
            assert author.get(target).json()["total"] == 0
        assert author.get(chats).json() == []
        with (
            patch.object(embeddings, "encode") as embedded,
            patch.object(generation, "complete") as sent,
        ):
            assert author.post(org + "/search", json=query).status_code == 404
            assert author.post(org + "/answers", json=query).status_code == 404
            embedded.assert_not_called()
            sent.assert_not_called()

    assert author.post(
        policy + "/expire", json={"revision": revision(author, url)}
    ).is_success
    check_closed()
    renewal = {**PLAN, "revision": revision(author, url), "renew": True}
    assert author.put(policy, json=renewal).is_success
    assert author.get(url + "/versions/2/file").content == updated
    assign(owner, org, author, [])
    check_closed()
    assign(owner, org, author, [team])
    with engine.connect() as conn:
        files = [
            library.FILES / str(key)
            for key in conn.scalars(
                text("SELECT storage FROM versions WHERE document_id=:id"), {"id": doc}
            )
        ]
    assert len(files) == 2 and all(path.is_file() for path in files)
    assert author.delete(url).is_success
    check_closed()
    assert ingestion.purge()
    assert not any(path.exists() for path in files)
    with engine.connect() as conn:
        for table in ("versions", "passages", "dependencies"):
            assert not conn.scalar(
                text(f"SELECT 1 FROM {table} WHERE document_id=:id"), {"id": doc}
            )
    assert peer.get(org + "/documents/" + hidden).is_success
