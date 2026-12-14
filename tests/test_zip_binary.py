"""A private ZIP can be resumed on a second device, but never published as a file."""

import hashlib
import io
import zipfile
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import text

from service import embeddings, ingestion
from service.db import engine
from tests import fixtures
from tests.test_access import add, create, organization, pwd, signed
from tests.test_import_preview import key
from tests.test_imports import archive, entry, request, zipped
from tests.test_knowledge import assign, drain
from tests.test_upload_parts import PART, location, part, transfer


@pytest.fixture(autouse=True)
def deterministic(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(embeddings, "remote", fixtures.vectors)


def packed(files: dict[str, bytes]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as bundle:
        for path, raw in files.items():
            bundle.writestr(path, raw)
    return buf.getvalue()


def prepare_archive(
    owner: TestClient, org: str, raw: bytes, name: str = "Départ.zip", **dest: str
) -> str:
    response = owner.post(
        org + "/imports/archives",
        json={"archive": entry(name, raw), **dest},
        headers=key(),
    )
    assert response.status_code == 201, response.text
    result = response.json()
    assert result["total"] == 1 and not result["appendable"] and not result["expanded"]
    assert isinstance(result["id"], str)
    return org + "/imports/" + result["id"]


def stage(owner: TestClient, org: str, batch: str, raw: bytes) -> str:
    url = transfer(owner, org, batch)
    for n, start in enumerate(range(0, len(raw), PART), 1):
        part(owner, url, n, raw[start : start + PART]).raise_for_status()
    completed = owner.put(url + "/complete").raise_for_status().json()
    assert completed["verified"] and owner.put(url + "/complete").json() == completed
    return url


def test_binary_archive_resume_integrity_preview_and_source(
    operator: TestClient,
) -> None:
    owner, org = organization(operator)
    raw = packed(
        {
            "Équipe/Délai.txt": b"RELAY17 Escalation within seventeen minutes.",
            "Autre/Délai.txt": b"Other team rules",
            ".DS_Store": b"x" * PART,
            "Wrong.pdf": b"not a PDF",
            "nested.zip": archive({"Inner.txt": b"hidden"}),
        }
    )
    batch = prepare_archive(owner, org, raw)
    url = transfer(owner, org, batch)
    path = location(url)
    assert part(owner, url, 2, raw[PART:]).is_success
    assert owner.put(batch + "/expand").status_code == 409
    assert owner.put(url + "/complete").status_code == 409
    second = signed(
        "/session", email=owner.get("/api/v1/session").json()["email"], password=pwd
    )
    assert second.get(url).json()["missing"] == [1]
    assert part(second, url, 1, raw[:PART], "0" * 64).status_code == 422
    assert part(second, url, 1, raw[:PART]).is_success
    complete = second.put(url + "/complete").raise_for_status().json()
    assert complete["verified"] and owner.put(url + "/complete").json() == complete
    choices = {"decisions": [{"position": 1, "action": "publish"}]}
    assert owner.post(batch + "/preview", json=choices).status_code == 409
    assert owner.put(batch + "/items/1", json={}).status_code == 409
    with (
        patch("service.generation.request_provider") as model,
        patch("service.embeddings.remote") as embed,
    ):
        with ThreadPoolExecutor(2) as pool:
            replies = list(
                pool.map(
                    lambda client: (
                        client.put(batch + "/expand").raise_for_status().json()
                    ),
                    [owner, second],
                )
            )
        expanded = replies[0]
        assert (
            expanded == replies[1]
            and expanded["expanded"]
            and expanded["archive_format"] == "zip"
        )
        entries = expanded["items"]
        assert [x["state"] for x in entries] == [
            "staged",
            "staged",
            "skipped",
            "rejected",
            "rejected",
        ]
        assert entries[2]["excluded"] and entries[3]["error"] == "invalid_file"
        assert entries[4]["error"] == "unsupported_format"
        assert entries[0]["path"] == "Équipe/Délai.txt" and not entries[1]["collision"]
        assert owner.get(url).status_code == 404
        assert owner.get(org + "/import-limits").json()["staged_bytes"] == sum(
            x["size"] for x in entries[:2]
        )
        for item in entries[:2]:
            child = org + "/uploads/" + item["upload_id"]
            assert owner.get(child).json()["verified"]
            assert owner.delete(child).status_code == 409
            data = location(child).read_bytes()
            assert hashlib.sha256(data).hexdigest() == item["sha256"]
            assert item["received_bytes"] == len(data)
        # A previous batch may fill a complete purge page. The receipt must
        # be gone immediately and the opaque key queued before any worker runs.
        with engine.begin() as conn:
            assert conn.scalar(
                text("SELECT available<=now() FROM file_purges WHERE storage=:id"),
                {"id": path.name},
            )
            conn.execute(
                text("""INSERT INTO file_purges(storage,available)
                        SELECT gen_random_uuid(),now()-interval '1 hour' FROM generate_series(1,50)""")
            )
            waiting = conn.execute(
                text("SELECT count(*) FROM file_purges")
            ).scalar_one()
        assert ingestion.purge() and path.exists()
        for _ in range((waiting + 49) // 50):
            if not ingestion.purge():
                break
        assert not path.exists()
        with engine.begin() as conn:
            assert not conn.scalar(
                text("SELECT count(*) FROM file_purges WHERE storage=:id"),
                {"id": path.name},
            )
        assert (
            owner.get(org + "/folders").json()["total"]
            == owner.get(org + "/documents").json()["total"]
            == 0
        )
        choices["decisions"].append({"position": 2, "action": "publish"})
        plan = second.post(batch + "/preview", json=choices).raise_for_status().json()
        assert plan["created"] == 2 and plan["rejected"] == 2
        model.assert_not_called()
        embed.assert_not_called()
    accepted = owner.post(
        batch + "/commit",
        json={**choices, "confirmation": plan["confirmation"]},
        headers=key(),
    )
    assert accepted.status_code == 202 and accepted.headers["location"] == batch
    drain()
    ready = owner.get(batch).json()
    assert ready["ready"] == 2 and ready["status"] == "attention"
    hits = (
        owner.post(org + "/search", json={"question": "RELAY17 Escalation"})
        .raise_for_status()
        .json()
    )
    assert hits[0]["document_id"] == ready["items"][0]["document_id"]
    assert (
        "seventeen minutes"
        in owner.get(org + "/citations/" + hits[0]["id"]).raise_for_status().text
    )
    assert owner.put(batch + "/expand").json() == ready


def test_idempotency_is_specific_to_binary_archives(operator: TestClient) -> None:
    owner, org = organization(operator)
    raw = archive({"a.txt": b"ABC"})
    data = {"archive": entry("Archive.ZIP", raw)}
    path = org + "/imports/archives"
    headers = key()
    assert owner.post(path, json=data).status_code == 422
    first = owner.post(path, json=data, headers=headers).raise_for_status().json()
    assert owner.post(path, json=data, headers=headers).json() == first
    assert (
        owner.post(
            path, json={"archive": entry("Other.zip", raw)}, headers=headers
        ).status_code
        == 409
    )
    body = request({"a.txt": b"ABC"})
    legacy = zipped(raw)
    body["request_id"] = legacy["request_id"] = headers["Idempotency-Key"]
    for suffix, payload in [("", body), ("/zip", legacy)]:
        assert (
            owner.post(org + "/imports" + suffix, json=payload, headers=headers)
            .raise_for_status()
            .json()["id"]
            != first["id"]
        )
    for name in (
        "bad.exe",
        "/etc/test.zip",
        "A/B.zip",
        ".hidden.zip",
        "~/../a.zip",
        "bad.txt",
    ):
        assert (
            owner.post(
                path, json={"archive": entry(name, raw)}, headers=key()
            ).status_code
            == 422
        )
    assert (
        owner.post(
            path, json={"archive": entry("A.zip", b"")}, headers=key()
        ).status_code
        == 422
    )


@pytest.mark.parametrize(
    ("raw", "error"),
    [
        (archive({"../bad.txt": b"A"}), "invalid_file"),
        (archive({"team\\work.txt": b"A"}), "invalid_file"),
        (archive({"go.txt": b"A"}, link=True), "invalid_file"),
        (archive({"é/A.txt": b"A", "e\u0301/a.txt": b"B"}), "path_conflict"),
        (archive({"A.txt": b"A", "A.txt/B.txt": b"B"}), "path_conflict"),
        (archive({"A.txt": b"A" * 200000}), "parser_limit"),
        (archive({"A.txt": b"A"})[:31], "invalid_file"),
    ],
    # The ZIP timestamp changes between collection and execution on separate
    # runners. Case identities must describe the scenario, never the bytes.
    ids=[
        "parent-path",
        "backslash",
        "symlink",
        "unicode-collision",
        "file-as-directory",
        "compression-ratio",
        "truncated-header",
    ],
)
def test_unsafe_container_never_writes_derived_files(
    operator: TestClient, raw: bytes, error: str
) -> None:
    owner, org = organization(operator)
    batch = prepare_archive(owner, org, raw)
    upload = stage(owner, org, batch, raw)
    path = location(upload)
    result = owner.put(batch + "/expand").raise_for_status().json()
    assert result["failed"] == 1 and result["items"][0]["error"] == error
    assert not result["remaining"] and not result["expanded"]
    assert owner.put(batch + "/expand").json() == result
    assert owner.get(org + "/import-limits").json()["used_bytes"] == 0
    ingestion.purge()
    assert not path.exists()


def test_entry_corruption_and_large_members_remain_independent(
    operator: TestClient,
) -> None:
    owner, org = organization(operator)
    stream = io.BytesIO()
    Image.new("RGB", (1800, 1750), "white").save(stream, "PNG", compress_level=0)
    big = stream.getvalue()
    assert len(big) > 8 * PART
    raw = packed({"bad.txt": b"bad checksum", "OK.png": big}).replace(
        b"bad checksum", b"bad checksun"
    )
    assert (
        owner.post(
            org + "/imports/archives",
            json={"archive": entry("A.zip", raw)},
            headers=key(),
        ).status_code
        == 413
    )
    limits = org + "/import-limits"
    assert owner.put(limits, json={"file_mib": 12}).is_success
    batch = prepare_archive(owner, org, raw)
    url = stage(owner, org, batch, raw)
    assert owner.put(limits, json={"file_mib": 2}).is_success
    assert owner.put(batch + "/expand").status_code == 413
    assert owner.get(url).json()["verified"]
    assert owner.put(limits, json={"file_mib": 12}).is_success
    bad, good = owner.put(batch + "/expand").raise_for_status().json()["items"]
    assert bad["error"] == "invalid_file" and bad["upload_id"] is None
    assert good["state"] == "staged" and good["received_bytes"] == len(big)
    target = location(org + "/uploads/" + good["upload_id"])
    assert target.read_bytes() == big and target.stat().st_mode & 0o077 == 0
    with engine.begin() as conn:
        assert conn.scalar(
            text(
                "SELECT staged IS NULL FROM import_items WHERE batch_id=:id AND position=2"
            ),
            {"id": batch.split("/")[-1]},
        )
    assert owner.post(batch + "/cancel").is_success
    ingestion.purge()
    assert not target.exists() and owner.get(limits).json()["used_bytes"] == 0


def test_author_loses_access_before_expansion(operator: TestClient) -> None:
    owner, org = organization(operator)
    foreign, other = organization(operator)
    author = add(owner, org)
    root = create(owner, org, "branches", "Platform")
    team = create(owner, org, "teams", "API", root)
    assign(owner, org, author, [team])
    assign(owner, org, owner, [team], role="owner")
    raw = archive({"Sub/Équipe.txt": b"Important"})
    batch = prepare_archive(author, org, raw, team_id=team)
    url = stage(author, org, batch, raw)
    location_before = location(url)
    assign(owner, org, author, [])
    for user, link in [
        (author, batch),
        (owner, batch),
        (foreign, batch.replace(org, other)),
    ]:
        assert user.put(link + "/expand").json() == {"code": "not_found"}
    assert author.get(url).status_code == 404
    with engine.begin() as conn:
        conn.execute(
            text(
                "UPDATE import_batches SET created=now()-interval '25 hours' WHERE id=:id"
            ),
            {"id": batch.split("/")[-1]},
        )
    assign(owner, org, author, [team])
    assert author.put(batch + "/expand").status_code == 409
    ingestion.purge()
    assert (
        not location_before.exists()
        and owner.get(org + "/import-limits").json()["used_bytes"] == 0
    )


def test_rollback_leaves_only_reclaimable_private_keys(operator: TestClient) -> None:
    owner, org = organization(operator)
    raw = archive({"a.txt": b"RELAY17", "b.txt": b"Second"})
    batch = prepare_archive(owner, org, raw)
    url = stage(owner, org, batch, raw)
    original = location(url)
    with patch(
        "service.archive_transfers.originals.sync_directory", side_effect=OSError
    ):
        assert owner.put(batch + "/expand").status_code == 503
    assert owner.get(url).json()["verified"]
    assert owner.get(batch).json()["remaining"] == 1
    assert owner.get(org + "/import-limits").json()["staged_bytes"] == len(raw)
    with engine.begin() as conn:
        queued = [
            original.parent / str(k)
            for k in conn.scalars(text("SELECT storage FROM file_purges"))
        ]
        conn.execute(text("UPDATE file_purges SET available=now()"))
    assert original not in queued
    pending = [
        p for p in queued if p.is_file() and p.read_bytes() in (b"RELAY17", b"Second")
    ]
    assert len(pending) == 2
    while ingestion.purge():
        pass
    assert not any(p.exists() for p in pending) and original.is_file()
    assert owner.put(batch + "/expand").raise_for_status().json()["expanded"]
    assert owner.post(batch + "/cancel").is_success
    ingestion.purge()


def test_expanded_bytes_and_count_are_reserved_before_install(
    operator: TestClient,
) -> None:
    owner, org = organization(operator)
    data = b"quartz" * 1000
    # Compressible but below the expansion-ratio cap. Two 600 KiB entries.
    import random

    unit = random.Random(44).randbytes(8192)
    raw = archive(
        {
            "a.txt": data + b"".join(unit.hex().encode() for _ in range(38)),
            "b.txt": data + b"".join(unit.hex().encode() for _ in range(38)),
        }
    )
    assert len(raw) < PART
    batch = prepare_archive(owner, org, raw)
    url = stage(owner, org, batch, raw)
    limits = org + "/import-limits"
    for policy, code in [
        ({"batch_files": 1}, "import_limit"),
        ({"batch_mib": 1}, "import_limit"),
        ({"storage_mib": 1}, "storage_limit"),
    ]:
        owner.put(limits, json=policy).raise_for_status()
        assert owner.put(batch + "/expand").json() == {"code": code}
        assert owner.get(limits).json()["used_bytes"] == len(raw)
        assert owner.get(url).json()["verified"]
    owner.put(limits, json={"storage_mib": 2}).raise_for_status()
    assert owner.put(batch + "/expand").raise_for_status().json()["remaining"] == 2
    assert owner.post(batch + "/cancel").is_success


def test_encrypted_or_wrong_signature_is_never_an_empty_success(
    operator: TestClient,
) -> None:
    owner, org = organization(operator)
    raw = bytearray(archive({"secret.txt": b"example text"}))
    raw[6] |= 1
    raw[raw.index(b"PK\x01\x02") + 8] |= 1
    batch = prepare_archive(owner, org, bytes(raw))
    stage(owner, org, batch, bytes(raw))
    assert owner.put(batch + "/expand").json()["items"][0]["error"] == "encrypted"
    fake = b"not an archive"
    batch = prepare_archive(owner, org, fake)
    url = transfer(owner, org, batch)
    part(owner, url, 1, fake).raise_for_status()
    assert owner.put(url + "/complete").json() == {"code": "invalid_file"}
    assert owner.get(batch).json()["failed"] == 1
