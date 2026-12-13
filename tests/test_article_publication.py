"""Lost publication replies must never produce a second version or bypass a transfer."""

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from unittest.mock import patch
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from service import articles, embeddings, library
from service.db import engine
from service.errors import Problem
from service.main import app
from tests import fixtures
from tests.test_access import add, create, organization, profile
from tests.test_folders import folder
from tests.test_knowledge import assign, drain


@pytest.fixture(autouse=True)
def deterministic(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(embeddings, "remote", fixtures.vectors)


def draft(author: TestClient, org: str, headers: dict[str, str], **scope: str) -> str:
    path = org + "/article-drafts"
    reply = author.post(
        path,
        json={"title": "Support", "markdown": "Incident P1. 15 minutes.", **scope},
        headers=headers,
    )
    return path + "/" + str(reply.raise_for_status().json()["id"])


def test_article_publication_contract(operator: TestClient) -> None:
    op = app.openapi()["paths"][
        "/api/v1/organizations/{org_id}/article-drafts/{draft_id}/publish"
    ]["post"]
    assert any(
        p["in"] == "header" and p["name"] == "Idempotency-Key" and not p["required"]
        for p in op["parameters"]
    )
    assert "Location" in op["responses"]["202"]["headers"]
    owner, org = organization(operator)
    url = draft(owner, org, {}) + "/publish"
    assert (
        owner.post(
            url, json={"revision": 1}, headers={"Idempotency-Key": "invalid"}
        ).status_code
        == 422
    )
    legacy = owner.post(url, json={"revision": 1})
    assert legacy.status_code == 202 and legacy.json()["latest"]["number"] == 1
    assert (
        legacy.headers["Location"]
        == org + "/documents/" + legacy.json()["id"] + "/versions/1/diagnostic"
    )
    assert owner.post(url, json={"revision": 1}).status_code == 404


def test_concurrent_replay_keeps_the_exact_version(operator: TestClient) -> None:
    owner, org = organization(operator)
    other, second = organization(operator, "Orion")
    author = add(owner, org)
    assign(owner, org, author, [], common=True)
    headers = {"Idempotency-Key": str(uuid4())}
    path = draft(author, org, headers)
    body = {"revision": 1}
    url = path + "/publish"

    # Let both requests finish their isolated validation before either commits.
    barrier = Barrier(2)
    original = articles.prepare

    def together(*args: object, **kwargs: object) -> object:
        result = wrapped(*args, **kwargs)
        barrier.wait(timeout=12)
        return result

    with (
        patch.object(articles, "prepare", wraps=original) as wrapped,
        patch.object(articles, "prepare", side_effect=together),
        ThreadPoolExecutor(2) as pool,
    ):
        responses = list(
            pool.map(lambda _: author.post(url, json=body, headers=headers), range(2))
        )
    assert all(r.status_code == 202 for r in responses)
    doc = org + "/documents/" + responses[0].json()["id"]
    diagnostic = doc + "/versions/1/diagnostic"
    assert all(
        r.headers["Location"] == diagnostic
        and r.json()["id"] == responses[0].json()["id"]
        for r in responses
    )
    assert author.get(path).status_code == 404
    assert author.get(diagnostic).json()["state"] == "pending"
    assert owner.post(url, json=body, headers=headers).status_code == 404
    assert (
        other.post(url.replace(org, second), json=body, headers=headers).status_code
        == 404
    )
    assert author.post(url, json={"revision": 2}, headers=headers).status_code == 409
    divergent = draft(author, org, {})
    assert (
        author.post(divergent + "/publish", json=body, headers=headers).status_code
        == 409
    )
    assert author.get(divergent).is_success
    assert (
        author.post(
            url, json=body, headers={"Idempotency-Key": str(uuid4())}
        ).status_code
        == 404
    )
    for actor, company in ((owner, org), (other, second)):
        response = actor.post(
            draft(actor, company, headers) + "/publish", json=body, headers=headers
        )
        assert (
            response.status_code == 202 and response.headers["Location"] != diagnostic
        )
    drain()
    assert author.get(diagnostic).json()["state"] == "ready"
    edit = (
        author.post(doc + "/draft", json={"expected_latest": 1})
        .raise_for_status()
        .json()
    )
    new = org + "/article-drafts/" + edit["id"]
    author.put(
        new,
        json={"title": "Support", "revision": 1, "markdown": "Incident P1. 5 minutes."},
    ).raise_for_status()
    new_key = {"Idempotency-Key": str(uuid4())}
    second_reply = author.post(new + "/publish", json={"revision": 2}, headers=new_key)
    assert second_reply.headers["Location"] == doc + "/versions/2/diagnostic"
    assert author.get(doc).json()["published"] == 1
    with patch.object(articles, "prepare") as parser:
        previous = author.post(url, json=body, headers=headers)
        parser.assert_not_called()
    assert (
        previous.headers["Location"] == diagnostic
        and previous.json()["latest"]["number"] == 2
    )
    drain()
    assert (
        author.post(url, json=body, headers=headers).headers["Location"] == diagnostic
    )
    assert author.get(diagnostic).json()["number"] == 1
    assert author.get(doc).json()["published"] == 2
    assert len(author.get(doc + "/versions").json()) == 2
    author.delete(doc).raise_for_status()
    assert author.post(url, json=body, headers=headers).status_code == 404
    assert (
        author.post(divergent + "/publish", json=body, headers=headers).status_code
        == 404
    )
    with engine.begin() as conn:
        assert (
            conn.scalar(
                text(
                    "SELECT count(*) FROM article_publications WHERE org_id=:org AND document_id IS NULL AND version IS NULL"
                ),
                {"org": org.split("/")[-1]},
            )
            == 2
        )


def test_replay_obeys_current_grants_archive_and_transfer(operator: TestClient) -> None:
    owner, org = organization(operator)
    author = add(owner, org)
    branch = create(owner, org, "branches", "Platform")
    api = create(owner, org, "teams", "API", branch)
    network = create(owner, org, "teams", "Network", branch)
    assign(owner, org, author, [api, network])
    assign(owner, org, owner, [api, network], role="owner")
    root = folder(author, org, "Service", team_id=api)
    header = {"Idempotency-Key": str(uuid4())}
    path = draft(author, org, header, team_id=api, folder_id=root)

    def replay() -> int:
        return author.post(
            path + "/publish", json={"revision": 1}, headers=header
        ).status_code

    with patch.object(
        library, "insert_version", side_effect=Problem("storage_limit", 409)
    ):
        assert replay() == 409
    assert author.get(path).is_success
    assert replay() == 202
    drain()
    assert replay() == 202
    owner.put(
        org + "/members/" + profile(author)["id"],
        json={"role": "member", "active": True, "teams": [api], "grants": {}},
    ).raise_for_status()
    assert replay() == 404
    assign(owner, org, author, [api, network])
    assert replay() == 202
    archive = {"folder_id": root, "archived": True}
    owner.put(org + "/library/archive", json=archive).raise_for_status()
    assert replay() == 404
    owner.put(
        org + "/library/archive", json={**archive, "archived": False}
    ).raise_for_status()
    assert replay() == 202
    move = {
        "source": {"folder_id": root},
        "destination": {"team_id": network, "folder_id": None},
    }
    preview = (
        owner.post(org + "/library/moves/preview", json=move).raise_for_status().json()
    )
    owner.post(
        org + "/library/moves", json={**move, "confirmation": preview["confirmation"]}
    ).raise_for_status()
    assert author.get(org + "/documents").json()["total"] == 1
    assert replay() == 404
