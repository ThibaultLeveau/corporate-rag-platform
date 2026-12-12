import hashlib
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from service import embeddings, ingestion, library
from service.blocks import Chunk
from service.db import engine
from service.errors import Problem
from tests import fixtures
from tests.test_access import organization
from tests.test_knowledge import drain, file, publish


@pytest.fixture(autouse=True)
def deterministic(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(embeddings, "remote", fixtures.vectors)


def test_original_must_match_the_indexed_bytes(operator: TestClient) -> None:
    owner, org = organization(operator)
    outsider, other = organization(operator, "Other")
    original = b"Incident P1 : 15 minutes"
    doc = publish(owner, org, "Policy", original)
    drain()
    url = f"/documents/{doc}/versions/1/file"
    assert owner.get(org + url).content == original
    with engine.connect() as conn:
        storage = conn.scalar(
            text("SELECT storage FROM versions WHERE document_id=:doc"),
            {"doc": doc},
        )
    path = library.FILES / str(storage)
    try:
        for damaged in [original.replace(b"15", b"95"), original[:-1], original + b"!"]:
            path.write_bytes(damaged)
            for target in [other, org]:
                assert outsider.get(target + url).status_code == 404
            result = owner.get(org + url)
            assert result.status_code == 503
            assert result.json() == {"code": "integrity_failed"}
            assert "content-disposition" not in result.headers
        path.unlink()
        assert owner.get(org + url).status_code == 503
    finally:
        path.write_bytes(original)
    assert owner.get(org + url).content == original


def test_client_checksum_and_isolation(
    operator: TestClient, caplog: pytest.LogCaptureFixture
) -> None:
    owner, org = organization(operator)
    outsider, other = organization(operator, "Other")
    raw = b"Incident P1 : 15 minutes"
    digest = hashlib.sha256(raw).hexdigest()
    invalid = {**file(raw), "sha256": "0" * 64}
    docs = org + "/documents"
    bad = owner.post(docs, json={"title": "Bad", **invalid})
    assert bad.status_code == 422 and bad.json() == {"code": "checksum_mismatch"}
    for malformed in ("x" * 64, "0" * 63, "0" * 65, 123):
        assert (
            owner.post(
                docs, json={"title": "Bad", **invalid, "sha256": malformed}
            ).status_code
            == 422
        )
    assert owner.get(docs).json()["total"] == 0
    accepted = owner.post(
        docs, json={"title": "Policy", **file(raw), "sha256": digest.upper()}
    )
    assert accepted.status_code == 202
    doc = accepted.json()["id"]
    versions = f"/documents/{doc}/versions"
    assert outsider.post(other + versions, json=invalid).status_code == 404
    assert owner.post(org + versions, json=invalid).status_code == 422
    drain()
    result = owner.get(org + versions)
    assert len(result.json()) == 1 and result.json()[0]["state"] == "ready"
    assert (
        digest
        not in (
            accepted.text + result.text + owner.get(docs).text + caplog.text
        ).lower()
    )


def test_queue_tampering_blocks_inference_and_publication(operator: TestClient) -> None:
    owner, org = organization(operator)
    original = b"Authorized"
    doc = publish(owner, org, "Policy", original)
    drain()
    url = org + "/documents/" + doc
    assert owner.post(url + "/versions", json=file(b"new text")).is_success
    with engine.begin() as conn:
        conn.execute(
            text(
                "UPDATE versions SET pending=:raw WHERE document_id=:doc AND number=2"
            ),
            {"doc": doc, "raw": b"tampered"},
        )
    with (
        patch.object(ingestion, "extract") as extract,
        patch.object(embeddings, "encode") as encode,
    ):
        drain()
        extract.assert_not_called()
        encode.assert_not_called()
    failed = owner.get(url).json()
    assert failed["published"] == 1 and failed["latest"]["error"] == "integrity_failed"
    assert owner.post(url + "/retry").status_code == 409
    assert owner.get(url + "/versions/1/file").content == original
    assert owner.post(url + "/versions", json=file(b"valid")).is_success
    drain()
    assert owner.get(url + "/versions/3/file").content == b"valid"


def test_changed_queue_during_inference_cannot_publish(operator: TestClient) -> None:
    owner, org = organization(operator)
    doc = publish(owner, org, "Policy", b"first")
    drain()
    url = org + "/documents/" + doc
    assert owner.post(url + "/versions", json=file(b"second")).is_success
    job = ingestion.claim()
    assert job
    with engine.begin() as conn:
        conn.execute(
            text("UPDATE versions SET pending=:raw WHERE lease=:lease"),
            {"lease": job.lease, "raw": b"change"},
        )
    with pytest.raises(Problem, match="integrity_failed"):
        ingestion.publish_version(
            job,
            embeddings.Space(None, "fixture"),
            b"second",
            [Chunk(body="second")],
            [[[1.0]]],
            [["second"]],
        )
    assert not (library.FILES / str(job.storage)).exists()
    assert owner.get(url).json()["published"] == 1
    assert owner.delete(url).is_success
    assert ingestion.purge()


def test_reclaim_interrupted_write_and_purge(operator: TestClient) -> None:
    owner, org = organization(operator)
    doc = publish(owner, org, "Policy", b"first")
    with engine.begin() as conn:
        storage = conn.scalar(
            text("SELECT storage FROM versions WHERE document_id=:doc"), {"doc": doc}
        )
    path = library.FILES / str(storage)
    part = path.with_suffix(".part")
    part.write_bytes(b"partial")
    drain()
    assert path.read_bytes() == b"first"
    assert not part.exists()
    part.write_bytes(b"partial")
    assert owner.delete(org + "/documents/" + doc).is_success
    assert ingestion.purge()
    assert not part.exists() and not path.exists()
