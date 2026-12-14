"""Only the previewed, still authorized archive can be permanently deleted."""

import hashlib
import logging
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from service import embeddings, generation, ingestion, library
from service.db import engine
from service.errors import Problem
from tests import fixtures
from tests.test_access import add, create, organization
from tests.test_articles import start, submit
from tests.test_folders import folder
from tests.test_knowledge import QUESTION, assign, configured, drain, publish
from tests.test_library_requests import key
from tests.test_upload_parts import location, manifest, part, transfer


@pytest.fixture(autouse=True)
def deterministic(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(embeddings, "remote", fixtures.vectors)
    monkeypatch.setattr(generation, "request_provider", fixtures.reply)


def test_archive_replay_never_reverses_a_newer_decision(operator: TestClient) -> None:
    owner, org = organization(operator)
    author = add(owner, org)
    assign(owner, org, author, [], common=True)
    root = folder(author, org, "Atlas")
    publish(author, org, "Policy", b"15 minutes", folder_id=root)
    drain()
    url = org + "/library/archive"
    change = {"folder_id": root, "archived": True}
    restore = {**change, "archived": False}
    one, two = key(), key()
    with ThreadPoolExecutor(2) as pool:
        results = list(
            pool.map(lambda _: author.put(url, json=change, headers=one), range(2))
        )
    assert all(r.status_code == 200 and r.json() == {"ok": True} for r in results)
    assert author.put(url, json=restore, headers=one).status_code == 409
    assert author.put(url, json=restore, headers=two).is_success
    assert author.put(url, json=restore, headers=two).is_success
    assert author.put(url, json=change, headers=one).status_code == 404
    assert author.get(org + "/documents").json()["total"] == 1
    assign(owner, org, author, [])
    assert author.put(url, json=restore, headers=two).status_code == 404
    assert owner.put(url, json=change, headers=one).is_success
    assert owner.put(url, json=restore).is_success


def test_recursive_purge_confirmation_receipt_and_private_files(
    operator: TestClient, caplog: pytest.LogCaptureFixture
) -> None:
    owner, org = organization(operator)
    configured(owner, org, "fixture")
    author = add(owner, org)
    assign(owner, org, author, [], common=True)
    kept = publish(author, org, "Outside", b"Retained")
    root = folder(author, org, "Regional")
    child = folder(author, org, "On call", root)
    first = publish(
        author, org, "Escalation", b"Support P1 : 15 minutes.", folder_id=child
    )
    second = publish(author, org, "Time", b"Hours", folder_id=root)
    drain()
    chat = (
        author.post(
            org + "/answers",
            json={"folder_id": root, "recursive": True, "question": QUESTION},
        )
        .raise_for_status()
        .json()
    )
    citation = org + "/citations/" + chat["turns"][0]["citations"][0]
    assert author.get(citation).is_success
    docs = [first, second]
    with engine.connect() as conn:
        paths = [
            library.FILES / str(k)
            for k in conn.scalars(
                text(
                    "SELECT storage FROM versions WHERE document_id=ANY(CAST(:docs AS uuid[]))"
                ),
                {"docs": docs},
            )
        ]
    assert len(paths) == 2 and all(path.exists() for path in paths)
    archive = org + "/library/archive"
    url = org + "/library/purges"
    selection = {"folder_id": root}
    assert author.delete(org + "/folders/" + root).status_code == 409
    assert author.post(url + "/preview", json=selection).status_code == 404
    headers = key()
    author.put(
        archive, json={**selection, "archived": True}, headers=headers
    ).raise_for_status()
    for partial in (
        {"folder_id": child},
        {"document_ids": [first]},
        {"document_ids": [first, kept]},
    ):
        assert author.post(url + "/preview", json=partial).status_code == 404
    plan = author.post(url + "/preview", json=selection).raise_for_status().json()
    assert set(plan) == {"folders", "documents", "confirmation", "expires"}
    assert plan["folders"] == plan["documents"] == 2
    body = {**selection, "confirmation": plan["confirmation"]}
    assert author.post(url, json=body).status_code == 422
    assert owner.post(url, json=body, headers=key()).status_code == 409
    with (
        caplog.at_level(logging.INFO, logger="uvicorn.error"),
        ThreadPoolExecutor(2) as pool,
    ):
        replies = list(
            pool.map(lambda _: author.post(url, json=body, headers=headers), range(2))
        )
    assert all(r.status_code == 200 and r.json() == {"ok": True} for r in replies)
    for private in (
        plan["confirmation"],
        headers["Idempotency-Key"],
        "Regional",
        "Escalation",
    ):
        assert private not in caplog.text
    assert author.post(url, json=body, headers=key()).status_code == 404
    assert (
        author.post(url, json={**body, "folder_id": child}, headers=headers).status_code
        == 409
    )
    assert (
        author.put(
            archive, json={**selection, "archived": True}, headers=headers
        ).status_code
        == 404
    )
    for target in [
        citation,
        org + "/documents/" + first,
        org + "/documents/" + second + "/versions/1/file",
        org + "/conversations/" + chat["id"],
    ]:
        assert author.get(target).status_code == 404
    assert author.get(org + "/folders?archived=true").json()["total"] == 0
    assert author.get(org + "/conversations").json() == []
    assert author.get(org + "/documents/" + kept).is_success
    with engine.connect() as conn:
        assert (
            conn.scalar(
                text(
                    "SELECT count(*) FROM file_purges WHERE storage=ANY(CAST(:files AS uuid[]))"
                ),
                {"files": [p.name for p in paths]},
            )
            == 2
        )
        for table in ("versions", "passages", "dependencies"):
            assert not conn.scalar(
                text(
                    "SELECT 1 FROM "
                    + table
                    + " WHERE document_id=ANY(CAST(:docs AS uuid[]))"
                ),
                {"docs": docs},
            )
    for _ in range(25):
        if not any(path.exists() for path in paths):
            break
        assert ingestion.purge()
    assert not any(path.exists() for path in paths)
    assign(owner, org, author, [])
    assert author.post(url, json=body, headers=headers).status_code == 404


def test_purge_proof_expires_and_cannot_cross_actors_or_revisions(
    operator: TestClient,
) -> None:
    owner, org = organization(operator)
    foreign, outside = organization(operator)
    author = add(owner, org)
    peer = add(owner, org)
    branch = create(owner, org, "branches", "Region")
    team = create(owner, org, "teams", "API", branch)
    other = create(owner, org, "teams", "Other", branch)
    assign(owner, org, author, [team])
    assign(owner, org, peer, [other])
    root = folder(author, org, "On call", team_id=team)
    scope = {"folder_id": root}
    archive = org + "/library/archive"
    url = org + "/library/purges"

    def change(to: bool) -> None:
        author.put(archive, json={**scope, "archived": to}).raise_for_status()

    def preview() -> dict[str, str]:
        result = author.post(url + "/preview", json=scope).raise_for_status().json()
        return {**scope, "confirmation": result["confirmation"]}

    change(True)
    confirm = preview()
    for client, path in ((foreign, outside), (author, outside), (peer, org)):
        route = path + "/library/purges"
        assert client.post(route + "/preview", json=scope).status_code == 404
        assert client.post(route, json=confirm, headers=key()).status_code == 404
    change(False)
    change(True)
    assert author.post(url, json=confirm, headers=key()).status_code == 409
    confirm = preview()
    with engine.begin() as conn:
        conn.execute(
            text(
                "UPDATE move_previews SET expires=clock_timestamp() WHERE proof=:proof"
            ),
            {"proof": hashlib.sha256(confirm["confirmation"].encode()).digest()},
        )
    assert author.post(url, json=confirm, headers=key()).status_code == 409
    fresh = preview()
    assign(owner, org, author, [])
    assert author.post(url, json=fresh, headers=key()).status_code == 404
    assign(owner, org, author, [team])
    assert author.post(url, json=fresh, headers=key()).status_code == 409
    assert author.post(url, json=preview(), headers=key()).is_success


def test_bulk_purge_rolls_back_as_one_unit(operator: TestClient) -> None:
    owner, org = organization(operator)
    docs = [publish(owner, org, f"Guide {i}", b"Documents") for i in range(2)]
    drain()
    archive = org + "/library/archive"
    url = org + "/library/purges"
    selection = {"document_ids": docs}
    owner.put(archive, json={**selection, "archived": True}).raise_for_status()
    invalid: list[dict[str, object]] = [
        {},
        {"document_ids": []},
        {"document_ids": [docs[0], docs[0]]},
        {"document_ids": docs, "folder_id": str(uuid4())},
        {"document_ids": [str(uuid4()) for _ in range(51)]},
    ]
    for bad in invalid:
        assert owner.post(url + "/preview", json=bad).status_code == 422
    plan = owner.post(url + "/preview", json=selection).raise_for_status().json()
    assert plan["documents"] == 2 and plan["folders"] == 0
    body = {**selection, "confirmation": plan["confirmation"]}
    headers = key()
    assert (
        owner.post(
            url, json={**body, "document_ids": docs[:1]}, headers=headers
        ).status_code
        == 409
    )
    with patch(
        "service.archive_actions.remember", side_effect=Problem("unavailable", 503)
    ):
        assert owner.post(url, json=body, headers=headers).status_code == 503
    assert owner.get(org + "/documents?archived=true").json()["total"] == 2
    assert owner.post(url, json=body, headers=headers).is_success
    assert owner.post(url, json=body, headers=headers).is_success
    assert owner.get(org + "/documents?archived=true").json()["total"] == 0


def test_purge_never_erases_unfinished_work(operator: TestClient) -> None:
    owner, org = organization(operator)
    root = folder(owner, org, "Guides")
    draft = start(owner, org, folder_id=root)
    doc = submit(owner, draft, "# Guide\n\nSupport P1 : 15 minutes.")
    drain()
    target = org + "/documents/" + doc
    working = (
        owner.post(target + "/draft", json={"expected_latest": 1})
        .raise_for_status()
        .json()
    )
    unrelated = start(owner, org, folder_id=root)
    scope = {"folder_id": root}
    archive = org + "/library/archive"
    url = org + "/library/purges"
    owner.put(archive, json={**scope, "archived": True}).raise_for_status()
    assert owner.post(url + "/preview", json=scope).status_code == 409
    owner.put(archive, json={**scope, "archived": False}).raise_for_status()
    active = org + "/article-drafts/" + working["id"]
    saved = owner.get(active).raise_for_status().json()
    assert "15 minutes" in saved["markdown"]
    owner.delete(active, params={"revision": saved["revision"]}).raise_for_status()
    owner.put(archive, json={**scope, "archived": True}).raise_for_status()
    plan = owner.post(url + "/preview", json=scope).raise_for_status().json()
    owner.post(
        url, json={**scope, "confirmation": plan["confirmation"]}, headers=key()
    ).raise_for_status()
    assert owner.get(unrelated).raise_for_status().json()["folder_id"] is None


def test_purge_cannot_destroy_staged_content_or_use_an_active_root(
    operator: TestClient,
) -> None:
    owner, org = organization(operator)
    root = folder(owner, org, "Manuals")
    parent = (
        owner.get(org + "/folders?roots=true").raise_for_status().json()["items"][0]
    )
    archive = org + "/library/archive"
    preview = org + "/library/purges/preview"
    root_scope = {"folder_id": parent["id"]}
    assert owner.post(preview, json=root_scope).status_code == 404
    assert owner.put(archive, json={**root_scope, "archived": True}).status_code == 409
    raw = b"On call"
    batch = manifest(owner, org, raw, folder_id=root)
    target = transfer(owner, org, batch)
    part(owner, target, 1, raw).raise_for_status()
    path = location(target)
    body = {"folder_id": root}
    owner.put(archive, json={**body, "archived": True}).raise_for_status()
    result = owner.post(preview, json=body)
    assert result.status_code == 409 and result.json() == {"code": "archive_protected"}
    owner.put(archive, json={**body, "archived": False}).raise_for_status()
    assert owner.get(target).is_success and path.read_bytes() == raw
    owner.post(batch + "/cancel").raise_for_status()
    owner.put(archive, json={**body, "archived": True}).raise_for_status()
    assert owner.post(preview, json=body).is_success
