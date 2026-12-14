"""Check action receipts under concurrency, withdrawal and late retries."""

from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from service import embeddings
from service.db import engine
from tests import fixtures
from tests.test_access import add, create, organization
from tests.test_import_preview import key, staged
from tests.test_imports import encoded, request
from tests.test_knowledge import assign, drain
from tests.test_upload_parts import location, manifest, part, transfer
from tests.test_zip_binary import packed, prepare_archive, stage


@pytest.fixture(autouse=True)
def deterministic(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(embeddings, "remote", fixtures.vectors)


def test_open_and_seal_follow_the_live_slot(operator: TestClient) -> None:
    owner, org = organization(operator)
    raw = b"Unique receipt"
    batch = manifest(owner, org, raw)
    other = manifest(owner, org, raw)
    url = batch + "/items/1/upload"
    headers = key()
    with ThreadPoolExecutor(2) as pool:
        a, b = pool.map(
            lambda _: owner.put(url, headers=headers).raise_for_status().json(),
            range(2),
        )
    assert a == b
    assert owner.put(other + "/items/1/upload", headers=headers).status_code == 409
    session = org + "/uploads/" + a["id"]
    finish = session + "/complete"
    assert owner.put(finish, headers=headers).status_code == 409
    part(owner, session, 1, raw).raise_for_status()
    assert owner.put(url, headers=headers).json()["received"] == [1]
    result = owner.put(finish, headers=headers).raise_for_status().json()
    assert result["verified"] and owner.put(finish, headers=headers).json() == result
    second = transfer(owner, org, other)
    part(owner, second, 1, raw).raise_for_status()
    assert owner.put(second + "/complete", headers=headers).status_code == 409
    assert not owner.get(second).json()["verified"]
    location(session).write_bytes(b"X" * len(raw))
    assert not owner.put(finish, headers=headers).is_success
    owner.delete(session).raise_for_status()
    assert owner.put(url, headers=headers).status_code == 404
    assert owner.put(second + "/complete", headers=headers).status_code == 404
    assert owner.get(batch).json()["items"][0]["upload_id"] is None
    assert owner.put(url, headers=key()).json()["id"] != a["id"]
    with engine.connect() as conn:
        assert (
            conn.scalar(
                text("""SELECT count(*) FROM import_actions WHERE request_id=:key
            AND batch_id IS NULL AND position IS NULL AND upload_id IS NULL AND fingerprint IS NULL"""),
                {"key": headers["Idempotency-Key"]},
            )
            == 2
        )


def test_replaying_a_cancellation_does_not_cancel_resumed_work(
    operator: TestClient,
) -> None:
    owner, org = organization(operator)
    batch = staged(owner, org, {"Pilot.txt": b"Atlas P1 active"})
    item = batch + "/items/1"
    cancel = batch + "/cancel"
    stop = cancel + "?include_processing=true"
    choice = {"action": "retry"}
    request_key = key()
    owner.put(item, json={}).raise_for_status()
    assert owner.post(stop, headers=request_key).json()["skipped"] == 1
    assert (
        owner.put(item, json=choice, headers=request_key).json()["state"] == "pending"
    )
    assert owner.post(stop, headers=request_key).json()["processing"] == 1
    assert owner.post(cancel, headers=request_key).status_code == 409
    assert owner.post(stop, headers=key()).json()["skipped"] == 1
    assert (
        owner.put(item, json=choice, headers=request_key).json()["state"] == "skipped"
    )
    assert owner.put(item, json=choice, headers=key()).json()["state"] == "pending"
    drain()
    assert owner.put(item, json=choice, headers=request_key).json()["state"] == "ready"
    owner.delete(batch).raise_for_status()
    fresh = staged(owner, org, {"Other.txt": b"Other"})
    assert owner.post(fresh + "/cancel", headers=request_key).status_code == 404
    assert (
        owner.put(fresh + "/items/1", json={}, headers=request_key).status_code == 404
    )
    assert owner.get(fresh).json()["remaining"] == 1


def test_decisions_bind_position_bytes_and_identity(operator: TestClient) -> None:
    owner, org = organization(operator)
    author = add(owner, org)
    team = create(
        owner, org, "teams", "Pilot", create(owner, org, "branches", "Division")
    )
    assign(owner, org, author, [team])
    raw = b"Author only"
    body = request({"Alpha.txt": raw, "Beta.txt": b"Beta"}, team_id=team)
    batch = (
        org
        + "/imports/"
        + author.post(org + "/imports", json=body).raise_for_status().json()["id"]
    )
    one = batch + "/items/1"
    two = batch + "/items/2"
    data = {"content": encoded(raw)}
    headers = key()
    with ThreadPoolExecutor(2) as pool:
        a, b = pool.map(
            lambda _: (
                author.put(one, json=data, headers=headers).raise_for_status().json()
            ),
            range(2),
        )
    assert a == b and a["state"] == "pending"
    assert (
        author.put(one, json={**data, "action": "publish"}, headers=headers).json() == a
    )
    skip = {"action": "skip"}
    for change in (skip, {"content": encoded(b"Other")}, {**data, "action": "copy"}):
        assert author.put(one, json=change, headers=headers).status_code == 409
    assert author.put(two, json=skip, headers=headers).status_code == 409
    assert owner.put(one, json=skip, headers=headers).status_code == 404
    assert author.get(batch).json()["remaining"] == 1
    own = manifest(owner, org, raw)
    assert (
        owner.put(own + "/items/1", json=skip, headers=headers).json()["state"]
        == "skipped"
    )
    assign(owner, org, author, [])
    assert author.put(one, json=skip, headers=headers).status_code == 404
    assign(owner, org, author, [team])
    drain()
    author.delete(org + "/documents/" + a["document_id"]).raise_for_status()
    assert author.put(two, json=skip, headers=headers).status_code == 404
    assert author.get(batch).json()["total"] == 1


def test_expand_requires_the_same_live_batch(operator: TestClient) -> None:
    owner, org = organization(operator)
    other, outside = organization(operator)
    raw = packed({"Leaf.txt": b"Content"})
    headers = key()
    batches = [prepare_archive(owner, org, raw) for _ in range(2)]
    for batch in batches:
        stage(owner, org, batch, raw)
    one, two = [b + "/expand" for b in batches]
    expanded = owner.put(one, headers=headers).raise_for_status().json()
    assert expanded["expanded"] and owner.put(one, headers=headers).json() == expanded
    assert owner.put(two, headers=headers).status_code == 409
    assert owner.put(two, headers={"Idempotency-Key": "invalid"}).status_code == 422
    assert not owner.get(batches[1]).json()["expanded"]
    outside_batch = prepare_archive(other, outside, raw)
    stage(other, outside, outside_batch, raw)
    assert other.put(outside_batch + "/expand", headers=headers).is_success
    with engine.begin() as conn:
        conn.execute(
            text(
                "UPDATE import_batches SET created=now()-interval '31 days' WHERE id=:id"
            ),
            {"id": expanded["id"]},
        )
    assert owner.put(two, headers=headers).status_code == 404
