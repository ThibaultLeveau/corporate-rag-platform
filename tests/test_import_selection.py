"""Exercise private selection changes, path hygiene and replay boundaries."""

from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from service import ingestion
from service.db import engine
from tests.test_access import add, create, organization
from tests.test_import_preview import key, staged
from tests.test_imports import archive, entry, request, zipped
from tests.test_knowledge import assign
from tests.test_upload_parts import location, part, transfer


def test_creation_key_can_replace_payload_id_and_is_scoped(
    operator: TestClient,
) -> None:
    owner, org = organization(operator)
    endpoint = org + "/imports"
    headers = key()
    body = {"files": [entry("A.txt", b"Atlas")]}
    assert owner.post(endpoint, json=body).status_code == 422
    with ThreadPoolExecutor(max_workers=2) as pool:
        sent = list(
            pool.map(
                lambda _: owner.post(endpoint, json=body, headers=headers), range(2)
            )
        )
    assert all(r.status_code == 201 for r in sent)
    first = sent[0].json()
    assert first == sent[1].json()
    created = owner.post(
        endpoint, json={**body, "request_id": headers["Idempotency-Key"]}
    )
    assert created.json() == first
    changed = {"files": [entry("A.txt", b"new")]}
    assert owner.post(endpoint, headers=headers, json=changed).status_code == 409
    assert (
        owner.post(
            endpoint, headers=headers, json={**body, "request_id": str(uuid4())}
        ).status_code
        == 409
    )
    assert owner.post(endpoint, json=body, headers=key()).json()["id"] != first["id"]
    raw = zipped(archive({"A.txt": b"Atlas"}))
    raw.pop("request_id")
    second = (
        owner.post(endpoint + "/zip", json=raw, headers=headers)
        .raise_for_status()
        .json()
    )
    assert second["id"] != first["id"]
    assert owner.post(endpoint + "/zip", json=raw, headers=headers).json() == second
    policy = owner.get(endpoint).json()
    assert (
        policy["total"] == 3
        and "png" in policy["formats"]
        and "exe" not in policy["formats"]
    )


def test_masked_or_temporary_entries_cannot_start_uploads(operator: TestClient) -> None:
    owner, org = organization(operator)
    files = {
        "Équipe/.env": b"private",
        ".cache/Atlas.txt": b"metadata",
        "Équipe/~$Atlas.docx": b"lock",
        "Thumbs.DB": b"cache",
        "__MACOSX/Atlas.txt": b"fork",
        "Équipe/note.tmp": b"temporary",
        "Équipe/Note.txt~": b"backup",
        "Équipe/texte.utile.txt": b"document",
    }
    for payload, endpoint in (
        (request(files), "/imports"),
        (zipped(archive(files)), "/imports/zip"),
    ):
        result = owner.post(org + endpoint, json=payload).raise_for_status().json()
        assert (
            result["total"] == 8
            and result["skipped"] == 7
            and result["remaining"] == 1
            and result["failed"] == 0
        )
        batch = org + "/imports/" + result["id"]
        for item in result["items"][:-1]:
            assert item["state"] == "skipped" and item["excluded"]
            assert item["received_bytes"] == 0 and not item["upload_id"]
            assert owner.put(
                f"{batch}/items/{item['position']}/upload"
            ).status_code in (404, 409)
        assert (
            not result["items"][-1]["excluded"]
            and result["items"][-1]["path"] == "Équipe/texte.utile.txt"
        )
        assert owner.get(org + "/import-limits").json()["staged_bytes"] == (
            8 if endpoint.endswith("zip") else 0
        )
        owner.delete(batch).raise_for_status()


def test_extend_remove_and_never_recycle_position(operator: TestClient) -> None:
    owner, org = organization(operator)
    raw = b"Atlas"
    first = (
        owner.post(org + "/imports", json=request({"Équipe/A.txt": raw}))
        .raise_for_status()
        .json()
    )
    batch = org + "/imports/" + first["id"]
    upload = transfer(owner, org, batch)
    assert part(owner, upload, 1, raw).is_success
    assert owner.put(upload + "/complete").is_success
    path = location(upload)
    plan = {"decisions": [{"position": 1, "action": "publish"}]}
    before = owner.post(batch + "/preview", json=plan).raise_for_status().json()
    items = batch + "/items"
    assert owner.delete(items + "/1").status_code == 409
    additions = {"files": [entry("Équipe/B.txt", b"B"), entry("Équipe/C.txt", b"C")]}
    headers = key()
    with ThreadPoolExecutor(max_workers=2) as pool:
        responses = list(
            pool.map(
                lambda _: owner.post(items, json=additions, headers=headers), range(2)
            )
        )
    assert all(r.status_code == 201 for r in responses)
    assert responses[0].json() == responses[1].json()
    assert responses[0].json()["remaining"] == 3
    assert (
        owner.post(
            items, headers=headers, json={"files": additions["files"][:1]}
        ).status_code
        == 409
    )
    assert owner.post(items, headers=key(), json=additions).json() == {
        "code": "path_conflict"
    }
    assert (
        owner.post(
            batch + "/commit",
            headers=key(),
            json={**plan, "confirmation": before["confirmation"]},
        ).status_code
        == 409
    )
    assert owner.delete(items + "/1").is_success
    assert owner.get(upload).status_code == 404
    assert owner.get(org + "/import-limits").json()["used_bytes"] == 0
    ingestion.purge()
    assert not path.exists()
    assert owner.delete(items + "/3").is_success
    assert owner.post(items, headers=headers, json=additions).json()["remaining"] == 1
    assert owner.delete(items + "/3").status_code == 404
    more = owner.post(
        items, headers=key(), json={"files": [entry("Équipe/C.txt", b"corrected")]}
    )
    assert [i["position"] for i in more.json()["items"]] == [2, 4]
    assert owner.put(items + "/3/upload").status_code == 404
    assert owner.post(batch + "/cancel").is_success
    assert (
        owner.post(
            items, headers=key(), json={"files": [entry("D.txt", b"D")]}
        ).status_code
        == 409
    )


def test_selection_rechecks_owner_scope_limits_and_deadline(
    operator: TestClient,
) -> None:
    owner, org = organization(operator)
    root = create(owner, org, "branches", "R&D")
    team = create(owner, org, "teams", "Research", root)
    author = add(owner, org)
    assign(owner, org, author, [team])
    req = request({"a.txt": b"A", "b.txt": b"B"}, team_id=team)
    batch = org + "/imports/" + author.post(org + "/imports", json=req).json()["id"]
    items = batch + "/items"
    body = {"files": [entry("c.txt", b"C")]}
    assert owner.post(items, headers=key(), json=body).status_code == 404
    assert owner.delete(items + "/1").status_code == 404
    owner.put(org + "/import-limits", json={"batch_files": 2}).raise_for_status()
    assert author.post(items, headers=key(), json=body).status_code == 413
    assert author.get(batch).json()["remaining"] == 2
    owner.put(org + "/import-limits", json={}).raise_for_status()
    token = key()
    assert author.post(items, headers=token, json=body).status_code == 201
    assign(owner, org, author, [])
    assert author.post(items, headers=token, json=body).status_code == 404
    assert author.delete(items + "/1").status_code == 404
    assign(owner, org, author, [team])
    with engine.begin() as conn:
        conn.execute(
            text(
                "UPDATE import_batches SET created=now()-interval '25 hours' WHERE id=:id"
            ),
            {"id": batch.split("/")[-1]},
        )
    assert author.post(items, headers=key(), json=body).status_code == 409
    assert author.delete(items + "/2").status_code == 409
    ingestion.purge()
    zipped_batch = staged(owner, org, {"a.txt": b"zip"})
    assert (
        owner.post(zipped_batch + "/items", headers=key(), json=body).status_code == 409
    )


@pytest.mark.parametrize(
    "path",
    [
        "/private/a.txt",
        "C:/Documents/a.txt",
        "../a.txt",
        r"\folder\secret.txt",
        "A//Title.txt",
        "A/\u202eFile.txt",
    ],
)
def test_no_unsafe_path_on_append(operator: TestClient, path: str) -> None:
    owner, org = organization(operator)
    batch = owner.post(org + "/imports", json=request({"First.txt": b"test"})).json()
    url = org + "/imports/" + batch["id"] + "/items"
    response = owner.post(url, headers=key(), json={"files": [entry(path, b"secret")]})
    assert response.status_code == 422 and response.json() == {"code": "invalid"}
