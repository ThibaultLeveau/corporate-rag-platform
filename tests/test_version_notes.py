"""Explanations belong to one edition and the contributors in its audience."""

from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from service import embeddings, generation
from service.db import engine
from tests import fixtures
from tests.test_access import add, create, organization
from tests.test_articles import start, submit
from tests.test_folders import folder
from tests.test_knowledge import QUESTION, assign, configured, drain, file, publish
from tests.test_maintenance import elapse


@pytest.fixture(autouse=True)
def deterministic(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(embeddings, "remote", fixtures.vectors)
    monkeypatch.setattr(generation, "request_provider", fixtures.reply)


NOTE = "PRIVATE-NOTE-1257 · Verify with the service desk."


@pytest.mark.parametrize("article", [False, True])
def test_notes_are_private_and_not_indexed(
    operator: TestClient, caplog: pytest.LogCaptureFixture, article: bool
) -> None:
    owner, org = organization(operator)
    outsider, other = organization(operator, "Lumen")
    configured(owner, org, "fixture")
    author = add(owner, org)
    reader = add(owner, org)
    assign(owner, org, author, [], common=True)
    data = "Incident P1. 15 minutes."
    doc = (
        submit(author, start(author, org), data)
        if article
        else publish(author, org, "Support", data.encode())
    )
    base = org + "/documents/" + doc
    history = base + "/versions"
    path = history + "/1/note"
    blank = {"revision": None, "text": None}
    assert author.get(path).raise_for_status().json() == blank
    body = {**blank, "text": "  " + NOTE + "\n"}
    saved = author.put(path, json=body).raise_for_status().json()
    assert UUID(saved["revision"]) and saved["text"] == NOTE
    assert owner.get(path).json() == saved
    assert author.get(path).headers["cache-control"] == "private, no-store"
    with patch.object(embeddings, "encode", wraps=embeddings.encode) as encode:
        drain()
        assert encode.called and NOTE not in str(encode.call_args_list)
    assert "has_note" not in author.get(history).json()[0]
    assert author.get(history + "?include_notes=true").json()[0]["has_note"]
    for client, url, status in (
        (reader, path, 403),
        (outsider, path.replace(org, other), 404),
        (owner, history + "/2/note", 404),
    ):
        for resp in (client.get(url), client.put(url, json=body)):
            assert resp.status_code == status and NOTE not in resp.text
    for url in (base, history, base + "/passages", history + "?include_notes=true"):
        response = reader.get(url).raise_for_status()
        assert NOTE not in response.text and "has_note" not in response.text
    with patch.object(generation, "request_provider", wraps=fixtures.reply) as chat:
        result = reader.post(
            org + "/answers", json={"question": QUESTION, "document_ids": [doc]}
        ).raise_for_status()
        assert chat.called and NOTE not in str(chat.call_args_list)
        assert NOTE not in result.text
    assign(owner, org, author, [])
    assert author.get(path).status_code == 403
    assert author.put(path, json=saved).status_code == 403
    owner.delete(base).raise_for_status()
    assert owner.get(path).status_code == 404
    assert NOTE not in caplog.text


def test_stale_writes_conflict_and_recovery_keeps_each_note_separate(
    operator: TestClient,
) -> None:
    owner, org = organization(operator)
    doc = publish(owner, org, "Support", b"P1 15 minutes")
    drain()
    base = org + "/documents/" + doc
    versions = base + "/versions"
    path = versions + "/1/note"
    for value in ("", "  ", "x" * 1001, "x\x00", 1):
        assert (
            owner.put(path, json={"revision": None, "text": value}).status_code == 422
        )
    for data in ({"text": NOTE}, {"revision": None}, {"revision": 1, "text": NOTE}):
        assert owner.put(path, json=data).status_code == 422
    with ThreadPoolExecutor(2) as pool:
        results = list(
            pool.map(
                lambda value: owner.put(path, json={"revision": None, "text": value}),
                ("A", "B"),
            )
        )
    assert sorted(r.status_code for r in results) == [200, 409]
    saved = next(r.json() for r in results if r.is_success)
    assert saved == owner.get(path).json()
    correction = owner.put(path, json={**saved, "text": NOTE}).raise_for_status().json()
    assert correction["revision"] != saved["revision"]
    assert owner.put(path, json={**saved, "text": None}).status_code == 409
    owner.post(versions, json=file(b"P1 5 minutes")).raise_for_status()
    drain()
    owner.post(versions + "/1/restore", json={"expected_latest": 2}).raise_for_status()
    drain()
    assert owner.get(path).json() == correction
    for number in (2, 3):
        assert owner.get(versions + f"/{number}/note").json() == {
            "text": None,
            "revision": None,
        }
    cleared = (
        owner.put(path, json={**correction, "text": None}).raise_for_status().json()
    )
    assert cleared["text"] is None and cleared["revision"] != correction["revision"]
    assert owner.put(path, json={"revision": None, "text": "A"}).status_code == 409


def test_notes_follow_the_same_audience_and_expire_without_the_worker(
    operator: TestClient,
) -> None:
    owner, org = organization(operator)
    parent = folder(owner, org, "Escalations")
    doc = publish(owner, org, "On call", b"P1 15 minutes")
    drain()
    history = org + "/documents/" + doc + "/versions"
    path = history + "/1/note"
    note = (
        owner.put(path, json={"revision": None, "text": NOTE}).raise_for_status().json()
    )
    moves = org + "/library/moves"
    move = {"source": {"document_ids": [doc]}, "destination": {"folder_id": parent}}
    preview = owner.post(moves + "/preview", json=move).raise_for_status().json()
    assert "removed_notes" not in preview
    owner.post(
        moves, json={**move, "confirmation": preview["confirmation"]}
    ).raise_for_status()
    assert owner.get(path).json() == note
    for archived in (True, False):
        owner.put(
            org + "/library/archive", json={"folder_id": parent, "archived": archived}
        ).raise_for_status()
        assert owner.get(path).status_code == (404 if archived else 200)
    elapse(doc)
    for result in (
        owner.get(path),
        owner.put(path, json=note),
        owner.get(history + "?include_notes=true"),
    ):
        assert result.status_code == 404 and NOTE not in result.text


def test_audience_change_clears_notes_and_invalidates_old_forms(
    operator: TestClient,
) -> None:
    owner, org = organization(operator)
    branch = create(owner, org, "branches", "Platform")
    api = create(owner, org, "teams", "API", branch)
    sales = create(owner, org, "teams", "Sales", branch)
    member = add(owner, org)
    assign(owner, org, owner, [api, sales], role="owner")
    assign(owner, org, member, [sales])
    doc = publish(owner, org, "Support", b"P1 15 minutes", team_id=api)
    drain()
    versions = org + "/documents/" + doc + "/versions"
    path = versions + "/1/note"
    original = (
        owner.put(path, json={"revision": None, "text": NOTE}).raise_for_status().json()
    )
    assert member.get(path).status_code == 404
    moves = org + "/library/moves"
    move = {
        "source": {"document_ids": [doc]},
        "destination": {"folder_id": None, "team_id": sales},
    }
    impact = owner.post(moves + "/preview", json=move).raise_for_status().json()
    assert impact["removed_notes"] == 1 and NOTE not in str(impact)
    updated = (
        owner.put(path, json={**original, "text": NOTE + "!"}).raise_for_status().json()
    )
    assert (
        owner.post(
            moves, json={**move, "confirmation": impact["confirmation"]}
        ).status_code
        == 409
    )
    assert owner.get(path).json() == updated
    for dest in (sales, api):
        change = {**move, "destination": {"folder_id": None, "team_id": dest}}
        preview = owner.post(moves + "/preview", json=change).raise_for_status().json()
        owner.post(
            moves, json={**change, "confirmation": preview["confirmation"]}
        ).raise_for_status()
        current = owner.get(path).raise_for_status().json()
        assert current["text"] is None and NOTE not in str(current)
        assert owner.put(path, json=updated).status_code == 409
        if dest == sales:
            assert member.get(path).json() == current
            with engine.begin() as conn:
                assert not conn.scalar(
                    text("SELECT change_note FROM versions WHERE document_id=:doc"),
                    {"doc": doc},
                )
        else:
            assert member.get(path).status_code == 404
