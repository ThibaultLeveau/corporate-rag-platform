"""Exercise an actual OCR workload longer than the initial lease on a constrained, disposable CPU."""

import os
import statistics
import subprocess
import sys
import time

import httpx2
from sqlalchemy import text

from service import schemas as s
from service.db import engine
from tests.import_drill import verify_worker
from tests.ocr_drill import long_scan, publish, wait_for_ocr
from tests.recovery import sign_in, wait_for_publication
from tests.test_knowledge import file

PAGES = 96


def duration(worker: str, project: str) -> None:
    base = os.environ["BASE_URL"]
    if (base, os.environ.get("DB_HOST"), os.environ.get("DB_PORT")) != (
        "http://127.0.0.1:18521",
        "127.0.0.1",
        "55484",
    ):
        raise ValueError("Only the disposable measurement stack is supported")
    verify_worker(worker, project)
    url = base + "/api/v1/"
    with (
        httpx2.Client(base_url=url, timeout=12, trust_env=False) as owner,
        httpx2.Client(base_url=url, timeout=12, trust_env=False) as author,
    ):
        org = sign_in(owner, "camille", group="concurrency.")
        assert sign_in(author, "lea", group="concurrency.") == org
        owner.put(
            org + "/capture",
            json={"languages": "fr", "threshold": 1, "page_limit": 100},
        ).raise_for_status()
        team = next(
            t.id
            for t in s.Access.model_validate(
                author.get(org + "/access").raise_for_status().json()
            ).teams
            if t.name == "API"
        )
        item = publish(author, org, team, "Atlas 96")
        path = f"{org}/documents/{item.id}"
        wait_for_publication(author, path, 1)
        raw = long_scan(PAGES)
        # Bound only the already verified throwaway worker. No simulated time, sleeps
        # inside the worker, mocked recognition calls or changes to its lease.
        subprocess.run(
            ["docker", "update", "--cpus", "0.15", worker],
            check=True,
            timeout=10,
            stdout=subprocess.DEVNULL,
        )
        started = time.monotonic()
        author.post(path + "/versions", json=file(raw, "pdf")).raise_for_status()
        wait_for_ocr(worker, item.id)
        small_started = time.monotonic()
        small = publish(author, org, team, "Short")
        small_time = None
        progress = 0
        after_lease = False
        maximum = 0
        params = {"doc": item.id}
        while time.monotonic() - started < 1200:
            with engine.connect() as conn:
                row = conn.execute(
                    text("""SELECT v.state,v.attempts,v.runs,d.published,
                    (v.lease IS NOT NULL AND v.available>clock_timestamp()) AS held,
                    (SELECT count(*) FROM extraction_pages p WHERE (p.org_id,p.document_id,p.version)=(v.org_id,v.document_id,v.number)) AS pages
                    FROM versions v JOIN documents d ON (v.org_id,v.document_id)=(d.org_id,d.id)
                    WHERE document_id=:doc AND number=2"""),
                    params,
                ).one()
                if not small_time and conn.scalar(
                    text("SELECT published=1 FROM documents WHERE id=:doc"),
                    {"doc": small.id},
                ):
                    assert row.published == 1
                    small_time = time.monotonic() - small_started
            elapsed = time.monotonic() - started
            assert row.pages >= progress and row.state not in ("failed", "review")
            if row.pages // 8 > progress // 8:
                print(
                    "Verified pages",
                    row.pages,
                    "seconds",
                    round(elapsed, 2),
                    "runs",
                    row.runs,
                    flush=True,
                )
            progress = row.pages
            maximum = max(maximum, row.attempts)
            if row.published == 2:
                break
            assert row.published == 1
            if row.state == "indexing":
                assert row.held
                if elapsed > 180 and progress < PAGES:
                    after_lease = True
            time.sleep(0.5)
        else:
            raise TimeoutError("long OCR")
        assert (
            after_lease
            and maximum == 1
            and row.runs > 1
            and progress == PAGES
            and small_time
        )
        report = (
            author.get(path + "/versions/2/pages", params={"limit": 100})
            .raise_for_status()
            .json()
        )
        assert (
            report["processed"] == PAGES
            and report["attention"] == 0
            and any(r["reused"] for r in report["items"])
        )
        assert all(r["status"] == "ocr" and r["passages"] == 1 for r in report["items"])
        times = sorted(r["elapsed_ms"] for r in report["items"])
        assert sum(times) > 180000
        with engine.connect() as conn:
            assert conn.scalar(
                text("""SELECT count(*)=:pages AND count(DISTINCT page)=:pages AND bool_and(body LIKE '%15 minutes%')
                FROM passages WHERE document_id=:doc AND version=2"""),
                {**params, "pages": PAGES},
            )
            assert not conn.scalar(
                text(
                    "SELECT 1 FROM extraction_pages WHERE document_id=:doc AND payload IS NOT NULL"
                ),
                params,
            )
        print(
            "Long OCR verified",
            PAGES,
            "seconds",
            round(elapsed, 2),
            "runs",
            row.runs,
            "small_s",
            round(small_time, 2),
            "median_ms",
            statistics.median(times),
            "p95_ms",
            times[91],
            "pages_s",
            round(PAGES / elapsed, 3),
            flush=True,
        )
        for client in (owner, author):
            client.delete("session").raise_for_status()


if __name__ == "__main__":
    duration(sys.argv[1], sys.argv[2])
