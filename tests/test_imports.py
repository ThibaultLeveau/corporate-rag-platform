"""Import receipts, real ZIP streams, scope boundaries and atomic quotas."""

import base64
import hashlib
import io
import stat
import zipfile
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from service import embeddings, ingestion
from service.db import engine
from tests import fixtures
from tests.corpus import scan
from tests.test_access import add, create, organization
from tests.test_folders import folder
from tests.test_knowledge import assign, drain, file, publish


@pytest.fixture(autouse=True)
def deterministic(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(embeddings, "remote", fixtures.vectors)


def entry(path: str, data: bytes) -> dict[str, object]:
    return {"path": path, "size": len(data), "sha256": hashlib.sha256(data).hexdigest()}


def request(files: dict[str, bytes], **scope: str) -> dict[str, object]:
    return {
        "request_id": str(uuid4()),
        "files": [entry(n, d) for n, d in files.items()],
        **scope,
    }


def encoded(data: bytes) -> str:
    return base64.b64encode(data).decode()


def archive(files: dict[str, bytes], link: bool = False) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as z:
        for path, data in files.items():
            if link:
                info = zipfile.ZipInfo(path)
                info.external_attr = (stat.S_IFLNK | 0o777) << 16
                z.writestr(info, data)
            else:
                z.writestr(path, data)
    return buf.getvalue()


def zipped(raw: bytes, **scope: str) -> dict[str, str]:
    return {
        "request_id": str(uuid4()),
        "sha256": hashlib.sha256(raw).hexdigest(),
        "content": encoded(raw),
        **scope,
    }


def test_directory_resume_and_receipts(operator: TestClient) -> None:
    owner, org = organization(operator)
    root = folder(owner, org, "Atlas")
    path = org + "/imports"
    raw = b"REF-A150 P1 escalade : 15 minutes."
    other = b"Handbook"
    plan = request(
        {
            "Equipe/2026/Procédures.md": raw,
            "Equipe/Atlas.txt": other,
            "out.exe": b"ABC",
            "wrong.pdf": b"abc",
        },
        folder_id=root,
    )
    result = owner.post(path, json=plan)
    assert result.status_code == 201, result.text
    data = result.json()
    batch = path + "/" + data["id"]
    assert data["remaining"] == 3 and data["failed"] == 1
    assert data["items"][2]["error"] == "unsupported_format"
    assert owner.get(path).json()["items"][0]["total"] == 4
    assert owner.post(path, json=plan).json() == data
    assert (
        owner.post(
            path, json={**plan, "files": [entry("different.txt", raw)]}
        ).status_code
        == 409
    )
    assert owner.get(org + "/folders").json()["total"] == 1
    first = batch + "/items/1"
    assert owner.put(first, json={"content": encoded(other)}).json() == {
        "code": "checksum_mismatch"
    }
    assert owner.get(batch).json() == data
    with ThreadPoolExecutor(max_workers=2) as pool:
        sent = list(
            pool.map(
                lambda _: owner.put(first, json={"content": encoded(raw)}), range(2)
            )
        )
    assert sent[0].is_success, sent[0].text
    assert sent[0].json() == sent[1].json()
    doc = sent[0].json()["document_id"]
    assert owner.get(org + "/documents").json()["total"] == 1
    assert owner.get(batch).json()["remaining"] == 2
    assert owner.put(batch + "/items/2", json={"content": encoded(other)}).is_success
    assert (
        owner.put(batch + "/items/4", json={"content": encoded(b"abc")}).json()["state"]
        == "rejected"
    )
    assert owner.get(org + "/folders").json()["total"] == 3
    drain()
    assert (
        owner.get(path, params={"status": "attention"}).json()["items"][0]["ready"] == 2
    )
    assert not owner.get(path, params={"status": "processing"}).json()["items"]
    assert owner.get(batch).json()["remaining"] == 0
    query = owner.post(
        org + "/search",
        json={"question": "REF-A150", "folder_id": root, "include_subfolders": True},
    )
    assert query.json()[0]["document_id"] == doc
    assert owner.delete(batch).is_success
    assert owner.get(batch).status_code == 404
    assert owner.get(org + "/documents/" + doc).is_success


def test_zip_and_cleanup(operator: TestClient) -> None:
    owner, org = organization(operator)
    path = org + "/imports"
    raw = b"A plan"
    data = zipped(
        archive(
            {
                "Équipe/": b"",
                "Équipe/Rôle.txt": raw,
                "Équipe/Suite.txt": b"Next",
                "empty.txt": b"",
            }
        )
    )
    result = owner.post(path + "/zip", json=data)
    assert result.status_code == 201, result.text
    ident = result.json()["id"]
    batch = path + "/" + ident
    assert [i["state"] for i in result.json()["items"]] == [
        "staged",
        "staged",
        "rejected",
    ]
    assert owner.post(path + "/zip", json=data).json() == result.json()
    limits = org + "/import-limits"
    assert owner.get(limits).json()["staged_bytes"] == len(raw) + 4
    first = owner.put(batch + "/items/1", json={})
    assert first.is_success, first.text
    drain()
    assert owner.get(limits).json()["staged_bytes"] == 4
    canceled = owner.post(batch + "/cancel")
    assert canceled.json()["skipped"] == 1
    assert owner.get(limits).json()["used_bytes"] == len(raw)
    assert owner.put(batch + "/items/2", json={}).json()["state"] == "skipped"
    assert owner.get(org + "/folders").json()["items"][0]["name"] == "Équipe"
    file_url = org + "/documents/" + first.json()["document_id"] + "/versions/1/file"
    assert owner.get(file_url).content == raw
    second = owner.post(
        path + "/zip", json=zipped(archive({"another.txt": b"test"}))
    ).json()["id"]
    with engine.begin() as conn:
        conn.execute(
            text(
                "UPDATE import_batches SET created=now()-interval '25 hours' WHERE id=:id"
            ),
            {"id": second},
        )
        conn.execute(
            text(
                "UPDATE import_batches SET created=now()-interval '31 days' WHERE id=:id"
            ),
            {"id": ident},
        )
    ingestion.purge()
    assert owner.get(batch).status_code == 404
    assert owner.get(path + "/" + second).json()["skipped"] == 1
    assert not owner.get(limits).json()["staged_bytes"]
    assert owner.get(file_url).content == raw


@pytest.mark.parametrize(
    "name",
    [
        "/etc/passwd",
        "C:/tmp/file",
        "../oops.txt",
        "reports/../outside.txt",
        "bad\\name.txt",
        "a//b.txt",
        "a/./b.txt",
        "/dir/file",
        "bad\u202ename.md",
        "trailing./test.md",
    ],
)
def test_unsafe_paths(operator: TestClient, name: str) -> None:
    owner, org = organization(operator)
    path = org + "/imports"
    files = {name: b"unsafe"}
    assert owner.post(path, json=request(files)).status_code == 422
    assert owner.post(path + "/zip", json=zipped(archive(files))).status_code == 422
    assert not owner.get(path).json()["items"]


def test_bad_archives_and_integrity(operator: TestClient) -> None:
    owner, org = organization(operator)
    path = org + "/imports"
    safe = archive({"content.txt": b"valid"})
    changed = bytearray(safe)
    changed[42] ^= 1
    encrypted = bytearray(safe)
    encrypted[encrypted.index(b"PK\x01\x02") + 8] |= 1
    for data in (
        b"not a zip",
        bytes(changed),
        bytes(encrypted),
        archive({"link.txt": b"/outside"}, True),
        archive({"a.txt": b"a" * 150000}),
    ):
        assert owner.post(path + "/zip", json=zipped(data)).status_code == 422
    assert (
        owner.post(path + "/zip", json={**zipped(safe), "sha256": "0" * 64}).json()[
            "code"
        ]
        == "checksum_mismatch"
    )
    assert owner.post(path + "/zip", json=zipped(safe)).status_code == 429
    for files in (
        {"a.txt": b"x", "A.txt": b"z"},
        {"e\u0301.txt": b"x", "é.txt": b"z"},
        {"a.txt": b"x", "a.txt/b.txt": b"z"},
    ):
        assert owner.post(path, json=request(files)).json()["code"] == "path_conflict"
    assert not owner.get(path).json()["total"]


def test_collision_and_version_guards(operator: TestClient) -> None:
    owner, org = organization(operator)
    source = b"Version 1"
    original = publish(owner, org, "Atlas", source)
    drain()
    path = org + "/imports"
    plan = request(
        {"Original.txt": source, "Atlas.txt": b"Version 2", "Copy.txt": b"Version 2"}
    )
    batch = owner.post(path, json=plan).json()
    assert [i["collision"] for i in batch["items"]] == ["duplicate", "title", "batch"]
    assert batch["items"][1]["replaceable"]
    base = path + "/" + batch["id"] + "/items/"
    assert owner.put(base + "1", json={"content": encoded(source)}).json() == {
        "code": "import_changed"
    }
    assert owner.put(base + "1", json={"action": "skip"}).json()["state"] == "skipped"
    assert (
        owner.put(base + "1", json={"content": encoded(source)}).json()["state"]
        == "skipped"
    )
    doc = org + "/documents/" + original
    assert owner.post(doc + "/versions", json=file(b"Intermediate")).is_success
    drain()
    replacement = {
        "action": "replace",
        "expected_document": original,
        "expected_latest": 1,
        "content": encoded(b"Version 2"),
    }
    assert owner.put(base + "2", json=replacement).status_code == 409
    replacement["expected_latest"] = 2
    assert (
        owner.put(
            base + "2", json={**replacement, "expected_document": str(uuid4())}
        ).status_code
        == 409
    )
    accepted = owner.put(base + "2", json=replacement)
    assert accepted.json()["version"] == 3
    assert owner.get(doc).json()["published"] == 2
    assert owner.put(base + "2", json=replacement).json() == accepted.json()
    copy = owner.put(
        base + "3", json={"content": encoded(b"Version 2"), "action": "copy"}
    ).json()
    assert copy["document_id"] != original
    drain()
    assert owner.get(doc).json()["published"] == 3
    assert owner.get(path).json()["total"] == 3
    again = owner.post(path, json=request({"Atlas.md": b"Other"})).json()
    res = owner.put(
        path + "/" + again["id"] + "/items/1",
        json={"action": "copy", "content": encoded(b"Other")},
    )
    assert (
        owner.get(org + "/documents/" + res.json()["document_id"]).json()["title"]
        == "Atlas (2)"
    )
    drain()


def test_personal_imports_and_audience_transfer(operator: TestClient) -> None:
    owner, org = organization(operator)
    other, outside = organization(operator, "Outside")
    root = create(owner, org, "branches", "Platform")
    api = create(owner, org, "teams", "API", root)
    peer = create(owner, org, "teams", "Peer", root)
    lea = add(owner, org)
    assign(owner, org, owner, [api, peer], role="owner", common=True)
    assign(owner, org, lea, [api])
    path = org + "/imports"
    secret = b"Outside"
    publish(owner, org, "Hidden", secret, team_id=peer)
    drain()
    raw = {"Hidden.txt": secret, "Second.txt": b"Second"}
    assert lea.post(path, json=request(raw, team_id=peer)).status_code == 404
    assert (
        lea.post(path + "/zip", json=zipped(archive(raw), team_id=peer)).status_code
        == 404
    )
    assert lea.post(path, json=request(raw)).status_code == 403
    plan = request(raw, team_id=api)
    data = lea.post(path, json=plan).json()
    assert not any(i["collision"] for i in data["items"])
    ident = data["id"]
    batch = path + "/" + ident
    assert owner.get(batch).status_code == 404
    assert owner.get(path).json()["total"] == 1
    assert other.get(outside + "/imports/" + ident).status_code == 404
    first = batch + "/items/1"
    assert owner.put(first, json={"action": "skip"}).status_code == 404
    doc = lea.put(first, json={"content": encoded(secret)}).json()["document_id"]
    drain()
    assign(owner, org, lea, [])
    assert lea.get(batch).status_code == 404
    assert not lea.get(path).json()["total"]
    assert (
        lea.put(batch + "/items/2", json={"content": encoded(b"Second")}).status_code
        == 404
    )
    assert lea.delete(batch).status_code == 404
    assign(owner, org, lea, [api])
    move = {
        "source": {"document_ids": [doc]},
        "destination": {"team_id": peer, "folder_id": None},
    }
    preview = owner.post(org + "/library/moves/preview", json=move).json()
    assert owner.post(
        org + "/library/moves", json={**move, "confirmation": preview["confirmation"]}
    ).is_success
    assert "Hidden" not in lea.get(batch).text
    assert "Hidden" not in lea.get(path).text
    assert lea.get(batch).json()["total"] == 1
    assert lea.put(first, json={"content": encoded(secret)}).status_code == 404
    assert lea.get(org + "/documents/" + doc).status_code == 404
    assert lea.post(batch + "/cancel").json()["skipped"] == 1
    assert lea.delete(batch).is_success


def test_quota_lock_and_limits(operator: TestClient) -> None:
    owner, org = organization(operator)
    admin = add(owner, org, "admin")
    other, outside = organization(operator, "Outside")
    path = org + "/imports"
    url = org + "/import-limits"
    policy = {"storage_mib": 1, "batch_files": 2, "batch_mib": 1, "file_mib": 1}
    assert admin.get(url).status_code == 403
    assert admin.put(url, json=policy).status_code == 403
    assert owner.put(url, json={**policy, "file_mib": 65}).status_code == 422
    assert owner.put(url, json=policy).json()["limits"] == policy
    assert other.get(outside + "/import-limits").json()["limits"] != policy
    page = admin.get(path).json()
    assert "storage_mib" not in page["limits"] and "used_bytes" not in page
    assert (
        owner.post(
            path, json=request({"one.txt": b"a", "two.txt": b"b", "three.txt": b"c"})
        ).status_code
        == 413
    )
    assert owner.post(
        org + "/documents", json={"title": "Huge", **file(b"a" * 1048577)}
    ).json() == {"code": "file_limit"}
    raw = b"x" * 560000
    assert (
        owner.post(path, json=request({"one.txt": raw, "two.txt": raw})).status_code
        == 413
    )
    batch = path + "/" + owner.post(path, json=request({"one.txt": raw})).json()["id"]
    with ThreadPoolExecutor(max_workers=2) as pool:
        a = pool.submit(owner.put, batch + "/items/1", json={"content": encoded(raw)})
        b = pool.submit(
            owner.post, org + "/documents", json={"title": "Direct", **file(raw)}
        )
        assert sorted([a.result().status_code, b.result().status_code]) in (
            [200, 409],
            [202, 409],
        )
    assert owner.get(url).json()["used_bytes"] == len(raw)
    docs = owner.get(org + "/documents").json()
    assert docs["total"] == 1
    doc = org + "/documents/" + docs["items"][0]["id"]
    assert owner.post(doc + "/versions", json=file(raw)).json() == {
        "code": "storage_limit"
    }
    assert owner.get(doc).json()["latest"]["number"] == 1
    assert owner.delete(doc).is_success
    assert owner.get(url).json()["used_bytes"] == 0


def test_zip_quota_corruption_and_retry(operator: TestClient) -> None:
    owner, org = organization(operator)
    path = org + "/imports"
    owner.put(org + "/capture", json={"enabled": False}).raise_for_status()
    plan = zipped(
        archive(
            {
                "private/unread.png": scan(),
                "private/ok.txt": b"Ready",
                "nested.zip": archive({"a.txt": b"a"}),
            }
        )
    )
    data = owner.post(path + "/zip", json=plan).json()
    assert data["items"][2]["state"] == "rejected"
    batch = path + "/" + data["id"]
    first = batch + "/items/1"
    assert owner.put(first, json={}).is_success
    assert owner.put(batch + "/items/2", json={}).is_success
    drain()
    summary = owner.get(batch).json()
    assert summary["ready"] == 1 and summary["failed"] == 2
    doc = summary["items"][0]["document_id"]
    assert summary["items"][0]["error"] == "ocr_disabled"
    assert summary["items"][0]["retryable"]
    owner.put(org + "/capture", json={"enabled": True}).raise_for_status()
    assert owner.put(first, json={"action": "retry"}).json()["state"] == "pending"
    assert owner.put(first, json={"action": "retry"}).json()["state"] == "pending"
    assert owner.get(batch).json()["items"][1]["state"] == "ready"
    assert owner.post(
        org + "/documents/" + doc + "/versions", json=file(b"New")
    ).is_success
    assert owner.put(first, json={"action": "retry"}).status_code == 409
    drain()
    assert owner.get(batch).json()["items"][0]["state"] == "superseded"
    staged = owner.post(
        path + "/zip", json=zipped(archive({"test.txt": b"Safe record"}))
    ).json()
    with engine.begin() as conn:
        conn.execute(
            text(
                "UPDATE import_items SET staged=convert_to('more bytes!','UTF8') WHERE batch_id=:id"
            ),
            {"id": staged["id"]},
        )
    assert owner.put(path + "/" + staged["id"] + "/items/1", json={}).json() == {
        "code": "checksum_mismatch"
    }
    assert owner.get(org + "/import-limits").json()["staged_bytes"] == 11


def test_full_manifest_and_retention_without_worker(operator: TestClient) -> None:
    owner, org = organization(operator)
    policy = {"batch_files": 500, "file_mib": 8, "batch_mib": 64, "storage_mib": 256}
    assert owner.put(org + "/import-limits", json=policy).is_success
    files = {f"Dossier {n % 10}/Note {n}.txt": f"item {n}".encode() for n in range(500)}
    plan = request(files)
    created = owner.post(org + "/imports", json=plan)
    assert created.status_code == 201
    receipt = created.json()
    assert len(receipt["items"]) == receipt["remaining"] == 500
    batch = org + "/imports/" + receipt["id"]
    result = owner.put(batch + "/items/500", json={"content": encoded(b"item 499")})
    assert result.json()["state"] == "pending"
    drain()
    assert owner.get(org + "/folders").json()["total"] == 1
    assert owner.get(batch).json()["ready"] == 1
    with engine.begin() as conn:
        conn.execute(
            text(
                "UPDATE import_batches SET created=now()-interval '25 hours' WHERE id=:id"
            ),
            {"id": receipt["id"]},
        )
    assert (
        owner.put(batch + "/items/1", json={"content": encoded(b"item 0")}).json()[
            "state"
        ]
        == "skipped"
    )
    assert owner.get(batch).json()["skipped"] == 499
    # Expiry is visible at once, but the worker releases at most 100
    # reservations per pass. Drain this backlog before testing later slots.
    for expected in [399, 299, 199, 99, 0]:
        ingestion.purge()
        with engine.begin() as conn:
            assert (
                conn.scalar(
                    text("""SELECT count(*) FROM import_items
                        WHERE batch_id=:batch AND state='waiting'"""),
                    {"batch": receipt["id"]},
                )
                == expected
            )
    assert owner.get(batch).json()["skipped"] == 499
    assert owner.get(org + "/documents").json()["total"] == 1
    assert (
        owner.get(org + "/imports", params={"offset": 1, "limit": 1}).json()["items"]
        == []
    )


def test_read_batch_requires_current_folder_and_editor(operator: TestClient) -> None:
    owner, org = organization(operator)
    root = create(owner, org, "branches", "Division")
    team = create(owner, org, "teams", "Alpha", root)
    assign(owner, org, owner, [team], role="owner", common=True)
    target = folder(owner, org, "Support", team_id=team)
    path = org + "/imports"
    data = zipped(
        archive({"private/Handbook.txt": b"Private handbook"}),
        team_id=team,
        folder_id=target,
    )
    batch = path + "/" + owner.post(path + "/zip", json=data).json()["id"]
    assert owner.get(batch).json()["items"][0]["state"] == "staged"
    assert owner.put(
        org + "/library/archive", json={"folder_id": target, "archived": True}
    ).is_success
    assert owner.get(batch).status_code == 404
    assert owner.get(path).json()["total"] == 0
    assert owner.put(batch + "/items/1", json={}).status_code == 404
    assert owner.put(
        org + "/library/archive", json={"folder_id": target, "archived": False}
    ).is_success
    move = {"source": {"folder_id": target}, "destination": {"folder_id": None}}
    preview = owner.post(org + "/library/moves/preview", json=move).json()
    assert owner.post(
        org + "/library/moves", json={**move, "confirmation": preview["confirmation"]}
    ).is_success
    assert owner.get(batch).status_code == 404
    assert owner.get(org + "/import-limits").json()["staged_bytes"] == 0
