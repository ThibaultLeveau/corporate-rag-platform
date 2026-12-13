"""Resume after lost replies, verify before confirmation and release every reservation."""

import hashlib
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from httpx2 import Response
from sqlalchemy import text

from service import embeddings, ingestion, library
from service.db import engine
from tests import fixtures
from tests.test_access import add, create, organization, pwd, signed
from tests.test_imports import encoded, request
from tests.test_knowledge import assign, drain

PART = 1024**2


@pytest.fixture(autouse=True)
def deterministic(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(embeddings, "remote", fixtures.vectors)


def manifest(
    client: TestClient,
    org: str,
    raw: bytes,
    path: str = "Équipe/Relais.txt",
    **scope: str,
) -> str:
    batch = (
        client.post(org + "/imports", json=request({path: raw}, **scope))
        .raise_for_status()
        .json()
    )
    assert isinstance(batch["id"], str)
    return org + "/imports/" + batch["id"]


def transfer(client: TestClient, org: str, batch: str) -> str:
    result = client.put(batch + "/items/1/upload").raise_for_status()
    assert (
        result.status_code == 200
        and result.headers["cache-control"] == "private, no-store"
    )
    assert not any(
        key in result.text for key in ["storage", "path", "sha256", "digest"]
    )
    ident = result.json()["id"]
    assert isinstance(ident, str)
    return org + "/uploads/" + ident


def part(
    client: TestClient, url: str, number: int, content: bytes, digest: str | None = None
) -> Response:
    return client.put(
        url + "/parts/" + str(number),
        content=content,
        headers={
            "Content-Type": "application/octet-stream",
            "X-Part-SHA256": digest or hashlib.sha256(content).hexdigest(),
        },
    )


def location(url: str) -> Path:
    with engine.begin() as conn:
        return library.FILES / str(
            conn.scalar(
                text("SELECT storage FROM upload_sessions WHERE id=:id"),
                {"id": url.split("/")[-1]},
            )
        )


def test_out_of_order_resume_and_confirm_once(operator: TestClient) -> None:
    owner, org = organization(operator)
    raw = b"<!--" + b" " * PART + b"--><p>Atlas P1 : 15 minutes</p>"
    batch = manifest(owner, org, raw, "Équipe/Relais.html")
    url = transfer(owner, org, batch)
    item = batch + "/items/1"
    path = location(url)
    assert not path.exists()
    assert transfer(owner, org, batch) == url
    initial = owner.get(url).raise_for_status().json()
    assert (
        initial["part_size"] == PART
        and initial["received"] == []
        and initial["missing"] == [1, 2]
    )
    assert (
        initial["size"] == len(raw)
        and not initial["verified"]
        and initial["received_bytes"] == 0
    )
    assert owner.get(org + "/import-limits").json()["staged_bytes"] == len(raw)
    assert part(owner, url, 2, raw[PART:]).is_success
    assert path.is_file() and path.stat().st_mode & 0o077 == 0
    assert str(path.name) not in url
    assert owner.put(url + "/complete").status_code == 409
    assert owner.put(item, json={"content": encoded(raw)}).status_code == 409
    second = signed(
        "/session", email=owner.get("/api/v1/session").json()["email"], password=pwd
    )
    partial = second.get(url).raise_for_status().json()
    assert partial["missing"] == [1] and partial["received"] == [2]
    assert partial["received_bytes"] == len(raw) - PART
    assert second.get(batch).json()["items"][0]["received_bytes"] == len(raw) - PART
    with ThreadPoolExecutor(max_workers=2) as workers:
        sent = list(
            workers.map(
                lambda client: part(client, url, 1, raw[:PART]), [second, owner]
            )
        )
    assert all(r.is_success and r.json()["received_bytes"] == len(raw) for r in sent)
    assert part(second, url, 1, b"x" * PART).status_code == 409
    assert owner.get(org + "/documents").json()["total"] == 0
    assert owner.get(org + "/folders").json()["total"] == 0
    complete = second.put(url + "/complete").raise_for_status().json()
    assert complete["verified"] and not complete["missing"]
    assert owner.put(url + "/complete").json() == complete
    assert part(owner, url, 2, raw[PART:]).json() == complete
    assert owner.get(batch).json()["items"][0]["state"] == "staged"
    assert owner.get(org + "/documents").json()["total"] == 0
    with ThreadPoolExecutor(max_workers=2) as workers:
        results = list(
            workers.map(
                lambda client: client.put(item, json={}).raise_for_status().json(),
                [owner, second],
            )
        )
    assert (
        results[0]["document_id"] == results[1]["document_id"]
        and results[0]["version"] == 1
    )
    assert owner.get(url).status_code == 404
    assert owner.get(org + "/import-limits").json()["staged_bytes"] == 0
    drain()
    assert owner.get(batch + "/items").json()["outcome"] == "published"
    doc = org + "/documents/" + results[0]["document_id"]
    assert len(owner.get(doc + "/versions").json()) == 1
    assert owner.get(doc + "/versions/1/file").content == b"Atlas P1 : 15 minutes"
    assert owner.get(doc + "/versions/1/file?original=true").content == raw
    assert owner.delete(doc).is_success
    ingestion.purge()
    assert not path.exists()


def test_limits_corruption_cancel_and_expiry(operator: TestClient) -> None:
    owner, org = organization(operator)
    raw = b"safe"
    batch = manifest(owner, org, raw)
    url = transfer(owner, org, batch)
    slot = url + "/parts/1"
    assert owner.put(slot, json={"data": "safe"}).status_code == 422
    assert part(owner, url, 0, raw).status_code == 422
    assert part(owner, url, 2, raw).status_code == 422
    assert part(owner, url, 1, b"x" * (PART + 1)).status_code == 413
    assert part(owner, url, 1, raw, "0" * 64).status_code == 422
    assert part(owner, url, 1, b"bad").status_code == 422
    assert part(owner, url, 1, raw, "invalid").status_code == 422
    assert owner.get(url).json()["received_bytes"] == 0
    assert part(owner, url, 1, b"risk").is_success
    assert owner.put(url + "/complete").json() == {"code": "checksum_mismatch"}
    assert owner.put(batch + "/items/1", json={}).status_code == 409
    path = location(url)
    assert owner.delete(url).is_success
    ingestion.purge()
    assert not path.exists() and owner.get(url).status_code == 404
    assert owner.get(org + "/import-limits").json()["used_bytes"] == 0
    url = transfer(owner, org, batch)
    assert part(owner, url, 1, raw).is_success
    path = location(url)
    assert owner.put(url + "/complete").is_success
    path.write_bytes(b"evil")
    assert owner.put(batch + "/items/1", json={}).json() == {"code": "integrity_failed"}
    assert owner.get(org + "/documents").json()["total"] == 0
    assert owner.post(batch + "/cancel").is_success
    assert owner.get(url).status_code == 404
    ingestion.purge()
    assert not path.exists()
    batch = manifest(owner, org, raw)
    url = transfer(owner, org, batch)
    assert part(owner, url, 1, raw).is_success
    path = location(url)
    with engine.begin() as conn:
        conn.execute(
            text(
                "UPDATE import_batches SET created=now()-interval '25 hours' WHERE id=:id"
            ),
            {"id": batch.split("/")[-1]},
        )
    assert owner.get(url).status_code == owner.put(url + "/complete").status_code == 404
    assert owner.get(batch).json()["items"][0]["state"] == "skipped"
    assert part(owner, url, 1, raw).status_code == 404
    ingestion.purge()
    assert owner.get(org + "/import-limits").json()["used_bytes"] == 0
    assert not path.exists()


def test_cross_account_scope_and_signature(operator: TestClient) -> None:
    owner, org = organization(operator)
    foreign, other = organization(operator)
    author = add(owner, org)
    root = create(owner, org, "branches", "Platform")
    team = create(owner, org, "teams", "API", root)
    assign(owner, org, author, [team])
    assign(owner, org, owner, [team], role="owner")
    raw = b"%PDF-wrong"
    batch = manifest(author, org, raw, team_id=team)
    url = transfer(author, org, batch)

    def denied(client: TestClient, link: str) -> None:
        for response in [
            client.get(link),
            part(client, link, 1, raw),
            client.put(link + "/complete"),
            client.delete(link),
        ]:
            assert response.status_code == 404 and response.json() == {
                "code": "not_found"
            }

    denied(owner, url)
    denied(foreign, url.replace(org, other))
    assert owner.put(batch + "/items/1/upload").status_code == 404
    assert author.get(org + "/uploads/" + str(uuid4())).status_code == 404
    assert part(author, url, 1, raw).is_success
    path = location(url)
    assign(owner, org, author, [])
    denied(author, url)
    assign(owner, org, author, [team])
    assert author.put(url + "/complete").json() == {"code": "invalid_file"}
    assert author.get(org + "/documents").json()["total"] == 0
    assert author.get(url).status_code == 404
    assert author.get(batch).json()["items"][0]["state"] == "rejected"
    assert owner.get(org + "/import-limits").json()["staged_bytes"] == 0
    assert author.delete(batch).is_success
    ingestion.purge()

    assert not path.exists()


def test_reservations_checked_again_before_confirmation(operator: TestClient) -> None:
    owner, org = organization(operator)
    limits = org + "/import-limits"
    raw = b"<!--" + b" " * PART + b"--><p>Atlas</p>"
    batch = manifest(owner, org, raw, "Atlas.html")
    item = batch + "/items/1"
    assert owner.put(limits, json={"storage_mib": 1}).is_success
    assert owner.put(item + "/upload").json() == {"code": "storage_limit"}
    assert owner.put(limits, json={"storage_mib": 2}).is_success
    url = transfer(owner, org, batch)
    path = location(url)
    assert part(owner, url, 1, raw[:PART]).is_success
    assert part(owner, url, 2, raw[PART:]).is_success
    assert owner.put(url + "/complete").is_success
    for limit, error in [
        ("storage_mib", "storage_limit"),
        ("file_mib", "file_limit"),
        ("batch_mib", "import_limit"),
    ]:
        assert owner.put(limits, json={limit: 1}).is_success
        assert owner.put(item, json={}).json() == {"code": error}
        assert owner.get(url).json()["verified"]
        assert owner.get(limits).json()["used_bytes"] == len(raw)
        assert owner.get(org + "/documents").json()["total"] == 0
    assert owner.put(item, json={"action": "skip"}).json()["state"] == "skipped"
    assert owner.get(url).status_code == 404
    assert owner.get(limits).json()["used_bytes"] == 0
    ingestion.purge()
    assert not path.exists()


def test_invalid_signature_isolated_from_valid_neighbor(operator: TestClient) -> None:
    owner, org = organization(operator)
    bad = b"not a PDF"
    good = b"Support Monday"
    plan = request({"bad.pdf": bad, "good.txt": good})
    batch = org + "/imports/" + owner.post(org + "/imports", json=plan).json()["id"]
    url = transfer(owner, org, batch)
    assert part(owner, url, 1, bad).is_success
    assert owner.put(url + "/complete").status_code == 422
    assert owner.get(url).status_code == 404
    item = batch + "/items/2"
    second = org + "/uploads/" + owner.put(item + "/upload").json()["id"]
    assert part(owner, second, 1, good).is_success
    assert owner.put(second + "/complete").is_success
    assert owner.put(item, json={}).json()["state"] == "pending"
    drain()
    report = owner.get(batch + "/report.json").json()
    assert report["outcome"] == "with_errors"
    assert [(i["state"], i["error"]) for i in report["items"]] == [
        ("rejected", "invalid_file"),
        ("ready", None),
    ]
    assert owner.get(org + "/documents").json()["total"] == 1
