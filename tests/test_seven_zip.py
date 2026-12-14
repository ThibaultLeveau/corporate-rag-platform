"""7-Zip paths, integrity, authorization and independent publication."""

import hashlib
import struct
import zlib
from pathlib import Path
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from service import embeddings
from tests import fixtures
from tests.test_access import add, create, organization
from tests.test_import_preview import key
from tests.test_imports import entry
from tests.test_knowledge import assign, drain
from tests.test_upload_parts import part, transfer
from tests.test_zip_binary import prepare_archive, stage

DATA = Path(__file__).with_name("data")
STORED = (DATA / "stored.7z").read_bytes()
TARGET = b"INC-7621. P1 response delay: 17 minutes."


def test_solid_archive_with_mixed_outcomes(
    operator: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(embeddings, "remote", fixtures.vectors)
    owner, org = organization(operator)
    author = add(owner, org)
    root = create(owner, org, "branches", "Services")
    team = create(owner, org, "teams", "Atlas", root)
    sibling = create(owner, org, "teams", "Elsewhere", root)
    assign(owner, org, author, [team])
    assign(owner, org, owner, [sibling], role="owner")
    raw = (DATA / "support.7z").read_bytes()
    with (
        patch("service.generation.request_provider") as model,
        patch("service.embeddings.remote") as embed,
    ):
        batch = prepare_archive(author, org, raw, "Atlas.7Z", team_id=team)
        stage(author, org, batch, raw)
        assert owner.put(batch + "/expand").status_code == 404
        result = author.put(batch + "/expand").raise_for_status().json()
        assert result["expanded"] and result["archive_format"] == "7z"
        assert author.put(batch + "/expand").json() == result
        rows = {item["path"]: item for item in result["items"]}
        assert {k: v["state"] for k, v in rows.items()} == {
            ".temporary": "skipped",
            "Équipe/Note.pdf": "rejected",
            "Copies/Échéances.txt": "staged",
            "Équipe/Échéances.txt": "staged",
        }
        assert rows["Équipe/Note.pdf"]["error"] == "invalid_file"
        item = rows["Équipe/Échéances.txt"]
        assert (
            not item["collision"]
            and item["sha256"] == hashlib.sha256(TARGET).hexdigest()
        )
        choices = {"decisions": [{"position": item["position"], "action": "publish"}]}
        plan = author.post(batch + "/preview", json=choices).raise_for_status().json()
        assert plan["created"] == 1 and plan["size"] == len(TARGET)
        assert author.get(org + "/documents").json()["total"] == 0
        model.assert_not_called()
        embed.assert_not_called()
    accepted = author.post(
        batch + "/commit",
        headers=key(),
        json={**choices, "confirmation": plan["confirmation"]},
    )
    assert accepted.status_code == 202
    drain()
    query = {"team_id": team, "question": "INC-7621. P1 response delay?"}
    hit = author.post(org + "/search", json=query).raise_for_status().json()[0]
    assert hit["body"] == TARGET.decode()
    original = (
        org + "/documents/" + hit["document_id"] + "/versions/1/file?original=true"
    )
    proof = org + "/citations/" + hit["id"]
    assert author.get(proof).json()["location"]["lines"]["start"] == 1
    assert author.get(original).raise_for_status().content == TARGET
    assert owner.get(proof).status_code == owner.get(original).status_code == 404
    assign(owner, org, author, [])
    for reply in [
        author.get(proof),
        author.get(original),
        author.get(batch),
        author.put(batch + "/expand"),
        author.post(org + "/search", json=query),
    ]:
        assert reply.status_code == 404


def test_bad_entry_crc_does_not_invalidate_independent_stream(
    operator: TestClient,
) -> None:
    raw = STORED.replace(b"First example.", b"Wrong example.")
    assert raw != STORED
    owner, org = organization(operator)
    batch = prepare_archive(owner, org, raw, "Changed.7z")
    stage(owner, org, batch, raw)
    first, second = owner.put(batch + "/expand").raise_for_status().json()["items"]
    assert (
        first["path"] == "alpha.txt"
        and first["error"] == "invalid_file"
        and first["upload_id"] is None
    )
    assert (
        second["state"] == "staged"
        and second["sha256"] == hashlib.sha256(b"Second example.").hexdigest()
    )
    assert owner.get(org + "/import-limits").json()["used_bytes"] == len(
        b"Second example."
    )


def renamed(name: str) -> bytes:
    # Preserve the frame and both checksums of the independently generated sample.
    old = "alpha.txt".encode("utf-16le")
    new = name.encode("utf-16le")
    assert len(old) == len(new) and STORED.count(old) == 1
    stream = bytearray(STORED.replace(old, new))
    offset = struct.unpack_from("<Q", stream, 12)[0]
    struct.pack_into("<I", stream, 28, zlib.crc32(stream[32 + offset :]))
    struct.pack_into("<I", stream, 8, zlib.crc32(stream[12:32]))
    return bytes(stream)


@pytest.mark.parametrize(
    ("raw", "error"),
    [
        ((DATA / "protected-on.7z").read_bytes(), "encrypted"),
        ((DATA / "protected-off.7z").read_bytes(), "encrypted"),
        ((DATA / "duplicate.7z").read_bytes(), "invalid_file"),
        ((DATA / "link.7z").read_bytes(), "invalid_file"),
        ((DATA / "ratio.7z").read_bytes(), "parser_limit"),
        (renamed("../up.txt"), "invalid_file"),
        (renamed("/root.txt"), "invalid_file"),
        (renamed("C:/up.txt"), "invalid_file"),
        (STORED[:-1], "invalid_file"),
        (STORED + STORED, "invalid_file"),
        (STORED[:-2] + b"xx", "invalid_file"),
        (STORED[:8] + b"xxxx" + STORED[12:], "invalid_file"),
    ],
    ids=[
        "header-encryption",
        "entry-encryption",
        "case",
        "link",
        "ratio",
        "parent",
        "root",
        "drive",
        "truncated",
        "appended",
        "bad-header",
        "bad-index",
    ],
)
def test_protected_or_unsafe(operator: TestClient, raw: bytes, error: str) -> None:
    owner, org = organization(operator)
    batch = prepare_archive(owner, org, raw, "Denied.7z")
    stage(owner, org, batch, raw)
    result = owner.put(batch + "/expand").raise_for_status().json()
    assert result["failed"] == 1 and result["items"][0]["error"] == error
    assert not result["remaining"]
    assert owner.get(org + "/import-limits").json()["used_bytes"] == 0


def test_header_claim_must_match(operator: TestClient) -> None:
    owner, org = organization(operator)
    fake = b"PK" + STORED[2:]
    batch = prepare_archive(owner, org, fake, "Wrong.7z")
    url = transfer(owner, org, batch)
    part(owner, url, 1, fake).raise_for_status()
    assert owner.put(url + "/complete").json() == {"code": "invalid_file"}
    assert owner.get(batch).json()["failed"] == 1


def test_missing_reader_does_not_accept_new_work(operator: TestClient) -> None:
    owner, org = organization(operator)
    with patch("service.seven_zip.available", return_value=False):
        for url in ("/imports", "/ingestion/capabilities"):
            assert (
                "7z" not in owner.get(org + url).raise_for_status().json()["archives"]
            )
        refused = owner.post(
            org + "/imports/archives",
            headers=key(),
            json={"archive": entry("File.7z", STORED)},
        )
        assert refused.status_code == 503 and refused.json() == {
            "code": "dependency_missing"
        }
        assert owner.get(org + "/imports").json()["total"] == 0
