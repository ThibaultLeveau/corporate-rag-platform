"""Check the exact simulation shown to the actor before any publication."""

import base64
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from service import embeddings
from service.db import engine
from tests import fixtures
from tests.test_access import add, create, organization
from tests.test_articles import illustration
from tests.test_folders import folder
from tests.test_imports import archive, request, zipped
from tests.test_knowledge import assign, drain, file, publish
from tests.test_upload_parts import location, part, transfer


@pytest.fixture(autouse=True)
def deterministic(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(embeddings, "remote", fixtures.vectors)


def staged(client: TestClient, org: str, files: dict[str, bytes], **scope: str) -> str:
    created = client.post(org + "/imports/zip", json=zipped(archive(files), **scope))
    return org + "/imports/" + str(created.raise_for_status().json()["id"])


def key() -> dict[str, str]:
    return {"Idempotency-Key": str(uuid4())}


def test_exact_destination_simulation_and_atomic_replay(operator: TestClient) -> None:
    owner, org = organization(operator)
    batch = staged(
        owner,
        org,
        {
            "Support/Notice.txt": b"First",
            "Support/notice.md": b"# Second",
            "Ailleurs/Notice.txt": b"Third",
            "Support/Double.txt": b"First",
            "Photo.png": base64.b64decode(illustration()["content"]),
            "Invalid.pdf": b"not a PDF",
        },
    )
    items = owner.get(batch).json()["items"]
    assert [i["collision"] for i in items] == [None, "batch", None, "batch", None, None]
    assert items[1]["related_path"] == "Support/Notice.txt"
    choices = {
        "decisions": [
            {"position": 1, "action": "publish"},
            {"position": 2, "action": "copy"},
            {"position": 3, "action": "publish"},
            {"position": 4, "action": "skip"},
            {"position": 5, "action": "publish"},
        ]
    }
    with (
        patch("service.generation.request_provider") as model,
        patch("service.embeddings.remote") as embed,
    ):
        result = owner.post(batch + "/preview", json=choices)
        assert result.status_code == 200, result.text
        plan = result.json()
        assert plan["created"] == 4 and plan["versions"] == 0 and plan["skipped"] == 1
        assert (
            plan["duplicates"] == 1 and plan["rejected"] == 1 and plan["waiting"] == 0
        )
        assert plan["limits"]["file_mib"] == 8 and plan["size"] == sum(
            items[i]["size"] for i in (0, 1, 2, 4)
        )
        assert (
            plan["items"][1]["title"] == "notice (2)"
            and plan["items"][4]["ocr"] == "likely"
        )
        assert plan["items"][2]["path"] == "Ailleurs/Notice.txt"
        assert owner.get(org + "/documents").json()["total"] == 0
        assert owner.get(org + "/folders").json()["total"] == 0
        model.assert_not_called()
        embed.assert_not_called()
    headers = key()
    accepted = {**choices, "confirmation": plan["confirmation"]}
    different = {**accepted, "decisions": [{"position": 1, "action": "skip"}]}
    assert (
        owner.post(batch + "/commit", headers=headers, json=different).status_code
        == 409
    )
    assert owner.post(batch + "/commit", json=accepted).status_code == 422
    assert owner.get(batch).json()["remaining"] == 5
    with ThreadPoolExecutor(max_workers=2) as pool:
        sent = list(
            pool.map(
                lambda _: owner.post(batch + "/commit", json=accepted, headers=headers),
                range(2),
            )
        )
    assert sent[0].json() == sent[1].json()
    assert all(r.status_code == 202 and r.headers["location"] == batch for r in sent)
    assert sent[0].json()["processing"] == 4
    assert (
        owner.post(batch + "/commit", headers=headers, json=different).status_code
        == 409
    )
    assert (
        owner.post(batch + "/commit", headers=key(), json=accepted).status_code == 409
    )
    docs = owner.get(org + "/documents").json()
    assert docs["total"] == 4 and "notice (2)" in {d["title"] for d in docs["items"]}
    drain()
    assert (
        owner.post(batch + "/commit", headers=headers, json=accepted).json()
        == owner.get(batch).json()
    )
    assert owner.get(org + "/documents").json()["total"] == 4


def test_version_target_duplicate_and_late_edits(operator: TestClient) -> None:
    owner, org = organization(operator)
    original = publish(owner, org, "Guide", b"Old")
    other = publish(owner, org, "Other", b"Existing")
    drain()
    batch = staged(owner, org, {"Guide.md": b"New", "Duplicate.txt": b"Existing"})
    items = owner.get(batch).json()["items"]
    assert all(i["replaceable"] for i in items)
    assert [i["collision"] for i in items] == ["title", "duplicate"]
    decisions = [
        {
            "position": i,
            "action": "replace",
            "expected_document": doc,
            "expected_latest": 1,
        }
        for i, doc in enumerate((original, other), 1)
    ]
    body = {"decisions": decisions}
    result = owner.post(batch + "/preview", json=body).raise_for_status().json()
    assert (
        result["versions"] == 2 and result["duplicates"] == 1 and result["created"] == 0
    )
    assert result["items"][1]["title"] == "Other"
    doc = org + "/documents/" + other
    owner.post(doc + "/versions", json=file(b"Intermediate")).raise_for_status()
    drain()
    assert (
        owner.post(
            batch + "/commit",
            json={**body, "confirmation": result["confirmation"]},
            headers=key(),
        ).status_code
        == 409
    )
    assert owner.get(org + "/documents/" + original).json()["latest"]["number"] == 1
    assert owner.get(batch).json()["remaining"] == 2
    assert owner.post(batch + "/preview", json=body).status_code == 409
    decisions[1] = {"position": 2, "action": "publish"}
    updated = owner.post(batch + "/preview", json=body).raise_for_status().json()
    confirmed = owner.post(
        batch + "/commit",
        json={**body, "confirmation": updated["confirmation"]},
        headers=key(),
    )
    assert confirmed.status_code == 202
    rows = confirmed.json()["items"]
    assert rows[0]["version"] == 2 and rows[0]["document_id"] == original
    assert rows[1]["document_id"] != other


def test_expiry_destination_and_quota_rechecked(operator: TestClient) -> None:
    owner, org = organization(operator)
    parent = folder(owner, org, "Atlas")
    batch = staged(
        owner, org, {"A/Atlas.md": b"First", "B/Atlas.md": b"Second"}, folder_id=parent
    )
    body = {"decisions": [{"position": p, "action": "publish"} for p in (1, 2)]}

    def simulate() -> str:
        data = owner.post(batch + "/preview", json=body).raise_for_status().json()
        assert data["destination"][-1] in ("Atlas", "New")
        return str(data["confirmation"])

    def refused(token: str) -> None:
        assert owner.post(
            batch + "/commit", json={**body, "confirmation": token}, headers=key()
        ).status_code in (409, 413)
        assert owner.get(batch).json()["remaining"] == 2
        assert owner.get(org + "/documents").json()["total"] == 0
        assert owner.get(org + "/folders").json()["total"] == 1

    token = simulate()
    with engine.begin() as conn:
        conn.execute(
            text(
                "UPDATE import_previews SET expires=now()-interval '1 second' WHERE id=:id"
            ),
            {"id": token},
        )
    refused(token)
    token = simulate()
    owner.put(org + "/import-limits", json={"batch_files": 1}).raise_for_status()
    refused(token)
    owner.put(org + "/import-limits", json={}).raise_for_status()
    token = simulate()
    owner.put(org + "/folders/" + parent, json={"name": "New"}).raise_for_status()
    refused(token)
    assert simulate() != token


def test_revocation_and_no_cross_audience_hints(operator: TestClient) -> None:
    owner, org = organization(operator)
    outsider, other = organization(operator, "Outside")
    root = create(owner, org, "branches", "Platform")
    a = create(owner, org, "teams", "API", root)
    b = create(owner, org, "teams", "Other", root)
    editor = add(owner, org)
    assign(owner, org, owner, [a, b], role="owner", common=True)
    assign(owner, org, editor, [a])
    hidden = publish(owner, org, "Hidden", b"secret", team_id=b)
    drain()
    batch = staged(editor, org, {"Public.txt": b"secret"}, team_id=a)
    choices = {"decisions": [{"position": 1, "action": "publish"}]}
    result = editor.post(batch + "/preview", json=choices).raise_for_status()
    assert hidden not in result.text and "Hidden" not in result.text
    plan = result.json()
    assert (
        plan["duplicates"] == 0
        and plan["created"] == 1
        and plan["destination"][-1] == "API"
    )
    accepted = {**choices, "confirmation": plan["confirmation"]}
    headers = key()
    for actor, url in [(owner, batch), (outsider, batch.replace(org, other))]:
        assert actor.post(url + "/preview", json=choices).status_code == 404
        assert (
            actor.post(url + "/commit", json=accepted, headers=headers).status_code
            == 404
        )
    assign(owner, org, editor, [])
    assert (
        editor.post(batch + "/commit", json=accepted, headers=headers).status_code
        == 404
    )
    assign(owner, org, editor, [a])
    refreshed = editor.post(batch + "/preview", json=choices).raise_for_status().json()
    accepted["confirmation"] = refreshed["confirmation"]
    assert (
        editor.post(batch + "/commit", json=accepted, headers=headers).status_code
        == 202
    )
    assign(owner, org, editor, [])
    assert (
        editor.post(batch + "/commit", json=accepted, headers=headers).status_code
        == 404
    )
    other_batch = staged(owner, org, {"Public.txt": b"secret"}, team_id=b)
    choice = {"decisions": [{"position": 1, "action": "copy"}]}
    duplicate = (
        owner.post(other_batch + "/preview", json=choice).raise_for_status().json()
    )
    assert duplicate["duplicates"] == 1
    assert (
        owner.post(
            other_batch + "/commit",
            json={**choice, "confirmation": duplicate["confirmation"]},
            headers=headers,
        ).status_code
        == 202
    )


def test_late_integrity_failure_rolls_back_first_item_and_folder(
    operator: TestClient,
) -> None:
    owner, org = organization(operator)
    raw = {"Team/A.txt": b"Alpha", "Team/B.txt": b"Beta"}
    data = owner.post(org + "/imports", json=request(raw)).raise_for_status().json()
    batch = org + "/imports/" + data["id"]
    slots = []
    for number, body in enumerate(raw.values(), 1):
        info = owner.put(f"{batch}/items/{number}/upload").raise_for_status().json()
        url = org + "/uploads/" + info["id"]
        assert part(owner, url, 1, body).is_success
        assert owner.put(url + "/complete").raise_for_status().json()["verified"]
        slots.append(url)
    actions = {"decisions": [{"position": p, "action": "publish"} for p in (1, 2)]}
    plan = owner.post(batch + "/preview", json=actions).raise_for_status().json()
    data = {**actions, "confirmation": plan["confirmation"]}
    headers = key()
    location(slots[1]).write_bytes(b"Fake")
    response = owner.post(batch + "/commit", headers=headers, json=data)
    assert response.status_code == 503 and response.json() == {
        "code": "integrity_failed"
    }
    assert owner.get(org + "/documents").json()["total"] == 0
    assert owner.get(org + "/folders").json()["total"] == 0
    assert all(owner.get(url).json()["verified"] for url in slots)
    location(slots[1]).write_bytes(b"Beta")
    assert owner.post(batch + "/commit", headers=headers, json=data).status_code == 202
    assert owner.get(org + "/documents").json()["total"] == 2


def test_only_verified_bytes_and_explicit_subset(operator: TestClient) -> None:
    owner, org = organization(operator)
    raw = b"Test"
    data = owner.post(
        org + "/imports", json=request({"A.txt": raw, "B.txt": b"Another"})
    ).json()
    batch = org + "/imports/" + data["id"]
    choices = {"decisions": [{"position": 1, "action": "publish"}]}
    assert owner.post(batch + "/preview", json=choices).status_code == 409
    upload = transfer(owner, org, batch)
    assert part(owner, upload, 1, raw).is_success
    assert owner.post(batch + "/preview", json=choices).status_code == 409
    owner.put(upload + "/complete").raise_for_status()
    for invalid in [
        [],
        choices["decisions"] * 2,
        [{"position": 1, "action": "retry"}],
        [{"position": 1, "action": "publish", "content": "Test"}],
    ]:
        assert (
            owner.post(batch + "/preview", json={"decisions": invalid}).status_code
            == 422
        )
    plan = owner.post(batch + "/preview", json=choices).raise_for_status().json()
    assert plan["waiting"] == 1
    committed = owner.post(
        batch + "/commit",
        json={**choices, "confirmation": plan["confirmation"]},
        headers=key(),
    )
    assert committed.status_code == 202 and committed.json()["remaining"] == 1
    assert committed.json()["items"][1]["state"] == "waiting"
