"""Lost file mutation responses never duplicate work or confer access."""

import logging
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from service import embeddings
from service.db import engine
from tests import fixtures
from tests.corpus import pdf
from tests.test_access import add, create, organization
from tests.test_knowledge import assign, drain, file, publish


@pytest.fixture(autouse=True)
def deterministic(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(embeddings, "remote", fixtures.vectors)


def key() -> dict[str, str]:
    return {"Idempotency-Key": str(uuid4())}


def test_concurrent_uploads_are_scoped_and_atomic(
    operator: TestClient, caplog: pytest.LogCaptureFixture
) -> None:
    owner, org = organization(operator)
    foreign, outside = organization(operator)
    author = add(owner, org)
    assign(owner, org, author, [], common=True)
    data = {"title": "Confidential instructions", **file(b"Unlogged payload")}
    url = org + "/documents"
    headers = key()
    with (
        caplog.at_level(logging.INFO, logger="uvicorn.error"),
        ThreadPoolExecutor(2) as pool,
    ):
        replies = list(
            pool.map(lambda _: author.post(url, json=data, headers=headers), range(2))
        )
    first, again = replies
    assert first.status_code == again.status_code == 202
    assert (
        first.json() == again.json()
        and first.headers["Location"] == again.headers["Location"]
    )
    assert author.get(url).json()["total"] == 1
    assert author.get(org + "/imports").json()["total"] == 1
    for private in (data["title"], data["content"], headers["Idempotency-Key"]):
        assert private not in caplog.text
    for change in (
        {"title": "Another"},
        file(b"Changed"),
        {"preview_only": True},
        {"format": "md"},
    ):
        conflict = author.post(url, json={**data, **change}, headers=headers)
        assert conflict.status_code == 409 and conflict.json() == {"code": "conflict"}
        assert "Location" not in conflict.headers
    duplicates = [
        author.post(url, json=data, headers=key()),
        owner.post(url, json=data, headers=headers),
        foreign.post(outside + "/documents", json=data, headers=headers),
    ]
    assert all(r.status_code == 202 for r in duplicates)
    assert len({r.json()["id"] for r in [first, *duplicates]}) == 4
    assert foreign.post(url, json=data, headers=headers).status_code == 404
    assert (
        author.post(url, json=data, headers={"Idempotency-Key": "invalid"}).status_code
        == 422
    )
    with engine.connect() as conn:
        assert (
            conn.scalar(
                text("SELECT count(*) FROM document_requests WHERE request_id=:key"),
                {"key": headers["Idempotency-Key"]},
            )
            == 3
        )
    drain()


def test_restore_and_replacement_follow_the_accepted_version(
    operator: TestClient,
) -> None:
    owner, org = organization(operator)
    headers = key()
    docs = org + "/documents"
    data = {"title": "Handbook", **file(b"First")}
    initial = owner.post(docs, json=data, headers=headers).raise_for_status()
    path = docs + "/" + initial.json()["id"]
    drain()
    other = publish(owner, org, "Manual", b"Book")
    drain()
    replace = path + "/versions"
    updated = file(b"Second")
    second = owner.post(replace, json=updated, headers=headers).raise_for_status()
    assert second.json()["latest"]["number"] == 2
    assert (
        owner.post(
            docs + "/" + other + "/versions", json=updated, headers=headers
        ).status_code
        == 409
    )
    drain()
    restore = replace + "/1/restore"
    choice = {"expected_latest": 2}
    third = owner.post(restore, json=choice, headers=headers).raise_for_status()
    drain()
    for url, body, receipt in [
        (docs, data, initial),
        (replace, updated, second),
        (restore, choice, third),
    ]:
        result = owner.post(url, json=body, headers=headers)
        assert (
            result.status_code == 202
            and result.headers["Location"] == receipt.headers["Location"]
        )
        assert result.json()["published"] == result.json()["latest"]["number"] == 3
    assert (
        owner.post(restore, json={"expected_latest": 3}, headers=headers).status_code
        == 409
    )
    assert (
        owner.post(replace + "/2/restore", json=choice, headers=headers).status_code
        == 409
    )
    assert owner.get(path).json()["latest"]["number"] == 3


def test_a_replayed_retry_does_not_resume_a_new_failure(operator: TestClient) -> None:
    owner, org = organization(operator)
    doc = publish(owner, org, "Blank", pdf(None), "pdf")
    drain()
    path = org + "/documents/" + doc
    headers = key()
    url = path + "/retry?expected_latest=1"
    assert owner.post(url, headers=headers).status_code == 202
    drain()
    again = owner.post(url, headers=headers).raise_for_status()
    assert again.json()["latest"]["state"] == "failed"
    assert owner.get(again.headers["Location"]).json()["runs"] == 2
    assert owner.post(path + "/retry", headers=headers).json() == {"code": "conflict"}
    assert owner.post(url, headers=key()).json()["latest"]["state"] == "pending"
    drain()


def test_replay_checks_edit_permission_before_reporting_a_conflict(
    operator: TestClient,
) -> None:
    owner, org = organization(operator)
    author = add(owner, org)
    assign(owner, org, author, [], common=True)
    headers = key()
    docs = org + "/documents"
    data = {"title": "Sensitive", **file(b"Atlas")}
    original = author.post(docs, json=data, headers=headers).raise_for_status()
    path = docs + "/" + original.json()["id"]
    drain()
    assign(owner, org, author, [])
    for payload in (data, {**data, "title": "Other"}):
        refusal = author.post(docs, json=payload, headers=headers)
        assert refusal.status_code == 404 and refusal.json() == {"code": "not_found"}
    assign(owner, org, author, [], common=True)
    assert (
        author.post(docs, json=data, headers=headers).json()["id"]
        == original.json()["id"]
    )
    owner.delete(path).raise_for_status()
    assert author.post(docs, json=data, headers=headers).status_code == 404
    assert author.get(docs).json()["total"] == 0
    with engine.connect() as conn:
        assert (
            conn.scalar(
                text(
                    "SELECT count(*) FROM document_requests WHERE request_id=:key AND document_id IS NULL AND version IS NULL AND fingerprint IS NULL"
                ),
                {"key": headers["Idempotency-Key"]},
            )
            == 1
        )


def test_transfer_invalidates_replay_even_when_editor_keeps_both_grants(
    operator: TestClient,
) -> None:
    owner, org = organization(operator)
    author = add(owner, org)
    team = create(
        owner, org, "teams", "Atlas", create(owner, org, "branches", "Division")
    )
    assign(owner, org, author, [team], common=True)
    headers = key()
    docs = org + "/documents"
    data = {"title": "Procedures", "team_id": team, **file(b"Atlas")}
    original = author.post(docs, json=data, headers=headers).raise_for_status()
    doc = original.json()["id"]
    drain()
    url = org + "/library/moves"
    for target in ({"folder_id": None}, {"folder_id": None, "team_id": team}):
        move = {"source": {"document_ids": [doc]}, "destination": target}
        proof = author.post(url + "/preview", json=move).raise_for_status().json()
        author.post(
            url, json={**move, "confirmation": proof["confirmation"]}, headers=key()
        ).raise_for_status()
        assert author.post(docs, json=data, headers=headers).status_code == 404
        assert author.get(docs + "/" + doc).json()["editable"]
