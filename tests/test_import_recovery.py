"""Distinguish resumable work from permanent parser failures and stale versions."""

from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from service import embeddings, ingestion
from service.db import engine
from service.errors import Problem
from tests import fixtures
from tests.publications import book
from tests.test_access import add, create, organization
from tests.test_import_preview import staged
from tests.test_knowledge import assign, drain, file


@pytest.fixture(autouse=True)
def deterministic(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(embeddings, "remote", fixtures.vectors)


@pytest.mark.parametrize(
    ("path", "raw", "reason"),
    [
        ("Guide.epub", book(encrypted=True), "encrypted"),
        ("Instructions.pdf", b"%PDF-Broken", "invalid_file"),
    ],
)
def test_permanent_failure_never_reenters_worker(
    operator: TestClient,
    path: str,
    raw: bytes,
    reason: str,
) -> None:
    owner, org = organization(operator)
    batch = staged(owner, org, {path: raw, "Eligible.txt": b"Ready"})
    item = batch + "/items/1"
    doc = (
        org
        + "/documents/"
        + owner.put(item, json={}).raise_for_status().json()["document_id"]
    )
    drain()
    owner.put(batch + "/items/2", json={}).raise_for_status()
    processing = owner.get(batch).raise_for_status().json()
    assert processing["failed"] == 1 and processing["status"] == "processing"
    assert owner.get(batch + "/items").json()["outcome"] == "processing"
    drain()
    result = owner.get(batch).json()
    assert result["ready"] == result["failed"] == 1
    assert result["items"][0]["error"] == reason
    for response in (
        owner.put(item, json={"action": "retry"}),
        owner.post(doc + "/retry?expected_latest=1"),
    ):
        assert (
            response.status_code == 409
            and response.json()["code"] == "new_original_required"
        )
    failure = owner.get(doc + "/versions/1/diagnostic").json()
    assert failure["runs"] == 1
    for record in (
        failure,
        owner.get(doc).json()["latest"],
        result["items"][0],
        owner.get(batch + "/items").json()["items"][0],
    ):
        assert record["retryable"] is False
    assert not ingestion.process()


def test_explicit_cancellation_fences_an_inflight_job_and_allows_targeted_resume(
    operator: TestClient,
) -> None:
    owner, org = organization(operator)
    batch = staged(
        owner,
        org,
        {
            "First.txt": b"First",
            "Second.txt": b"Second",
            "Third.txt": b"Third",
            "Fourth.txt": b"Fourth",
        },
    )
    one, two, three, _ = [batch + f"/items/{n}" for n in range(1, 5)]
    first = owner.put(one, json={}).raise_for_status().json()
    drain()
    second = owner.put(two, json={}).raise_for_status().json()
    job = ingestion.claim()
    assert job and str(job.doc) == second["document_id"]
    ingestion.progress(job, "extraction")
    owner.put(three, json={}).raise_for_status()
    ordinary = owner.post(batch + "/cancel").raise_for_status().json()
    assert ordinary["skipped"] == 1 and ordinary["processing"] == 2
    stop = batch + "/cancel?include_processing=true"
    result = owner.post(stop).raise_for_status().json()
    assert result["processing"] == 0 and result["skipped"] == 3 and result["ready"] == 1
    assert result["items"][1]["error"] == "import_cancelled"
    assert result["items"][1]["retryable"] is True
    assert owner.post(stop).json() == result
    with pytest.raises(Problem):
        ingestion.ingest_version(job)
    assert not ingestion.process()
    report = owner.get(batch + "/items").json()
    assert report["outcome"] == "partial"
    assert report["items"][1]["phase"] == "extraction"
    assert report["items"][1]["retryable"] and not report["items"][3]["retryable"]
    with ThreadPoolExecutor(max_workers=2) as pool:
        states = list(
            pool.map(
                lambda _: (
                    owner.put(two, json={"action": "retry"})
                    .raise_for_status()
                    .json()["state"]
                ),
                range(2),
            )
        )
    assert states == ["pending", "pending"]
    drain()
    final = owner.get(batch).json()
    assert final["ready"] == 2 and final["processing"] == final["failed"] == 0
    assert final["items"][0]["document_id"] == first["document_id"]
    assert owner.put(three, json={"action": "skip"}).json()["state"] == "skipped"
    assert owner.post(stop).json() == final
    with engine.begin() as conn:
        assert (
            conn.scalar(
                text("SELECT count(*) FROM passages WHERE org_id=:org"),
                {"org": job.org},
            )
            == 2
        )
        assert (
            conn.scalar(
                text("SELECT count(*) FROM versions WHERE org_id=:org"),
                {"org": job.org},
            )
            == 3
        )


def test_removing_delegation_fences_cancel_and_newer_versions_survive(
    operator: TestClient,
) -> None:
    owner, org = organization(operator)
    author = add(owner, org)
    team = create(
        owner, org, "teams", "API", create(owner, org, "branches", "Engineering")
    )
    assign(owner, org, author, [team])
    batch = staged(author, org, {"A.txt": b"Alpha"}, team_id=team)
    item = batch + "/items/1"
    initial = author.put(item, json={}).raise_for_status().json()
    doc = org + "/documents/" + initial["document_id"]
    stop = batch + "/cancel?include_processing=true"
    assign(owner, org, author, [])
    assert author.post(stop).status_code == 404
    assert author.put(item, json={"action": "retry"}).status_code == 404
    assert owner.post(stop).status_code == 404
    outsider, other = organization(operator)
    assert outsider.post(stop.replace(org, other)).status_code == 404
    assign(owner, org, author, [team])
    assert (
        author.post(stop).raise_for_status().json()["items"][0]["error"]
        == "import_cancelled"
    )
    author.post(doc + "/versions", json=file(b"Beta")).raise_for_status()
    assert author.post(stop).json()["items"][0]["state"] == "superseded"
    assert author.put(item, json={"action": "retry"}).status_code == 409
    drain()
    assert author.get(doc).json()["published"] == 2
