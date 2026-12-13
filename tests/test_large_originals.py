"""Large, real PDF image streams through staging, review, publication and restoration."""

import hashlib
from pathlib import Path
from unittest.mock import patch
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from pypdf import PdfWriter
from pypdf.generic import (
    ContentStream,
    DecodedStreamObject,
    DictionaryObject,
    NameObject,
    NumberObject,
)
from sqlalchemy import text
from sqlalchemy.orm import Session

from service import api, embeddings, identity, ingestion, library, originals
from service.db import engine
from service.errors import Problem
from tests import fixtures
from tests.test_access import add, create, organization, profile
from tests.test_knowledge import assign, drain, file
from tests.test_upload_parts import PART, location, manifest, part, transfer


def illustrated_pdf(path: Path) -> None:
    """One native page with an uncompressed 4,200 x 4,200 RGB figure."""
    writer = PdfWriter()
    page = writer.add_blank_page(595, 842)
    image = DecodedStreamObject()
    image.update(
        {
            NameObject("/Type"): NameObject("/XObject"),
            NameObject("/Subtype"): NameObject("/Image"),
            NameObject("/Width"): NumberObject(4200),
            NameObject("/Height"): NumberObject(4200),
            NameObject("/BitsPerComponent"): NumberObject(8),
            NameObject("/ColorSpace"): NameObject("/DeviceRGB"),
        }
    )
    image.set_data((b"\x1c\x66\x5a" * 2100 + b"\xe8\xf4\xf1" * 2100) * 4200)
    font = DictionaryObject(
        {
            NameObject("/Type"): NameObject("/Font"),
            NameObject("/Subtype"): NameObject("/Type1"),
            NameObject("/BaseFont"): NameObject("/Helvetica"),
        }
    )
    page[NameObject("/Resources")] = DictionaryObject(
        {
            NameObject("/XObject"): DictionaryObject(
                {NameObject("/Image1"): writer._add_object(image)}
            ),
            NameObject("/Font"): DictionaryObject({NameObject("/F1"): font}),
        }
    )
    content = ContentStream(None, writer)
    content.set_data(
        b"q 80 0 0 80 40 60 cm /Image1 Do Q BT /F1 14 Tf 50 780 Td (Atlas P1 : 15 minutes) Tj ET"
    )
    page.replace_contents(content)
    with path.open("wb") as target:
        writer.write(target)


def on_disk(document: str, version: int) -> Path:
    with engine.begin() as conn:
        row = conn.execute(
            text("""SELECT storage,pending IS NULL AS external FROM versions
                WHERE document_id=:doc AND number=:number"""),
            {"doc": document, "number": version},
        ).one()
    assert row.external
    return library.FILES / str(row.storage)


def test_large_document_lifecycle(
    operator: TestClient, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(embeddings, "remote", fixtures.vectors)
    owner, org = organization(operator)
    reader = add(owner, org)
    branch = create(owner, org, "branches", "Large")
    team = create(owner, org, "teams", "Imaging", branch)
    assign(owner, org, owner, [team], role="owner")
    assert owner.put(
        org + "/members/" + profile(reader)["id"],
        json={
            "role": "member",
            "active": True,
            "teams": [team],
            "grants": {"common": False, "teams": [], "branches": []},
        },
    ).is_success
    assert owner.put(org + "/import-limits", json={"file_mib": 64}).is_success
    assert owner.put(
        org + "/capture", json={"validation": "all", "enabled": False}
    ).is_success
    source = tmp_path / "Guide.pdf"
    illustrated_pdf(source)
    size = source.stat().st_size
    assert 50 * PART <= size < 51 * PART
    with source.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()

    payload = {
        "request_id": str(uuid4()),
        "team_id": team,
        "files": [{"path": "Dossier/Guide.pdf", "size": size, "sha256": digest}],
    }
    batch = (
        org
        + "/imports/"
        + owner.post(org + "/imports", json=payload).raise_for_status().json()["id"]
    )
    url = transfer(owner, org, batch)
    path = location(url)
    with source.open("rb") as stream:
        while missing := owner.get(url).raise_for_status().json()["missing"]:
            for number in missing[:20]:
                stream.seek((number - 1) * PART)
                assert part(owner, url, number, stream.read(PART)).is_success
    assert owner.put(url + "/complete").raise_for_status().json()["verified"]
    read = originals.read

    def bounded(path: Path, size: int, digest: bytes) -> bytes:
        assert size <= 8 * PART
        return read(path, size, digest)

    with patch("service.originals.read", side_effect=bounded):
        sent = owner.put(batch + "/items/1", json={}).raise_for_status().json()
        key = sent["document_id"]
        doc = org + "/documents/" + key
        base = doc + "/versions"
        assert path == on_disk(key, 1)
        assert owner.get(org + "/import-limits").json()["staged_bytes"] == 0
        drain()
        assert owner.get(doc).json()["latest"]["details"]["state"] == "review"
        assert path == on_disk(key, 1)
        preview = base + "/1/regions/1"
        assert reader.get(preview).status_code == 403
        assert owner.get(preview).content.startswith(b"\x89PNG")
        assert owner.post(
            base + "/1/review", json={"action": "approve", "revision": 1}
        ).is_success
        drain()
        assert reader.get(preview).content.startswith(b"\x89PNG")
        (hit,) = (
            reader.post(
                org + "/search", json={"team_id": team, "question": "Atlas P1 minutes"}
            )
            .raise_for_status()
            .json()
        )
        assert hit["page"] == 1 and "15 minutes" in hit["body"]
        received = reader.get(base + "/1/file").raise_for_status()
        assert (
            int(received.headers["content-length"]) == size
            and hashlib.sha256(received.content).hexdigest() == digest
        )
        with Session(engine) as session, session.begin():
            actor = identity.identify(
                session, reader.cookies.get(api.cookie_name) or ""
            )
            _, _, download, _ = library.stream(
                session, actor, UUID(org.rsplit("/", 1)[1]), UUID(key), 1
            )
        assert next(download) == received.content[:PART]
        assign(owner, org, reader, [])
        with pytest.raises(Problem, match="not_found"):
            next(download)
        assert (
            reader.get(preview).status_code
            == reader.get(base + "/1/file").status_code
            == 404
        )
        assert owner.put(org + "/capture", json={"enabled": False}).is_success
        assert owner.post(base, json=file(b"Atlas version 2")).is_success
        drain()
        assert owner.post(base + "/1/restore", json={"expected_latest": 2}).is_success
        drain()
        assert owner.get(doc).json()["published"] == 3
        restored = on_disk(key, 3)
        assert restored != path
        assert hashlib.sha256(owner.get(base + "/3/file").content).hexdigest() == digest
        with restored.open("r+b") as output:
            output.seek(size - 2)
            output.write(b"!!")
        assert owner.get(base + "/3/file").json() == {"code": "integrity_failed"}
        assert owner.delete(doc).is_success
        ingestion.purge()
        assert not path.exists() and not restored.exists()


def test_large_size_and_no_late_publication(
    operator: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(embeddings, "remote", fixtures.vectors)
    owner, org = organization(operator)
    assert owner.put(org + "/import-limits", json={"file_mib": 64}).is_success
    data = b"Atlas"
    batch = manifest(owner, org, data)
    transfer_url = transfer(owner, org, batch)
    path = location(transfer_url)
    assert part(owner, transfer_url, 1, data).is_success
    assert owner.put(transfer_url + "/complete").is_success
    row = owner.put(batch + "/items/1", json={}).raise_for_status().json()
    key = row["document_id"]
    assert path == on_disk(key, 1)
    job = ingestion.claim()
    assert job and str(job.doc) == key
    assert owner.delete(org + "/documents/" + key).is_success
    ingestion.purge()
    assert not path.exists()

    with pytest.raises(Problem):
        ingestion.ingest_version(job)
    assert owner.get(org + "/documents").json()["total"] == 0


def test_file_limits_and_quota_credit_for_binary_imports(operator: TestClient) -> None:
    owner, org = organization(operator)
    policy = org + "/import-limits"
    assert owner.put(policy, json={"file_mib": 64, "storage_mib": 1}).is_success
    caps = owner.get(org + "/imports").raise_for_status().json()
    assert (
        caps["inline_mib"] == 8
        and "pdf" in caps["large_formats"]
        and "txt" not in caps["large_formats"]
    )
    from tests.test_imports import request

    for size, fmt, expected in [
        (64, "pdf", None),
        (50, "png", None),
        (9, "txt", "file_limit"),
    ]:
        plan = request({})
        plan["files"] = [
            {"path": "Example." + fmt, "size": size * PART, "sha256": "0" * 64}
        ]
        batch = owner.post(org + "/imports", json=plan).raise_for_status().json()
        assert batch["items"][0]["error"] == expected
    plan = request({})
    plan["files"] = [
        {"path": "Oversize.pdf", "size": 64 * PART + 1, "sha256": "0" * 64}
    ]
    assert owner.post(org + "/imports", json=plan).status_code == 422
    raw = b"x" * PART
    batch_url = manifest(owner, org, raw)
    url = transfer(owner, org, batch_url)
    assert part(owner, url, 1, raw).is_success
    assert owner.put(url + "/complete").is_success
    path = location(url)
    assert owner.get(policy).json()["used_bytes"] == PART
    sent = owner.put(batch_url + "/items/1", json={}).raise_for_status().json()
    assert owner.get(policy).json()["used_bytes"] == PART
    assert owner.get(policy).json()["staged_bytes"] == 0
    assert owner.put(policy, json={"file_mib": 64, "storage_mib": 2}).is_success
    doc = org + "/documents/" + sent["document_id"]
    assert owner.post(doc + "/versions", json=file(b"replacement")).is_success
    ingestion.purge()
    assert not path.exists()
    assert owner.delete(doc).is_success


def test_tampered_private_storage_blocks_publication(
    operator: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    owner, org = organization(operator)
    data = b"Atlas"
    batch = manifest(owner, org, data)
    url = transfer(owner, org, batch)
    path = location(url)
    assert part(owner, url, 1, data).is_success
    assert owner.put(url + "/complete").is_success
    sent = owner.put(batch + "/items/1", json={}).raise_for_status().json()
    doc = org + "/documents/" + sent["document_id"]
    path.write_bytes(b"Wrong")
    with patch.object(embeddings, "remote") as remote:
        drain()
        remote.assert_not_called()
    current = owner.get(doc).json()
    assert (
        current["published"] is None
        and current["latest"]["error"] == "integrity_failed"
    )
    assert owner.get(doc + "/versions/1/file").status_code == 404
    assert owner.delete(doc).is_success
    ingestion.purge()
    assert not path.exists()
