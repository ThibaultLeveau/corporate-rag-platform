"""Exercise metering at the outbound boundary without any real network."""

from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from typing import Any
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.pool import QueuePool

from service import (
    embeddings,
    generation,
    index_changes,
    ingestion,
    probes,
    provider_budget,
    reindex,
)
from service.db import engine
from service.errors import Problem
from service.identity import digest
from tests import fixtures
from tests.test_access import organization
from tests.test_embedding_checkpoints import rows, saved
from tests.test_knowledge import QUESTION, configured, drain, file, publish
from tests.test_processing_deadlines import pending


@pytest.fixture
def sent(monkeypatch: pytest.MonkeyPatch, fixture_encoder: None) -> list[int]:
    calls: list[int] = []

    async def transport(
        dest: generation.Destination,
        key: str,
        payload: dict[str, Any] | None = None,
        *,
        limit_bytes: int = 65536,
    ) -> dict[str, Any]:
        assert isinstance(engine.pool, QueuePool) and engine.pool.checkedout() == 0
        assert payload
        if "input" in payload:
            calls.append(len(payload["input"]))
            assert dest.protocol == "embeddings"
        else:
            calls.append(0)
        return await fixtures.reply(dest, key, payload, limit_bytes=limit_bytes)

    monkeypatch.setattr(generation, "request_provider", transport)
    return calls


def bucket(scope: str, lane: str) -> str:
    return digest(f"inference:{scope.split('/')[-1]}:{lane}")


def used(scope: str, lane: str) -> int:
    with engine.connect() as conn:
        return int(
            conn.scalar(
                text("SELECT hits FROM attempts WHERE bucket=:id"),
                {"id": bucket(scope, lane)},
            )
            or 0
        )


@contextmanager
def fill(scope: str, lane: str, hits: int = 99999) -> Iterator[None]:
    params = {"id": bucket(scope, lane), "hits": hits}
    with engine.begin() as conn:
        conn.execute(
            text("""INSERT INTO attempts(bucket,hits,until_at)
          VALUES (:id,:hits,now()+interval '60 seconds') ON CONFLICT(bucket)
          DO UPDATE SET hits=:hits,until_at=excluded.until_at"""),
            params,
        )
    try:
        yield
    finally:
        with engine.begin() as conn:
            conn.execute(text("DELETE FROM attempts WHERE bucket=:id"), params)


def test_refuse_before_sending_and_replay_without_charging(
    operator: TestClient, sent: list[int]
) -> None:
    owner, org = organization(operator)
    other, path = organization(operator, "Orbit")
    configured(owner, org, "synthetic")
    for actor, at in [(owner, org), (other, path)]:
        publish(actor, at, "Atlas", b"Incident P1 sous 15 minutes.")
    drain()
    assert sent == [1, 1]
    sent.clear()
    query = {"question": QUESTION}
    with fill(org, "interactive"):
        for route in ["/search", "/answers"]:
            refused = owner.post(org + route, json=query)
            assert refused.status_code == 429 and refused.json() == {
                "code": "rate_limit"
            }
        assert not sent
        assert other.post(path + "/search", json=query).is_success
        assert sent == [1]
    with fill(org, "generation"):
        denied = owner.post(org + "/answers", json=query)
        assert denied.status_code == 429 and denied.json() == {"code": "rate_limit"}
        assert sent == [1, 1]
        assert owner.get(org + "/conversations").json() == []
    headers = {"Idempotency-Key": str(uuid4())}
    answer = (
        owner.post(org + "/answers", json=query, headers=headers)
        .raise_for_status()
        .json()
    )
    assert answer["turns"][0]["citations"]
    assert owner.post(org + "/answers", json=query, headers=headers).json() == answer
    assert sent == [1, 1, 1, 0] and used(org, "generation") == 1


def release(doc: str) -> None:
    with engine.begin() as conn:
        assert conn.scalar(
            text("""UPDATE versions SET available=now() WHERE document_id=:doc
        AND state='pending' AND lease IS NULL AND available>now()+interval '55 seconds' RETURNING number"""),
            {"doc": doc},
        )


def test_platform_exhaustion_preserves_short_and_query_slots(
    operator: TestClient, sent: list[int]
) -> None:
    owner, org = organization(operator)
    large = publish(
        owner, org, "Guide", b"<html><body><p>Guide.</p></body></html>", "html"
    )
    publish(owner, org, "Escalation", b"Incident P1 sous 15 minutes.")
    with fill("platform", "worker"):
        assert ingestion.process(short=False)
        assert sent == [] and used(org, "worker") == 0
        assert ingestion.process(short=True)
        assert (
            owner.post(org + "/search", json={"question": QUESTION})
            .raise_for_status()
            .json()
        )
        assert sent == [1, 1] and used(org, "short") == used(org, "interactive") == 1
        release(large)
    assert ingestion.process(short=False)
    assert sent == [1, 1, 1] and used(org, "worker") == 1


def test_partial_checkpoint_survives_bounded_throttling(
    operator: TestClient, sent: list[int]
) -> None:
    owner, org = organization(operator)
    doc = publish(owner, org, "Atlas", b"Old policy")
    drain()
    url = org + "/documents/" + doc
    owner.post(url + "/versions", json=file(rows(), "csv")).raise_for_status()
    with fill(org, "worker", 179):
        for attempt in range(3):
            assert ingestion.process()
            assert sent == [1, 16] and saved(doc) == 16
            assert owner.get(url + "/passages").json()[0]["body"] == "Old policy"
            if attempt < 2:
                release(doc)
    report = url + "/versions/2/diagnostic"
    failed = owner.get(report).raise_for_status().json()
    assert failed["state"] == "failed" and failed["error"] == "rate_limit"
    owner.post(url + "/retry").raise_for_status()
    drain()
    assert sent == [1, 16, 4] and not saved(doc)
    ready = owner.get(report).json()
    assert ready["published"] == 2 and ready["embedding"]["resumed"] == 16


@pytest.mark.parametrize("index", [True, False])
def test_throttle_scheduled_work_before_delivery(
    operator: TestClient, sent: list[int], index: bool
) -> None:
    _, org = pending(operator, index)
    table = "embedding_jobs" if index else "search_checks"
    process = index_changes.process if index else probes.process
    with fill(org, "worker"):
        assert process() and sent == [1]
        with engine.begin() as conn:
            assert conn.scalar(
                text(f"""UPDATE {table} SET available=now() WHERE org_id=:id
              AND state='pending' AND attempts=1 AND lease IS NULL
              AND available>now()+interval '55 seconds' RETURNING org_id"""),
                {"id": org.split("/")[-1]},
            )
    with fill("platform", "worker" if index else "interactive"):
        assert process() and sent == [1, 1]
        assert used(org, "worker") == 1
    while process():
        pass


def test_only_one_parallel_debit_and_expired_window_reopens() -> None:
    org = uuid4()

    def attempt(_: int) -> bool:
        try:
            provider_budget.consume(org, "worker", shared=True)
        except Problem as exc:
            assert exc.code == "rate_limit" and exc.status == 429
            return False
        return True

    with fill(str(org), "worker", 179), fill("platform", "worker", 899):
        with ThreadPoolExecutor(max_workers=8) as pool:
            assert sum(pool.map(attempt, range(12))) == 1
        assert used(str(org), "worker") == 180 and used("platform", "worker") == 900
        with engine.begin() as conn:
            conn.execute(
                text(
                    "UPDATE attempts SET until_at=now()-interval '1 second' WHERE bucket IN (:own,:shared)"
                ),
                {
                    "own": bucket(str(org), "worker"),
                    "shared": bucket("platform", "worker"),
                },
            )
        assert attempt(0)
        assert used(str(org), "worker") == used("platform", "worker") == 1


def test_local_and_unscoped_calls_never_spend_or_send(
    monkeypatch: pytest.MonkeyPatch,
    sent: list[int],
) -> None:
    org = uuid4()
    with fill("platform", "interactive"):
        monkeypatch.setattr(embeddings, "local_encoder", lambda: fixtures_local)
        with provider_budget.platform(org, "interactive"):
            assert embeddings.embed(embeddings.LOCAL, ["local"]) == [[1.0]]
        with pytest.raises(Problem, match="embedding_missing"):
            embeddings.embed("fixture", ["unscoped"])
        assert not sent and not used(str(org), "interactive")


def fixtures_local(inputs: list[str]) -> embeddings.Vectors:
    return [[1.0] for _ in inputs]


def test_offline_wait_rechecks_inventory(
    operator: TestClient, sent: list[int], monkeypatch: pytest.MonkeyPatch
) -> None:
    owner, org = organization(operator)
    publish(owner, org, "Atlas", b"Incident P1 sous 15 minutes.")
    drain()
    pauses = []

    def change_choice(seconds: int) -> None:
        pauses.append(seconds)
        assert isinstance(engine.pool, QueuePool) and not engine.pool.checkedout()
        with engine.begin() as conn:
            conn.execute(text("UPDATE embedding_choice SET model=model"))

    monkeypatch.setattr(reindex, "sleep", change_choice)
    with fill("platform", "offline"), pytest.raises(Problem) as failure:
        reindex.rebuild("fixture")
    assert failure.value.code == "index_busy" and pauses == [60] and sent == [1]
