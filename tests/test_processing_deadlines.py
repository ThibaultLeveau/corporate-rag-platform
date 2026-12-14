"""Expired worker results must be harmless even before a second worker claims them."""

import logging
from typing import Any
from unittest.mock import patch
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event, text
from sqlalchemy.engine import Connection

from service import embeddings, generation, index_changes, probes
from service.db import engine
from service.errors import Problem
from tests import fixtures
from tests.test_access import organization
from tests.test_knowledge import drain, publish
from tests.test_providers import INDEX


@pytest.fixture(autouse=True)
def deterministic(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(embeddings, "remote", fixtures.vectors)
    monkeypatch.setattr(generation, "request_provider", fixtures.reply)


def pending(operator: TestClient, index: bool) -> tuple[TestClient, str]:
    owner, org = organization(operator)
    doc = publish(owner, org, "Atlas deadline", b"P1 support secret-7421")
    drain()
    if index:
        assert owner.put(
            org + "/providers/embedding",
            json={"provider": "OpenAI", "key": "dedicated"},
        ).is_success
        assert owner.put(
            org + "/embeddings", json={**INDEX, "reindex": True}
        ).is_success
    else:
        source = owner.get(org + "/documents/" + doc + "/passages").json()[0]["id"]
        assert owner.post(
            org + "/search-checks",
            json={"question": "P1 urgent secret-7421", "passage_id": source},
        ).is_success
    return owner, org


def resume(job: probes.Job | index_changes.Job) -> None:
    if isinstance(job, index_changes.Job):
        # A staging batch may require one more turn for cutover.
        for _ in range(2):
            current = index_changes.claim()
            if current is None:
                break
            assert current.org == job.org and current.lease != job.lease
            index_changes.batch(current)
        with engine.connect() as conn:
            assert not conn.scalar(
                text("SELECT 1 FROM embedding_jobs WHERE org_id=:org"), job.model_dump()
            )
    else:
        check = probes.claim()
        assert check and check.org == job.org and check.lease != job.lease
        assert probes.evaluate(check) == "hit"


def change_delay(job: probes.Job | index_changes.Job, delay: int) -> None:
    statement = (
        "UPDATE embedding_jobs SET "
        if isinstance(job, index_changes.Job)
        else "UPDATE search_checks SET "
    )
    with engine.begin() as conn:
        assert conn.scalar(
            text(
                statement
                + "available=clock_timestamp()+:delay*interval '1 second' WHERE lease=:lease RETURNING true"
            ),
            {"lease": job.lease, "delay": delay},
        )


@pytest.mark.parametrize("index", [False, True])
def test_expired_before_request_sends_nothing(
    operator: TestClient, index: bool
) -> None:
    _, org = pending(operator, index)
    item = index_changes.claim() if index else probes.claim()
    assert item and str(item.org) == org.rsplit("/", 1)[-1]
    change_delay(item, -1)
    with patch.object(embeddings, "encode", wraps=embeddings.encode) as encode:
        with pytest.raises(Problem):
            if isinstance(item, index_changes.Job):
                index_changes.batch(item)
            else:
                probes.evaluate(item)
        encode.assert_not_called()
    resume(item)


@pytest.mark.parametrize("index", [False, True])
@pytest.mark.parametrize("failed", [False, True])
def test_expired_response_keeps_recovery_available(
    operator: TestClient, index: bool, failed: bool, caplog: pytest.LogCaptureFixture
) -> None:
    owner, org = pending(operator, index)
    item = index_changes.claim() if index else probes.claim()
    assert item and str(item.org) == org.rsplit("/", 1)[-1]
    change_delay(item, 20)
    remaining: list[bool] = []
    encode = embeddings.encode

    def expire(*args: Any, **kwargs: Any) -> embeddings.Vectors:
        result = encode(*args, **kwargs)
        with engine.connect() as conn:
            table = "embedding_jobs" if index else "search_checks"
            remaining.append(
                bool(
                    conn.scalar(
                        text(
                            "SELECT available > clock_timestamp()+interval '60 seconds' FROM "
                            + table
                            + " WHERE lease=:lease"
                        ),
                        item.model_dump(),
                    )
                )
            )
        change_delay(item, -1)
        if failed:
            raise Problem("embedding_failed", 502)
        return result

    worker = index_changes if index else probes
    with (
        caplog.at_level(logging.INFO, logger="worker"),
        patch.object(worker, "claim", return_value=item),
        patch.object(embeddings, "encode", side_effect=expire),
    ):
        assert worker.process()
    with engine.connect() as conn:
        if index:
            assert conn.scalar(
                text("SELECT state='indexing' FROM embedding_jobs WHERE lease=:lease"),
                item.model_dump(),
            )
            assert not conn.scalar(
                text("SELECT 1 FROM staged_vectors WHERE org_id=:org"),
                item.model_dump(),
            )
        else:
            assert conn.scalar(
                text(
                    "SELECT state='running' AND rank IS NULL FROM search_checks WHERE lease=:lease"
                ),
                item.model_dump(),
            )
    assert remaining == [True]
    assert "secret-7421" not in caplog.text
    with caplog.at_level(logging.INFO, logger="worker"):
        assert worker.process()
        if index:
            assert index_changes.process()
            assert owner.get(org + "/embeddings").json()["model"] == INDEX["model"]
        else:
            assert owner.get(org + "/search-checks").json()["items"][0]["rank"] == 1


@pytest.mark.parametrize("index", [False, True])
def test_worker_trace_never_uses_the_claim(
    operator: TestClient, index: bool, caplog: pytest.LogCaptureFixture
) -> None:
    _, org = pending(operator, index)
    worker = index_changes if index else probes
    item = worker.claim()
    assert item and str(item.org) == org.rsplit("/", 1)[-1]
    with (
        caplog.at_level(logging.INFO, logger="worker"),
        patch.object(worker, "claim", return_value=item),
    ):
        assert worker.process()
    marker = "reindex=" if index else "check="
    lines = [r.getMessage() for r in caplog.records if marker in r.getMessage()]
    assert len(lines) == 1
    code = UUID(lines[0].split(marker)[1].split()[0])
    leaked = code == item.lease or "secret-7421" in lines[0]
    assert not leaked
    if isinstance(item, index_changes.Job):
        resume(item)


@pytest.mark.parametrize("target", ["rank", "staging", "activation"])
def test_expiry_in_commit_rolls_back_the_whole_transaction(
    operator: TestClient, target: str
) -> None:
    owner, org = pending(operator, target != "rank")
    if target == "activation":
        assert index_changes.process()
    job = probes.claim() if target == "rank" else index_changes.claim()
    assert job and str(job.org) == org.rsplit("/", 1)[-1]
    marker = {
        "rank": "UPDATE search_checks SET state=",
        "staging": "INSERT INTO staged_vectors",
        "activation": "UPDATE organizations SET embedding_provider=",
    }[target]
    fired: list[bool] = []

    def interrupt(
        conn: Connection,
        cursor: Any,
        statement: str,
        parameters: Any,
        context: Any,
        many: bool,
    ) -> None:
        if not fired and marker in statement:
            fired.append(True)
            table = "search_checks" if target == "rank" else "embedding_jobs"
            conn.execute(
                text(
                    "UPDATE "
                    + table
                    + " SET available=clock_timestamp()-interval '1 second' WHERE lease=:lease"
                ),
                job.model_dump(),
            )

    event.listen(engine, "before_cursor_execute", interrupt)
    try:
        with pytest.raises(Problem):
            if isinstance(job, index_changes.Job):
                index_changes.batch(job)
            else:
                probes.evaluate(job)
    finally:
        event.remove(engine, "before_cursor_execute", interrupt)
    assert fired
    if target == "rank":
        assert owner.get(org + "/search-checks").json()["items"][0]["rank"] is None
    else:
        assert owner.get(org + "/embeddings").json()["provider"] is None
        with engine.connect() as conn:
            assert conn.scalar(
                text("SELECT count(*) FROM staged_vectors WHERE org_id=:org"),
                job.model_dump(),
            ) == int(target == "activation")
    change_delay(job, -1)
    resume(job)
