"""Retrieve only the accepted answer and only with all dependencies still visible."""

import logging
from concurrent.futures import ThreadPoolExecutor
from threading import Event
from typing import Any
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.pool import QueuePool

from service import embeddings, generation, retrieval
from service.db import engine
from tests import fixtures
from tests.test_access import add, create, organization
from tests.test_document_requests import key
from tests.test_folders import folder
from tests.test_knowledge import QUESTION, assign, configured, drain, file, publish


@pytest.fixture(autouse=True)
def deterministic(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(embeddings, "remote", fixtures.vectors)
    monkeypatch.setattr(generation, "request_provider", fixtures.reply)


def test_same_turn_behind_newer_history_and_after_deletion(
    operator: TestClient, caplog: pytest.LogCaptureFixture
) -> None:
    owner, org = organization(operator)
    configured(owner, org, "fixture")
    root = folder(owner, org, "Guides")
    doc = publish(owner, org, "Policy", b"Support P1 : 15 minutes.", folder_id=root)
    drain()
    url = org + "/answers"
    data = {
        "question": QUESTION,
        "folder_id": root,
        "recursive": True,
        "document_ids": [doc],
    }
    headers = key()
    with caplog.at_level(logging.INFO, logger="uvicorn.error"):
        first = owner.post(url, json=data, headers=headers).raise_for_status().json()
    assert len(first["turns"]) == 1 and first["turns"][0]["citations"]
    assert all(
        value not in caplog.text
        for value in (QUESTION, headers["Idempotency-Key"], "15 minutes")
    )
    follow = {**data, "conversation_id": first["id"]}
    second = owner.post(url, json=follow, headers=key()).raise_for_status().json()
    assert len(second["turns"]) == 2
    with engine.begin() as conn:
        conn.execute(
            text("""INSERT INTO turns(org_id,conversation_id,question,answer,abstained,citations)
                SELECT org_id,id,'Later question','Later response',true,'{}' FROM conversations,
                    generate_series(1,105) WHERE id=:id"""),
            {"id": first["id"]},
        )
    chat = org + "/conversations/" + first["id"]
    assert len(owner.get(chat).json()["turns"]) == 100
    with (
        patch.object(retrieval, "interactive", wraps=retrieval.interactive) as search,
        patch.object(generation, "complete", wraps=generation.complete) as sent,
    ):
        alternate = {**data, "include_subfolders": True}
        del alternate["recursive"]
        again = (
            owner.post(url, json=alternate, headers=headers).raise_for_status().json()
        )
        assert again == first
        for change in (
            follow,
            {"question": "Different"},
            {"document_ids": None},
            {"recursive": False},
        ):
            conflict = owner.post(url, json={**data, **change}, headers=headers)
            assert conflict.status_code == 409 and conflict.json() == {
                "code": "conflict"
            }
        owner.delete(chat).raise_for_status()
        assert owner.post(url, json=data, headers=headers).status_code == 404
        assert owner.get(org + "/conversations").json() == []
        search.assert_not_called()
        sent.assert_not_called()
    assert owner.post(url, json=data, headers=key()).json()["id"] != first["id"]


def test_replay_checks_inherited_sources_and_original_selection(
    operator: TestClient,
) -> None:
    owner, org = organization(operator)
    configured(owner, org, "fixture")
    root = folder(owner, org, "Support")
    doc = publish(owner, org, "Guide", b"P1 : 15 minutes.", folder_id=root)
    drain()
    url = org + "/answers"
    one, two = key(), key()
    data = {"question": QUESTION, "folder_id": root}
    first = owner.post(url, json=data, headers=one).raise_for_status().json()
    assert first["turns"][0]["citations"]
    follow = {**data, "question": "Répète le délai", "conversation_id": first["id"]}
    with patch.object(retrieval, "interactive", return_value=[]):
        second = owner.post(url, json=follow, headers=two).raise_for_status().json()
    assert second["turns"][-1]["abstained"]
    assert owner.post(url, json=follow, headers=two).json() == second
    move = {"source": {"document_ids": [doc]}, "destination": {"folder_id": None}}
    check = (
        owner.post(org + "/library/moves/preview", json=move).raise_for_status().json()
    )
    owner.post(
        org + "/library/moves", json={**move, "confirmation": check["confirmation"]}
    ).raise_for_status()
    with patch.object(retrieval, "interactive") as search:
        for body, headers in [
            (data, one),
            (follow, two),
            ({"question": "different"}, two),
        ]:
            reply = owner.post(url, json=body, headers=headers)
            assert reply.status_code == 404 and reply.json() == {"code": "not_found"}
        search.assert_not_called()
    assert owner.get(org + "/conversations").json() == []


def test_hidden_answer_cannot_fall_back_to_an_older_readable_turn(
    operator: TestClient,
) -> None:
    owner, org = organization(operator)
    configured(owner, org, "fixture")
    url = org + "/answers"
    data = {"question": QUESTION}
    initial = owner.post(url, json=data, headers=key()).raise_for_status().json()
    assert initial["turns"][0]["abstained"]
    doc = publish(owner, org, "Policy", b"Support P1 : 15 minutes.")
    drain()
    headers = key()
    follow = {**data, "conversation_id": initial["id"]}
    attached = owner.post(url, json=follow, headers=headers).raise_for_status().json()
    assert attached["turns"][-1]["citations"]
    target = org + "/documents/" + doc
    owner.post(
        target + "/versions", json=file(b"Support P1 : 60 minutes.")
    ).raise_for_status()
    drain()
    chat = org + "/conversations/" + initial["id"]
    assert owner.get(chat).json()["turns"] == initial["turns"]
    with patch.object(retrieval, "interactive") as search:
        assert owner.post(url, json=follow, headers=headers).status_code == 404
        owner.delete(target).raise_for_status()
        assert owner.post(url, json=follow, headers=headers).status_code == 404
        search.assert_not_called()
    with engine.connect() as conn:
        assert conn.scalar(
            text("""SELECT num_nonnulls(conversation_id,turn_id,started,updated)=0
           FROM answer_requests WHERE request_id=:key"""),
            {"key": headers["Idempotency-Key"]},
        )


def test_organization_author_and_failed_generation(operator: TestClient) -> None:
    owner, org = organization(operator)
    other, outside = organization(operator)
    author = add(owner, org)
    headers = key()
    data = {"question": QUESTION}
    for client, path in ((owner, org), (other, outside)):
        configured(client, path, "fixture")
        publish(client, path, "Escalation", b"Incident P1 : 15 minutes.")
    drain()
    with patch.object(generation, "complete", return_value="broken"):
        assert (
            owner.post(org + "/answers", json=data, headers=headers).status_code == 502
        )
    replies = [
        client.post(path + "/answers", json=data, headers=headers)
        .raise_for_status()
        .json()
        for client, path in ((owner, org), (author, org), (other, outside))
    ]
    assert len({c["id"] for c in replies}) == 3 and all(
        c["turns"][0]["citations"] for c in replies
    )
    for (client, path), reply in zip(
        ((owner, org), (author, org), (other, outside)), replies, strict=True
    ):
        assert (
            client.post(path + "/answers", json=data, headers=headers).json() == reply
        )
    assert (
        author.post(outside + "/answers", json=data, headers=headers).status_code == 404
    )
    assert (
        author.post(
            org + "/answers", json=data, headers={"Idempotency-Key": "invalid"}
        ).status_code
        == 422
    )
    with engine.connect() as conn:
        assert (
            conn.scalar(
                text("SELECT count(*) FROM answer_requests WHERE request_id=:key"),
                {"key": headers["Idempotency-Key"]},
            )
            == 3
        )


def test_active_generation_accepts_no_duplicate_and_does_not_lock_revocation(
    operator: TestClient,
) -> None:
    owner, org = organization(operator)
    configured(owner, org, "fixture")
    reader = add(owner, org)
    team = create(
        owner, org, "teams", "API", create(owner, org, "branches", "Platform")
    )
    assign(owner, org, reader, [team])
    publish(reader, org, "Support", b"Incident P1 : 15 minutes.", team_id=team)
    drain()
    url = org + "/answers"
    headers = key()
    data = {"question": QUESTION, "team_id": team}
    started, release = Event(), Event()
    complete = generation.complete

    def hold(*args: object) -> str:
        if not started.is_set():
            started.set()
            assert release.wait(6)
        return '{"claims":[{"text":"15 minutes","quote":"15 minutes","source":1}]}'

    with (
        ThreadPoolExecutor(1) as pool,
        patch.object(generation, "complete", side_effect=hold) as sent,
    ):
        job = pool.submit(reader.post, url, json=data, headers=headers)
        try:
            assert started.wait(5)
            repeated = reader.post(url, json=data, headers=headers)
            assert repeated.status_code == 409 and repeated.json() == {
                "code": "answer_in_progress"
            }
            assign(owner, org, reader, [])
        finally:
            release.set()
        assert job.result(timeout=5).status_code == 404 and sent.call_count == 1
    assert reader.get(org + "/conversations").json() == []
    assign(owner, org, reader, [team])
    with patch.object(generation, "complete", wraps=complete) as sent:
        result = reader.post(url, json=data, headers=headers).raise_for_status().json()
        assert reader.post(url, json=data, headers=headers).json() == result
        assert sent.call_count == 1
        assign(owner, org, reader, [])
        assert reader.post(url, json=data, headers=headers).status_code == 404
        assert (
            reader.post(
                url, json={"question": "different"}, headers=headers
            ).status_code
            == 404
        )


@pytest.mark.parametrize("route", ["search", "answers", "answers_with_key"])
def test_awaiting_model_holds_no_postgres_connection(
    operator: TestClient, route: str
) -> None:
    owner, org = organization(operator)
    configured(owner, org, "fixture")
    publish(owner, org, "Support", b"Incident P1 : 15 minutes.")
    drain()
    samples: list[tuple[str, int]] = []
    encode = embeddings.embed

    def snapshot(stage: str) -> None:
        # This process runs only this test, with no background worker.
        pool = engine.pool
        assert isinstance(pool, QueuePool)
        samples.append((stage, pool.checkedout()))

    def vectors(model: str, inputs: list[str]) -> embeddings.Vectors:
        snapshot("embed")
        return encode(model, inputs)

    async def generate(
        dest: generation.Destination, token: str, payload: dict[str, Any]
    ) -> dict[str, Any]:
        snapshot("generate")
        return await fixtures.reply(dest, token, payload)

    with (
        patch.object(embeddings, "embed", vectors),
        patch.object(generation, "request_provider", generate),
    ):
        result = (
            owner.post(
                org + "/" + route.removesuffix("_with_key"),
                json={"question": QUESTION},
                headers=key() if route.endswith("_with_key") else {},
            )
            .raise_for_status()
            .json()
        )
    assert result
    assert samples == (
        [("embed", 0)] if route == "search" else [("embed", 0), ("generate", 0)]
    )


def test_late_answer_cannot_replace_the_recovery_or_release_its_claim(
    operator: TestClient,
) -> None:
    owner, org = organization(operator)
    configured(owner, org, "fixture")
    publish(owner, org, "Support", b"Incident P1 : 15 minutes.")
    drain()
    headers = key()
    url = org + "/answers"
    data = {"question": QUESTION}
    started, release = Event(), Event()
    complete = generation.complete

    def hold(*args: object) -> str:
        started.set()
        assert release.wait(8)
        return '{"claims":[{"text":"15 minutes","quote":"15 minutes","source":1}]}'

    with ThreadPoolExecutor(1) as pool:
        try:
            with patch.object(generation, "complete", hold):
                work = pool.submit(owner.post, url, json=data, headers=headers)
                assert started.wait(5)
            with engine.begin() as conn:
                assert conn.scalar(
                    text("""UPDATE answer_requests SET expires_at=clock_timestamp()-interval '1 second'
                        WHERE request_id=:key AND lease IS NOT NULL AND turn_id IS NULL RETURNING lease"""),
                    {"key": headers["Idempotency-Key"]},
                )
            recovered = (
                owner.post(url, json=data, headers=headers).raise_for_status().json()
            )
        finally:
            release.set()
        assert work.result(timeout=5).status_code == 409
    with patch.object(generation, "complete", wraps=complete) as sent:
        assert owner.post(url, json=data, headers=headers).json() == recovered
        sent.assert_not_called()
    assert len(owner.get(org + "/conversations").json()) == 1
