"""An accepted decision is replayable without granting review or stewardship."""

import logging
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient

from service import embeddings
from tests import fixtures
from tests.test_access import add, organization, profile
from tests.test_corrections import CHANGE, receipt
from tests.test_document_requests import key
from tests.test_knowledge import assign, drain, publish
from tests.test_maintenance import PLAN, elapse, revision


@pytest.fixture(autouse=True)
def deterministic(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(embeddings, "remote", fixtures.vectors)


def test_lost_correction_and_approval_preserve_history(
    operator: TestClient, caplog: pytest.LogCaptureFixture
) -> None:
    owner, org = organization(operator)
    author = add(owner, org)
    assign(owner, org, author, [], common=True)
    doc = receipt(author, org)
    version = doc + "/versions/1"
    url = version + "/review"
    headers = key()
    with caplog.at_level(logging.INFO), ThreadPoolExecutor(2) as pool:
        results = list(
            pool.map(lambda _: author.post(url, json=CHANGE, headers=headers), range(2))
        )
    assert all(r.status_code == 200 for r in results)
    assert results[0].json() == results[1].json()
    assert headers["Idempotency-Key"] not in caplog.text
    assert str(CHANGE["body"]) not in caplog.text
    assert author.get(version + "/corrections").json()["total"] == 1
    assert author.get(url).json()["revision"] == 2
    for change in (
        {"reason": "wording"},
        {"body": "Total 42"},
        {"revision": 2},
        {"position": 2},
    ):
        conflict = author.post(url, json={**CHANGE, **change}, headers=headers)
        assert conflict.status_code == 409 and conflict.json() == {"code": "conflict"}
    assert author.post(url, json=CHANGE, headers=key()).json() == {
        "code": "review_conflict"
    }
    approval = {"action": "approve", "revision": 2}
    assert author.post(url, json=approval, headers=headers).json() == {
        "code": "conflict"
    }
    acceptance = key()
    assert author.post(url, json=approval, headers=acceptance).status_code == 200
    drain()
    for payload, token in [(CHANGE, headers), (approval, acceptance)]:
        current = (
            author.post(url, json=payload, headers=token).raise_for_status().json()
        )
        assert current["published"] == 1 and current["latest"]["state"] == "ready"
    assert author.get(version + "/corrections").json()["total"] == 1
    assign(owner, org, author, [])
    for payload in (approval, {**approval, "action": "reject"}):
        assert author.post(url, json=payload, headers=acceptance).status_code == 404
    owner.delete(doc).raise_for_status()
    assign(owner, org, author, [], common=True)
    assert author.post(url, json=CHANGE, headers=headers).status_code == 404


def test_repeated_rejection_preserves_the_failure(operator: TestClient) -> None:
    owner, org = organization(operator)
    doc = receipt(owner, org)
    url = doc + "/versions/1/review"
    headers = key()
    data = {"action": "reject", "revision": 1}
    denied = owner.post(url, json=data, headers=headers).raise_for_status().json()
    assert denied["latest"]["error"] == "review_rejected"
    assert (
        owner.post(url, json=data, headers=headers).raise_for_status().json() == denied
    )
    assert (
        owner.post(url, json={**data, "action": "approve"}, headers=headers).status_code
        == 409
    )


def test_review_receipts_require_the_current_steward(operator: TestClient) -> None:
    owner, org = organization(operator)
    peer = add(owner, org)
    assign(owner, org, peer, [], common=True)
    ident = publish(owner, org, "Guide", b"Hours: 9 to 5.")
    drain()
    doc = org + "/documents/" + ident
    policy = doc + "/maintenance"
    url = policy + "/confirm"
    headers = key()
    data = {"expected_version": 1, "review_at": None, "revision": revision(owner, doc)}
    with ThreadPoolExecutor(2) as pool:
        answers = list(
            pool.map(lambda _: owner.post(url, json=data, headers=headers), range(2))
        )
    assert all(a.status_code == 200 for a in answers)
    assert answers[0].json() == answers[1].json()
    assert (
        answers[0].json()["reviewed_at"] and answers[0].json()["reviewed_version"] == 1
    )
    assert owner.post(
        url, json={**data, "review_at": "2098-01-01T00:00:00Z"}, headers=headers
    ).json() == {"code": "conflict"}
    assert peer.post(url, json=data, headers=headers).json() == {
        "code": "policy_conflict"
    }
    assert owner.post(url, json=data, headers=key()).json() == {
        "code": "policy_conflict"
    }
    owner.put(
        policy,
        json={
            **PLAN,
            "revision": revision(owner, doc),
            "steward_id": profile(peer)["id"],
        },
    ).raise_for_status()
    for payload in (data, {**data, "revision": revision(owner, doc)}):
        assert owner.post(url, json=payload, headers=headers).status_code == 404
    updated = {**data, "revision": revision(peer, doc)}
    assert peer.post(url, json=updated, headers=headers).status_code == 200
    elapse(ident)
    assert peer.post(url, json=updated, headers=headers).status_code == 404
