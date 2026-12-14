"""Moves must be reflected before taking the first candidates for the selected folder."""

import json
from unittest.mock import patch
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event
from sqlalchemy.orm import Session

from service import embeddings, generation, identity, retrieval
from service.db import engine
from service.schemas import Search
from service.visibility import visibility
from tests import fixtures
from tests.test_access import organization
from tests.test_folders import folder
from tests.test_knowledge import configured, drain, publish


@pytest.mark.parametrize(
    ("mode", "entering"),
    [
        ("search", False),
        ("search", True),
        ("answers", False),
        ("answers", True),
        ("selected", False),
        ("lexical", False),
        ("lexical", True),
    ],
)
def test_move_during_inference(
    operator: TestClient, monkeypatch: pytest.MonkeyPatch, mode: str, entering: bool
) -> None:
    monkeypatch.setattr(embeddings, "remote", fixtures.vectors)
    monkeypatch.setattr(generation, "request_provider", fixtures.reply)
    owner, org = organization(operator)
    configured(owner, org, "fixture")
    root = folder(owner, org, "Library")
    other = folder(owner, org, "Outside")
    child = folder(owner, org, "Operations", other if entering else root)
    nested = folder(owner, org, "Manuals", child)
    kept = publish(owner, org, "Retained", b"P1 : 15 minutes.", folder_id=root)
    moved = publish(
        owner, org, "Moving", b"P1 P1 P1 P1 : 99 minutes.", folder_id=nested
    )
    if not entering:
        rows = [f"# Procedure {i}\nP1 P1 P1 P1 : 99 minutes." for i in range(40)]
        publish(
            owner, org, "Procedures", "\n".join(rows).encode(), "md", folder_id=nested
        )
    drain()
    move = {
        "source": {"folder_id": child},
        "destination": {"folder_id": root if entering else other},
    }
    route = org + "/library/moves"
    preview = owner.post(route + "/preview", json=move).raise_for_status().json()

    def commit() -> None:
        owner.post(
            route, json={**move, "confirmation": preview["confirmation"]}
        ).raise_for_status()

    query: dict[str, object] = {
        "question": "P1",
        "folder_id": root,
        "include_subfolders": True,
    }
    expected = {kept, moved} if entering else {kept}
    if mode == "lexical":
        # Move after every prior folder check, immediately before the ranking SQL.
        commits = 0

        def on_rank(conn: object, cur: object, sql: str, *args: object) -> None:
            nonlocal commits
            if "eligible AS MATERIALIZED" in sql:
                commit()
                commits += 1

        with Session(engine) as db:
            actor = identity.identify(db, owner.cookies["corporate"])
            rights = visibility(db, UUID(org.split("/")[-1]), actor)
            event.listen(db.connection(), "before_cursor_execute", on_rank)
            hits = retrieval.search(
                db, rights, Search.model_validate(query), hybrid=False
            )
            assert commits == 1
            assert {str(p.document_id) for p in hits} == expected
        return

    encode = embeddings.embed

    def during_io(model: str, inputs: list[str]) -> embeddings.Vectors:
        commit()
        return encode(model, inputs)

    if mode == "selected":
        query["document_ids"] = [kept, moved]
    with (
        patch.object(embeddings, "embed", side_effect=during_io) as sent,
        patch.object(generation, "complete", wraps=generation.complete) as generated,
    ):
        response = owner.post(
            org + ("/search" if mode == "search" else "/answers"), json=query
        )
    sent.assert_called_once()
    if mode == "selected":
        assert response.status_code == 404 and response.json() == {"code": "not_found"}
        generated.assert_not_called()
        return
    assert response.status_code == 200, response.text
    if mode == "search":
        assert {p["document_id"] for p in response.json()} == expected
        return
    generated.assert_called_once()
    prompt = json.loads(generated.call_args.args[-1])
    texts = {p["text"] for p in prompt["passages"]}
    assert "P1 : 15 minutes." in texts
    assert ("P1 P1 P1 P1 : 99 minutes." in texts) == entering
    turn = response.json()["turns"][0]
    assert (
        "15 minutes" in turn["answer"] and ("99 minutes" in turn["answer"]) == entering
    )
    assert {
        owner.get(org + "/citations/" + c).raise_for_status().json()["document_id"]
        for c in turn["citations"]
    } == expected
