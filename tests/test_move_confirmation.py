"""A move preview expires, is consumed once and cannot delegate access on retry."""

import logging
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from service import embeddings, ingestion
from service.db import engine
from tests import fixtures
from tests.test_access import add, create, organization, profile
from tests.test_folders import folder
from tests.test_knowledge import assign, drain, publish
from tests.test_maintenance import PLAN, revision


def key() -> dict[str, str]:
    return {"Idempotency-Key": str(uuid4())}


@pytest.fixture(autouse=True)
def deterministic(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(embeddings, "remote", fixtures.vectors)


def test_preview_is_random_expires_and_is_bound_to_actor(operator: TestClient) -> None:
    owner, org = organization(operator)
    author = add(owner, org)
    assign(owner, org, author, [], common=True)
    target = folder(owner, org, "Destination")
    doc = publish(owner, org, "Guide", b"Example")
    drain()
    url = org + "/library/moves"
    move = {"source": {"document_ids": [doc]}, "destination": {"folder_id": target}}
    proof = owner.post(url + "/preview", json=move).raise_for_status().json()
    again = owner.post(url + "/preview", json=move).raise_for_status().json()
    assert (
        proof["confirmation"] != again["confirmation"]
        and len(proof["confirmation"]) == 64
    )
    last = datetime.fromisoformat(proof["expires"])
    request = {**move, "confirmation": proof["confirmation"]}
    assert author.post(url, json=request, headers=key()).status_code == 409
    with engine.begin() as conn:
        now = conn.execute(text("SELECT clock_timestamp()")).scalar_one()
        assert 560 < (last - now).total_seconds() <= 600
        assert (
            conn.scalar(
                text("SELECT count(*) FROM move_previews WHERE user_id=:id"),
                {"id": profile(owner)["id"]},
            )
            == 2
        )
        conn.execute(
            text(
                "UPDATE move_previews SET expires=clock_timestamp() WHERE user_id=:id"
            ),
            {"id": profile(owner)["id"]},
        )
    stale = owner.post(url, json=request, headers=key())
    assert stale.status_code == 409 and stale.json() == {"code": "preview_required"}
    ingestion.purge()
    with engine.connect() as conn:
        assert not conn.scalar(
            text("SELECT EXISTS(SELECT FROM move_previews WHERE user_id=:id)"),
            {"id": profile(owner)["id"]},
        )
    assert owner.get(org + "/documents/" + doc).json().get("folder_id") != target
    proof = owner.post(url + "/preview", json=move).raise_for_status().json()
    request = {**move, "confirmation": proof["confirmation"]}
    assert owner.post(url, json=request).is_success
    assert owner.post(url, json=request).status_code == 409


def test_restored_delegation_policy_edit_and_return_to_same_folder_are_changes(
    operator: TestClient,
) -> None:
    owner, org = organization(operator)
    author = add(owner, org)
    team = create(
        owner, org, "teams", "Atlas", create(owner, org, "branches", "Division")
    )
    assign(owner, org, author, [team], common=True)
    start = folder(author, org, "Source", team_id=team)
    child = folder(author, org, "Sub", start, team_id=team)
    doc = publish(author, org, "Guide", b"Incident P1", team_id=team, folder_id=child)
    drain()
    url = org + "/library/moves"
    path = org + "/documents/" + doc
    move = {"source": {"folder_id": start}, "destination": {"folder_id": None}}

    def preview() -> str:
        return str(
            author.post(url + "/preview", json=move)
            .raise_for_status()
            .json()["confirmation"]
        )

    def confirm(proof: str, status: int) -> None:
        response = author.post(url, json={**move, "confirmation": proof}, headers=key())
        assert response.status_code == status
        if status != 200:
            assert author.get(path).json()["team_id"] == team
            assert owner.get(path).status_code == 404

    proof = preview()
    assign(owner, org, author, [team])
    confirm(proof, 403)
    assign(owner, org, author, [team], common=True)
    confirm(proof, 409)
    proof = preview()
    assert author.put(
        path + "/maintenance", json={**PLAN, "revision": revision(author, path)}
    ).is_success
    confirm(proof, 409)
    proof = preview()
    for name in ("Other", "Sub"):
        author.put(org + "/folders/" + child, json={"name": name}).raise_for_status()
    confirm(proof, 409)
    confirm(preview(), 200)


def test_duplicate_decision_returns_once_only_to_current_contributor(
    operator: TestClient, caplog: pytest.LogCaptureFixture
) -> None:
    owner, org = organization(operator)
    author = add(owner, org)
    root = create(owner, org, "branches", "Operations")
    team = create(owner, org, "teams", "API", root)
    assign(owner, org, author, [team], common=True)
    start = folder(author, org, "Control", team_id=team)
    child = folder(author, org, "Level", start, team_id=team)
    doc = publish(
        author,
        org,
        "Restricted title",
        b"Restricted text",
        team_id=team,
        folder_id=child,
    )
    drain()
    url = org + "/library/moves"
    move = {"source": {"folder_id": start}, "destination": {"folder_id": None}}
    proof = author.post(url + "/preview", json=move).raise_for_status().json()
    request = {**move, "confirmation": proof["confirmation"]}
    headers = key()
    with (
        caplog.at_level(logging.INFO, logger="uvicorn.error"),
        ThreadPoolExecutor(2) as pool,
    ):
        replies = list(
            pool.map(
                lambda _: author.post(url, json=request, headers=headers), range(2)
            )
        )
    assert all(r.status_code == 200 and r.json() == proof for r in replies)
    for r in replies:
        assert r.headers["X-Request-ID"] in caplog.text
    for secret in (
        "Restricted title",
        "Restricted text",
        proof["confirmation"],
        headers["Idempotency-Key"],
    ):
        assert secret not in caplog.text
    assert owner.get(org + "/documents/" + doc).status_code == 200
    assert author.post(
        url, json={**request, "confirmation": "b" * 64}, headers=headers
    ).json() == {"code": "conflict"}
    assert author.post(url, json=request, headers=key()).status_code == 409
    with engine.begin() as conn:
        assert (
            conn.scalar(
                text("SELECT count(*) FROM move_confirmations WHERE request_id=:key"),
                {"key": headers["Idempotency-Key"]},
            )
            == 1
        )
    assign(owner, org, author, [team])
    assert author.post(url, json=request, headers=headers).status_code == 403
    assign(owner, org, author, [], common=True)
    assert author.post(url, json=request, headers=headers).status_code == 404
    assign(owner, org, author, [team], common=True)
    assert author.post(url, json=request, headers=headers).json() == proof
    assert owner.delete(org + "/documents/" + doc).is_success
    assert author.post(url, json=request, headers=headers).status_code == 404


def test_declared_intent_is_checked_at_preview_and_commit(operator: TestClient) -> None:
    owner, org = organization(operator)
    team = create(owner, org, "teams", "Support", create(owner, org, "branches", "HQ"))
    assign(owner, org, owner, [team], role="owner")
    doc = publish(owner, org, "Guide", b"handbook")
    drain()
    url = org + "/library/moves"
    move = {
        "source": {"document_ids": [doc]},
        "destination": {"team_id": team, "folder_id": None},
    }
    for destination, good, wrong in (
        ({"folder_id": folder(owner, org, "Folder")}, "relocate", "transfer"),
        (move["destination"], "transfer", "relocate"),
    ):
        body = {**move, "destination": destination}
        bad = {**body, "intent": wrong}
        assert owner.post(url + "/preview", json=bad).status_code == 409
        ok = {**body, "intent": good}
        proof = owner.post(url + "/preview", json=ok).raise_for_status().json()
        assert proof["changes_audience"] is (good == "transfer")
        confirmation = proof["confirmation"]
        for invalid in [bad, body]:
            result = owner.post(
                url, json={**invalid, "confirmation": confirmation}, headers=key()
            )
            assert result.status_code == 409 and result.json() == {
                "code": "preview_required"
            }
        assert (
            owner.post(
                url, json={**ok, "confirmation": confirmation}, headers=key()
            ).json()
            == proof
        )


def test_keys_are_scoped_and_unconfirmed_changes_do_not_move(
    operator: TestClient,
) -> None:
    headers = key()
    for _ in range(2):
        owner, org = organization(operator)
        url = org + "/library/moves"
        target = folder(owner, org, "Target")
        for client in (owner, add(owner, org)):
            if client is not owner:
                assign(owner, org, client, [], common=True)
            source = folder(client, org, str(uuid4()))
            move = {
                "source": {"folder_id": source},
                "destination": {"folder_id": target},
            }
            proof = client.post(url + "/preview", json=move).raise_for_status().json()
            bad = {
                **move,
                "destination": {"folder_id": None},
                "confirmation": proof["confirmation"],
            }
            assert client.post(url, json=bad, headers=headers).status_code == 409
            good = {**move, "confirmation": proof["confirmation"]}
            assert (
                client.post(url, json=good, headers=headers).raise_for_status().json()
                == proof
            )
            assert client.post(url, json=good, headers=headers).json() == proof
