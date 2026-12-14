"""An idempotency key cannot outlive folder and private check access."""

from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from service import embeddings, probes
from service.db import engine
from tests import fixtures
from tests.test_access import add, create, organization
from tests.test_folders import folder
from tests.test_knowledge import assign, drain, publish


@pytest.fixture(autouse=True)
def deterministic(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(embeddings, "remote", fixtures.vectors)


def key() -> dict[str, str]:
    return {"Idempotency-Key": str(uuid4())}


def test_folder_replay_rechecks_access_and_returns_current_name(
    operator: TestClient,
) -> None:
    owner, org = organization(operator)
    author = add(owner, org)
    foreign, outside = organization(operator)
    assign(owner, org, author, [], common=True)
    url = org + "/folders"
    headers = key()
    body = {"name": "Atlas"}
    with ThreadPoolExecutor(2) as pool:
        results = list(
            pool.map(lambda _: author.post(url, json=body, headers=headers), range(2))
        )
    assert all(r.status_code == 201 for r in results)
    assert results[0].json() == results[1].json()
    ident = results[0].json()["id"]
    path = url + "/" + ident
    other = {"name": "Elsewhere"}
    assert author.post(url, json=other, headers=headers).json() == {"code": "conflict"}
    assert owner.post(url, json=other, headers=headers).status_code == 201
    assert (
        author.post(outside + "/folders", json=body, headers=headers).status_code == 404
    )
    assert (
        foreign.post(outside + "/folders", json=body, headers=headers).status_code
        == 201
    )
    current = author.put(path, json={"name": "Boreal"}).raise_for_status().json()
    assert author.post(url, json=body, headers=headers).json() == current
    assign(owner, org, author, [])
    for data in (body, other):
        assert author.post(url, json=data, headers=headers).status_code == 404
    assign(owner, org, author, [], common=True)
    owner.delete(path).raise_for_status()
    assert author.post(url, json=body, headers=headers).status_code == 404
    assert author.post(url, json=body, headers=key()).json()["id"] != ident
    assert (
        author.post(url, json=body, headers={"Idempotency-Key": "invalid"}).status_code
        == 422
    )
    with engine.connect() as conn:
        assert (
            conn.scalar(
                text(
                    """SELECT count(*) FROM library_requests WHERE request_id=:key AND folder_id IS NULL AND fingerprint IS NULL"""
                ),
                {"key": headers["Idempotency-Key"]},
            )
            == 1
        )


def test_replay_does_not_follow_the_folder_to_another_audience(
    operator: TestClient,
) -> None:
    owner, org = organization(operator)
    author = add(owner, org)
    team = create(
        owner, org, "teams", "Atlas", create(owner, org, "branches", "Division")
    )
    assign(owner, org, author, [team], common=True)
    url = org + "/folders"
    data = {"name": "Support", "team_id": team}
    headers = key()
    ident = author.post(url, json=data, headers=headers).raise_for_status().json()["id"]
    moves = org + "/library/moves"
    for target in ({"folder_id": None}, {"folder_id": None, "team_id": team}):
        intent = {"source": {"folder_id": ident}, "destination": target}
        proof = author.post(moves + "/preview", json=intent).raise_for_status().json()
        author.post(
            moves, json={**intent, "confirmation": proof["confirmation"]}, headers=key()
        ).raise_for_status()
        assert author.post(url, json=data, headers=headers).status_code == 404


def test_check_replays_do_not_start_another_embedding(operator: TestClient) -> None:
    owner, org = organization(operator)
    author = add(owner, org)
    assign(owner, org, author, [], common=True)
    headers = key()
    target = (
        author.post(org + "/folders", json={"name": "Ops"}, headers=headers)
        .raise_for_status()
        .json()["id"]
    )
    doc = publish(author, org, "Support", b"Incident P1: 15 minutes.", folder_id=target)
    other = publish(author, org, "Guide", b"Service desk.", folder_id=target)
    drain()
    path = org + "/documents/" + doc
    passage = author.get(path + "/passages").raise_for_status().json()[0]["id"]
    url = org + "/search-checks"
    payload = {
        "question": "Incident P1",
        "passage_id": passage,
        "folder_id": target,
        "document_ids": [doc, other],
    }
    posted = {**payload, "recursive": True}
    with ThreadPoolExecutor(2) as pool:
        replies = list(
            pool.map(lambda _: author.post(url, json=posted, headers=headers), range(2))
        )
    assert all(r.status_code == 202 for r in replies)
    assert replies[0].headers["Location"] == replies[1].headers["Location"]
    polling = replies[0].headers["Location"]
    assert probes.process()
    assert author.get(url).json()["total"] == 1
    state = author.get(polling).raise_for_status().json()
    assert state["state"] == "hit"
    normalized = {**payload, "include_subfolders": True, "document_ids": [other, doc]}
    assert author.post(url, json=normalized, headers=headers).json() == state
    assert author.post(url, json=payload, headers=headers).status_code == 409
    assert (
        author.post(
            url, json={**posted, "question": "Other"}, headers=headers
        ).status_code
        == 409
    )
    runs = polling + "/runs"
    assert author.post(runs, headers=headers).json()["state"] == "pending"
    assert probes.process()
    current = author.get(polling).raise_for_status().json()
    assert current["checked"] and current["checked"] != state["checked"]
    assert author.post(runs, headers=headers).json() == current
    assert owner.post(runs, headers=headers).status_code == 404
    assert owner.post(url, json=posted, headers=headers).json()["id"] != state["id"]
    other_check = author.post(url, json=posted, headers=key()).raise_for_status()
    assert other_check.json()["id"] != state["id"]
    assert (
        author.post(
            other_check.headers["Location"] + "/runs", headers=headers
        ).status_code
        == 409
    )
    while probes.process():
        pass
    author.delete(polling).raise_for_status()
    assert author.post(url, json=posted, headers=headers).status_code == 404
    assert author.post(runs, headers=headers).status_code == 404
    with engine.connect() as conn:
        assert (
            conn.scalar(
                text(
                    """SELECT count(*) FROM library_requests WHERE request_id=:key AND check_id IS NULL AND fingerprint IS NULL"""
                ),
                {"key": headers["Idempotency-Key"]},
            )
            == 2
        )


def test_check_replay_revalidates_all_selected_sources(operator: TestClient) -> None:
    owner, org = organization(operator)
    author = add(owner, org)
    team = create(
        owner, org, "teams", "Atlas", create(owner, org, "branches", "Division")
    )
    assign(owner, org, author, [team], common=True)
    doc = publish(author, org, "Guide", b"Support P1 inside 15 minutes.")
    other = publish(
        author,
        org,
        "Team",
        b"Team instruction",
        team_id=team,
        folder_id=folder(author, org, "Ops", team_id=team),
    )
    drain()
    passage = (
        author.get(org + "/documents/" + doc + "/passages")
        .raise_for_status()
        .json()[0]["id"]
    )
    url = org + "/search-checks"
    headers = key()
    data = {
        "question": "Support P1",
        "passage_id": passage,
        "document_ids": [doc, other],
    }
    polling = (
        author.post(url, json=data, headers=headers)
        .raise_for_status()
        .headers["Location"]
    )
    runs = polling + "/runs"
    assert author.post(runs, headers=headers).status_code == 202
    assign(owner, org, author, [], common=True)
    for payload in (data, {**data, "document_ids": [doc]}):
        assert author.post(url, json=payload, headers=headers).status_code == 404
    assert author.post(runs, headers=headers).status_code == 404
    assert author.get(polling).status_code == 404
    assert probes.process()
