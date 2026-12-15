"""Check fair claims in PostgreSQL and actual progress while two readers are busy."""

import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Event
from unittest.mock import patch
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from service import (
    attachment_jobs,
    embeddings,
    generation,
    index_changes,
    ingestion,
    originals,
    probes,
    recognition,
)
from service.blocks import CaptureSettings, Chunk
from service.checkpoints import Job
from service.db import engine
from tests import fixtures
from tests.corpus import pdf
from tests.test_access import add, organization
from tests.test_article_attachments import BINARY, RAW, reserve
from tests.test_articles import start, submit
from tests.test_knowledge import QUESTION, assign, configured, drain, publish
from tests.test_providers import INDEX


@pytest.fixture(autouse=True)
def deterministic(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(embeddings, "remote", fixtures.vectors)
    monkeypatch.setattr(generation, "request_provider", fixtures.reply)


def test_one_normal_and_one_short_across_claimants(operator: TestClient) -> None:
    owner, org = organization(operator)
    for i in range(5):
        publish(owner, org, f"Report {i}", f"<p>Report {i}</p>".encode(), "html")
    with ThreadPoolExecutor(max_workers=5) as pool:
        taken = [
            item for item in pool.map(lambda _: ingestion.claim(), range(10)) if item
        ]
    assert len(taken) == 1
    assert not ingestion.claim()
    tiny = publish(owner, org, "Short", b"Hi")
    current = ingestion.claim()
    assert current and current.doc == UUID(tiny)
    other = publish(owner, org, "Wait", b"# Follow up", "md")
    assert not ingestion.claim()
    peer, second = organization(operator)
    foreign = publish(peer, second, "Report", b"<p>Peer</p>", "html")
    third = ingestion.claim()
    assert third and third.doc == UUID(foreign)
    assert not ingestion.claim()
    for job in (current, third, taken[0]):
        assert ingestion.ingest_version(job) == "ready"
    drain()
    assert owner.get(org + "/documents/" + other).json()["published"] == 1


def test_short_slot_excludes_scans_articles_and_oversize(operator: TestClient) -> None:
    owner, org = organization(operator)
    publish(owner, org, "Small PDF", pdf(), "pdf")
    submit(owner, start(owner, org), "# Article\n\nBody")
    publish(owner, org, "Long", b"X " * 4097)
    assert not ingestion.claim(short=True)
    for size, fmt in ((8192, "txt"), (83, "md")):
        doc = publish(owner, org, f"Memo {size}", b"A " * (size // 2), fmt)
        job = ingestion.claim(short=True)
        assert job and job.doc == UUID(doc)
        assert ingestion.ingest_version(job) == "ready"
    drain()


def test_shared_capacity_across_job_types(operator: TestClient) -> None:
    owner, org = organization(operator)
    doc = publish(owner, org, "Report", b"Report")
    drain()
    source = owner.get(org + "/documents/" + doc + "/passages").json()[0]["id"]
    owner.post(
        org + "/search-checks", json={"question": "Report", "passage_id": source}
    ).raise_for_status()
    slot = reserve(owner, start(owner, org, markdown="## Atlas"))
    owner.put(slot + "/file?revision=2", headers=BINARY, content=RAW).raise_for_status()
    owner.put(
        org + "/providers/embedding", json={"provider": "OpenAI", "key": "dedicated"}
    ).raise_for_status()
    owner.put(org + "/embeddings", json={**INDEX, "reindex": True}).raise_for_status()
    changing = index_changes.claim()
    assert changing and not probes.claim() and not attachment_jobs.claim()
    owner.delete(org + "/embeddings/job").raise_for_status()
    checking = attachment_jobs.claim()
    assert checking and not probes.claim()
    attachment_jobs.validate(checking)
    assert probes.process()
    assert owner.get(org + "/search-checks").json()["items"][0]["rank"] == 1


def test_idle_threads_do_not_mask_stalled_reader(tmp_path: Path) -> None:
    stamp = tmp_path / "heartbeat"
    now = time.time()
    ingestion.heartbeat_at(stamp, [now, now - 200, now])
    assert time.time() - stamp.stat().st_mtime > 180
    ingestion.heartbeat_at(stamp, [now, now, now])
    assert time.time() - stamp.stat().st_mtime < 5


def test_two_busy_readers_leave_room_for_small_text_and_chat(
    operator: TestClient, tmp_path: Path
) -> None:
    owner, org = organization(operator)
    configured(owner, org, "fixture")
    author = add(owner, org)
    assign(owner, org, author, [], common=True)
    peer, other = organization(operator)
    first = publish(author, org, "Waiting", pdf("Waiting"), "pdf")
    second = publish(peer, other, "Second", pdf("Other tenant"), "pdf")
    events = {UUID(first): Event(), UUID(second): Event()}
    release = Event()
    stop = Event()
    original = ingestion.read_pages

    def wait(
        job: Job,
        raw: originals.Original,
        policy: CaptureSettings,
        run: recognition.Run | None = None,
    ) -> tuple[list[Chunk], bool, list[int]] | None:
        events[job.doc].set()
        assert release.wait(25)
        return original(job, raw, policy, run)

    heartbeat = tmp_path / "heartbeat"
    with (
        patch.object(ingestion, "read_pages", side_effect=wait),
        ThreadPoolExecutor(1) as pool,
    ):
        worker = pool.submit(ingestion.run, stop=stop, heartbeat=heartbeat)
        try:
            assert all(event.wait(6) for event in events.values())
            assert not worker.done()
            tiny = publish(owner, org, "Service", b"Incident P1 : 15 minutes.")
            deadline = time.monotonic() + 8
            while not owner.get(org + "/documents/" + tiny).json()["published"]:
                assert time.monotonic() < deadline
                time.sleep(0.1)
            assert heartbeat.is_file()
            response = owner.post(
                org + "/answers", json={"question": QUESTION}
            ).raise_for_status()
            turn = response.json()["turns"][0]
            assert "15 minutes" in turn["answer"] and len(turn["citations"]) == 1
            owner.get(org + "/citations/" + turn["citations"][0]).raise_for_status()
            assign(owner, org, author, [])
            with engine.connect() as conn:
                assert (
                    conn.scalar(
                        text(
                            "SELECT count(*) FROM versions WHERE document_id IN (:a,:b) AND state='indexing'"
                        ),
                        {"a": UUID(first), "b": UUID(second)},
                    )
                    == 2
                )
        finally:
            stop.set()
            release.set()
            worker.result(timeout=15)
    assert owner.get(org + "/documents/" + first).json()["published"] is None
    assert peer.get(other + "/documents/" + second).json()["published"] == 1
