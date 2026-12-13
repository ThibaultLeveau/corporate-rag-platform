"""Exercise ownership and crash recovery across version and organization boundaries."""

from unittest.mock import patch
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from service import embeddings, ingestion
from service.db import engine
from service.errors import Problem
from tests import fixtures
from tests.test_access import add, create, organization
from tests.test_knowledge import assign, drain, file, publish


@pytest.fixture(autouse=True)
def deterministic(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(embeddings, "remote", fixtures.vectors)


def expire(doc: str | UUID) -> None:
    with engine.begin() as conn:
        conn.execute(
            text(
                "UPDATE versions SET available=clock_timestamp()-interval '10 seconds' WHERE document_id=:doc"
            ),
            {"doc": doc},
        )


def test_expired_owner_cannot_write_or_renew_even_before_reclaim(
    operator: TestClient,
) -> None:
    owner, org = organization(operator)
    doc = publish(owner, org, "Atlas", b"Notice")
    job = ingestion.claim()
    assert job and job.doc == UUID(doc)
    expire(doc)
    with pytest.raises(Problem):
        ingestion.progress(job, "publication")
    with pytest.raises(Problem):
        ingestion.renew(job)
    with pytest.raises(Problem):
        ingestion.ingest_version(job)
    fresh = ingestion.claim()
    assert fresh and fresh.lease != job.lease
    with pytest.raises(Problem):
        ingestion.renew(job)
    assert ingestion.ingest_version(fresh) == "ready"


def test_lease_extends_before_long_calls_and_network_never_keeps_a_transaction(
    operator: TestClient,
) -> None:
    owner, org = organization(operator)
    doc = publish(owner, org, "Atlas", b"Alpha")
    job = ingestion.claim()
    assert job
    with engine.begin() as conn:
        conn.execute(
            text(
                "UPDATE versions SET available=now()+interval '10 seconds' WHERE lease=:lease"
            ),
            {"lease": job.lease},
        )
    observed: list[tuple[bool, int]] = []

    def record(model: str, values: list[str]) -> embeddings.Vectors:
        with engine.begin() as conn:
            row = conn.execute(
                text("""SELECT available>clock_timestamp()+interval '2 minutes' AS renewed,
                (SELECT count(*) FROM pg_stat_activity WHERE datname=current_database() AND state='idle in transaction') AS waiting
                FROM versions WHERE document_id=:doc"""),
                {"doc": doc},
            ).one()
            observed.append((row.renewed, row.waiting))
        return fixtures.vectors(model, values)

    with patch.object(embeddings, "remote", record):
        assert ingestion.ingest_version(job) == "ready"
    assert observed == [(True, 0)]


def test_recover_after_embedding_failure_without_parsing_twice(
    operator: TestClient,
) -> None:
    owner, org = organization(operator)
    reader = add(owner, org)
    doc = publish(owner, org, "Atlas", b"Active")
    drain()
    url = org + "/documents/" + doc
    diag = url + "/versions/2/diagnostic"
    owner.post(url + "/versions", json=file(b"New protected text")).raise_for_status()
    with patch.object(ingestion, "extract", wraps=ingestion.extract) as parser:
        with patch.object(embeddings, "remote", side_effect=TimeoutError):
            for attempt in range(1, 4):
                assert ingestion.process()
                result = owner.get(diag)
                detail = result.json()
                assert detail["extraction_saved"]
                assert detail["extraction_reused"] == (attempt > 1)
                assert "New protected text" not in result.text
                assert detail["state"] == ("pending" if attempt < 3 else "failed")
                assert owner.get(url).json()["published"] == 1
                assert reader.get(diag).status_code in (403, 404)
                assert [p["body"] for p in reader.get(url + "/passages").json()] == [
                    "Active"
                ]
                if attempt < 3:
                    assert not ingestion.process()
                    expire(doc)
        owner.post(url + "/retry?expected_latest=2").raise_for_status()
        assert ingestion.process()
        assert parser.call_count == 1
    final = owner.get(diag).json()
    assert (
        final["runs"] == 4
        and not final["extraction_saved"]
        and final["extraction_reused"]
    )
    assert final["timings_ms"]["extraction"] is not None
    assert owner.get(url).json()["published"] == 2


def test_reject_damaged_checkpoint_and_reparse_on_configuration_change(
    operator: TestClient,
) -> None:
    owner, org = organization(operator)
    for damaged in (True, False):
        doc = publish(owner, org, str(damaged), b"Protected record")
        path = org + "/documents/" + doc
        with patch.object(
            embeddings, "configured", side_effect=Problem("embedding_missing", 503)
        ):
            assert ingestion.process()
        report = path + "/versions/1/diagnostic"
        assert owner.get(report).json()["extraction_saved"]
        if damaged:
            with engine.begin() as conn:
                conn.execute(
                    text(
                        "UPDATE extraction_checkpoints SET payload=convert_to('[]','UTF8') WHERE document_id=:doc"
                    ),
                    {"doc": doc},
                )
        else:
            owner.put(
                org + "/capture", json={"languages": "en", "validation": "all"}
            ).raise_for_status()
        owner.post(path + "/retry").raise_for_status()
        with (
            patch.object(ingestion, "extract", wraps=ingestion.extract) as parser,
            patch.object(embeddings, "encode") as sent,
        ):
            assert ingestion.process()
            sent.assert_not_called()
            assert parser.call_count == (0 if damaged else 1)
        result = owner.get(report).json()
        assert not result["extraction_saved"]
        if damaged:
            assert result["error"] == "integrity_failed" and not result["published"]
        else:
            assert result["state"] == "review" and not result["published"]
        owner.delete(path).raise_for_status()


def test_supersession_and_revocation_discard_unpublished_text(
    operator: TestClient,
) -> None:
    owner, org = organization(operator)
    writer = add(owner, org)
    team = create(
        owner, org, "teams", "API", create(owner, org, "branches", "Platform")
    )
    assign(owner, org, writer, [team])
    for replace in (True, False):
        doc = publish(writer, org, str(replace), b"Secret", team_id=team)
        with patch.object(embeddings, "remote", side_effect=TimeoutError):
            assert ingestion.process()
        path = org + "/documents/" + doc
        assert writer.get(path + "/versions/1/diagnostic").json()["extraction_saved"]
        if replace:
            writer.post(path + "/versions", json=file(b"Current")).raise_for_status()
            drain()
            assert writer.get(path).json()["published"] == 2
        else:
            assign(owner, org, writer, [])
            expire(doc)
            with patch.object(embeddings, "encode") as outbound:
                drain()
                outbound.assert_not_called()
            assert writer.get(path + "/versions/1/diagnostic").status_code == 404
        with engine.begin() as conn:
            assert not conn.scalar(
                text("SELECT 1 FROM extraction_checkpoints WHERE document_id=:doc"),
                {"doc": doc},
            )


def test_expired_result_is_purged_and_reparsed(
    operator: TestClient, caplog: pytest.LogCaptureFixture
) -> None:
    owner, org = organization(operator)
    doc = publish(owner, org, "Saved", b"Private checkpoint body")
    path = org + "/documents/" + doc
    report = path + "/versions/1/diagnostic"
    job = ingestion.claim()
    assert job
    with (
        caplog.at_level("INFO", logger="worker"),
        patch.object(ingestion, "claim", return_value=job),
        patch.object(
            embeddings, "remote", side_effect=Problem("embedding_missing", 503)
        ),
    ):
        assert ingestion.process()
    assert owner.get(report).json()["extraction_saved"]
    assert doc in caplog.text
    assert "Private checkpoint body" not in caplog.text
    assert str(job.lease) not in caplog.text
    with engine.begin() as conn:
        conn.execute(
            text(
                "UPDATE extraction_checkpoints SET created=now()-interval '25 hours' WHERE document_id=:doc"
            ),
            {"doc": doc},
        )
    assert not owner.get(report).json()["extraction_saved"]
    ingestion.purge()
    with engine.begin() as conn:
        assert not conn.scalar(
            text("SELECT 1 FROM extraction_checkpoints WHERE document_id=:doc"),
            {"doc": doc},
        )
    owner.post(path + "/retry").raise_for_status()
    with patch.object(ingestion, "extract", wraps=ingestion.extract) as parser:
        assert ingestion.process()
        parser.assert_called_once()
    detail = owner.get(report).json()
    assert detail["state"] == "ready" and not detail["extraction_reused"]


def test_worker_shares_turns_and_prefers_short_jobs_with_a_wait_bound(
    operator: TestClient,
) -> None:
    first, a = organization(operator)
    second, b = organization(operator)
    large = b"<!--" + b" " * 1100000 + b"--><p>Large document</p>"
    big = publish(first, a, "Large", large, "html")
    tiny = publish(first, a, "Tiny", b"Small")
    jobs = [ingestion.claim()]
    assert jobs[0] and jobs[0].doc == UUID(tiny)
    peer = publish(second, b, "Other", b"Second tenant")
    next_job = ingestion.claim()
    assert next_job and next_job.doc == UUID(peer)
    another = publish(first, a, "Another", b"Small")
    with engine.begin() as conn:
        conn.execute(
            text(
                "UPDATE versions SET available=now()-interval '2 minutes' WHERE document_id=:doc"
            ),
            {"doc": big},
        )
    oldest = ingestion.claim()
    assert oldest and oldest.doc == UUID(big)
    for job in [jobs[0], next_job, oldest]:
        assert job and ingestion.ingest_version(job) == "ready"
    drain()
    assert first.get(a + "/documents/" + another).json()["published"] == 1
