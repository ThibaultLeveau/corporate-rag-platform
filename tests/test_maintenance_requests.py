"""Retries of maintenance decisions must never revive or retire a newer publication."""

from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from service import embeddings
from service.db import engine
from tests import fixtures
from tests.test_access import add, create, organization
from tests.test_document_requests import key
from tests.test_knowledge import assign, drain, publish
from tests.test_maintenance import PLAN, elapse, revision


@pytest.fixture(autouse=True)
def deterministic(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(embeddings, "remote", fixtures.vectors)


def test_lost_schedule_expiry_and_renewal(operator: TestClient) -> None:
    owner, org = organization(operator)
    peer = add(owner, org)
    assign(owner, org, peer, [], common=True)
    doc = org + "/documents/" + publish(owner, org, "Guide", b"Hours 9 to 5.")
    drain()
    policy = doc + "/maintenance"
    headers = key()
    initial = revision(owner, doc)
    data = {**PLAN, "revision": initial}
    with ThreadPoolExecutor(2) as pool:
        saved = list(
            pool.map(lambda _: owner.put(policy, json=data, headers=headers), range(2))
        )
    assert all(r.status_code == 200 and r.json() == {"ok": True} for r in saved)
    current = revision(owner, doc)
    assert current == initial + 1
    assert owner.put(
        policy, json={**data, "review_at": None}, headers=headers
    ).json() == {"code": "conflict"}
    for actor, request in ((owner, key()), (peer, headers)):
        assert actor.put(policy, json=data, headers=request).json() == {
            "code": "policy_conflict"
        }
    expire = policy + "/expire"
    payload = {"revision": current}
    with ThreadPoolExecutor(2) as pool:
        results = list(
            pool.map(
                lambda _: owner.post(expire, json=payload, headers=headers), range(2)
            )
        )
    assert all(r.status_code == 200 for r in results)
    retired = results[0].json()
    assert retired == results[1].json()
    assert (
        retired["expired"]
        and retired["expires_at"]
        and retired["revision"] == current + 1
    )
    assert owner.post(
        expire, json={"revision": current + 1}, headers=headers
    ).json() == {"code": "conflict"}
    assert owner.put(policy, json=data, headers=headers).status_code == 200
    assert owner.get(doc).status_code == 404
    assert owner.get(policy).json() == retired
    renewal = {**PLAN, "renew": True, "revision": retired["revision"]}
    owner.put(policy, json=renewal, headers=key()).raise_for_status()
    assert owner.post(expire, json=payload, headers=headers).json() == {
        "code": "policy_conflict"
    }
    assert not owner.get(policy).json()["expired"]


def test_renewal_after_profile_change_creates_only_one_version(
    operator: TestClient,
) -> None:
    owner, org = organization(operator)
    ident = publish(owner, org, "Guide", b"Atlas support hours")
    drain()
    doc = org + "/documents/" + ident
    policy = doc + "/maintenance"
    elapse(ident)
    with engine.begin() as db:
        db.execute(
            text("UPDATE versions SET profile='retired' WHERE document_id=:doc"),
            {"doc": ident},
        )
    headers = key()
    renewal = {**PLAN, "renew": True, "revision": revision(owner, doc)}
    with ThreadPoolExecutor(2) as pool:
        results = list(
            pool.map(
                lambda _: owner.put(policy, json=renewal, headers=headers), range(2)
            )
        )
    assert all(r.status_code == 200 for r in results)
    pending = owner.get(policy).json()
    assert pending["latest"] == 2 and pending["published"] is None
    drain()
    owner.put(policy, json=renewal, headers=headers).raise_for_status()
    current = owner.get(policy).json()
    assert current["latest"] == current["published"] == 2 and not current["expired"]
    with engine.connect() as db:
        assert (
            db.scalar(
                text("SELECT version FROM document_requests WHERE request_id=:key"),
                {"key": headers["Idempotency-Key"]},
            )
            == 2
        )


def test_policy_receipts_require_active_contribution(operator: TestClient) -> None:
    owner, org = organization(operator)
    other, foreign = organization(operator, "Elsewhere")
    author = add(owner, org)
    assign(owner, org, author, [], common=True)
    ident = publish(owner, org, "Guide", b"Internal calendar.")
    drain()
    doc = org + "/documents/" + ident
    policy = doc + "/maintenance"
    headers = key()
    data = {**PLAN, "revision": revision(owner, doc)}
    author.put(policy, json=data, headers=headers).raise_for_status()
    expiry = {"revision": revision(owner, doc)}
    author.post(policy + "/expire", json=expiry, headers=headers).raise_for_status()
    assign(owner, org, author, [])
    for actor, path in (
        (author, policy),
        (other, foreign + "/documents/" + ident + "/maintenance"),
    ):
        for body in (data, {**data, "renew": True}):
            assert actor.put(path, json=body, headers=headers).status_code == 404
        assert (
            actor.post(path + "/expire", json=expiry, headers=headers).status_code
            == 404
        )
    owner.put(
        policy, json={**PLAN, "renew": True, "revision": revision(owner, doc)}
    ).raise_for_status()
    team = create(
        owner, org, "teams", "Atlas", create(owner, org, "branches", "Division")
    )
    assign(owner, org, author, [team], common=True)
    assert author.put(policy, json=data, headers=headers).status_code == 200
    url = org + "/library/moves"
    move = {
        "source": {"document_ids": [ident]},
        "destination": {"team_id": team, "folder_id": None},
    }
    proof = author.post(url + "/preview", json=move).raise_for_status().json()
    author.post(
        url, json={**move, "confirmation": proof["confirmation"]}, headers=key()
    ).raise_for_status()
    assert author.get(policy).status_code == 200
    assert author.put(policy, json=data, headers=headers).status_code == 404
    assert (
        author.post(policy + "/expire", json=expiry, headers=headers).status_code == 404
    )
    latest = key()
    payload = {**PLAN, "revision": revision(author, doc)}
    author.put(policy, json=payload, headers=latest).raise_for_status()
    author.delete(doc).raise_for_status()
    assert author.put(policy, json=payload, headers=latest).status_code == 404


def test_archived_renewal_replays_only_an_acknowledgement(operator: TestClient) -> None:
    owner, org = organization(operator)
    ident = publish(owner, org, "Guide", b"Archive me.")
    drain()
    owner.put(
        org + "/library/archive", json={"document_ids": [ident], "archived": True}
    ).raise_for_status()
    elapse(ident)
    doc = org + "/documents/" + ident
    policy = doc + "/maintenance"
    data = {**PLAN, "renew": True, "revision": revision(owner, doc)}
    headers = key()
    for _ in range(2):
        assert owner.put(
            policy, json=data, headers=headers
        ).raise_for_status().json() == {"ok": True}
        assert owner.get(policy).status_code == 404
    assert owner.put(policy, json=data, headers=key()).status_code == 404
