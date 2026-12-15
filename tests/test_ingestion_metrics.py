"""Worker measurements belong only to the claimed version and its current contributors."""

import logging
from typing import Any
from unittest.mock import patch
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from service import embeddings, generation, ingestion, parsers
from service.db import engine
from service.errors import Problem
from tests import fixtures
from tests.test_access import add, create, organization
from tests.test_embedding_checkpoints import rows
from tests.test_folders import folder
from tests.test_knowledge import assign, drain, file, publish
from tests.test_providers import INDEX


@pytest.fixture(autouse=True)
def deterministic(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(embeddings, "remote", fixtures.vectors)


def test_parent_memory_is_not_charged_to_the_reader() -> None:
    def measure() -> int:
        samples: list[int] = []
        with parsers.observe_peak(samples.append):
            assert ingestion.extract("txt", b"Atlas")
        return samples[0]

    before = measure()
    unrelated = bytes([71]) * 64 * 1024**2
    after = measure()
    print(
        "TXT reader peak bytes, before and during a larger parent allocation",
        before,
        after,
    )
    assert 0 < before and 0 < after
    assert abs(after - before) < len(unrelated) // 2


def age(doc: str) -> None:
    with engine.begin() as conn:
        conn.execute(
            text(
                "UPDATE versions SET available=clock_timestamp()-interval '10 seconds' WHERE document_id=:doc"
            ),
            {"doc": doc},
        )


def test_attempt_wait_peak_and_safe_log(
    operator: TestClient, caplog: pytest.LogCaptureFixture
) -> None:
    owner, org = organization(operator)
    drain()
    raw = b"Atlas hidden excerpt 573"
    doc = publish(owner, org, "Hidden metrics title 571", raw)
    address = org + "/documents/" + doc + "/versions/1/diagnostic"
    pending = owner.get(address).raise_for_status().json()
    assert (
        pending["processing_id"]
        is pending["wait_ms"]
        is pending["peak_rss_bytes"]
        is None
    )
    age(doc)
    with caplog.at_level(logging.INFO, logger="worker"):
        drain()
    report = owner.get(address).raise_for_status().json()
    assert report["state"] == "ready" and report["wait_ms"] >= 10000
    assert 1024**2 < report["peak_rss_bytes"] < 1024**3
    assert str(UUID(report["processing_id"])) in caplog.text
    for secret in (raw.decode(), pending["title"], "lease="):
        assert secret not in caplog.text
    metrics = owner.get(org + "/ingestion").json()["by_format"][0]
    assert metrics["source_bytes"] == len(raw) and metrics["runs"] == 1
    assert metrics["wait_ms"] == report["wait_ms"]
    assert metrics["peak_rss_bytes"] == report["peak_rss_bytes"]
    assert metrics["processing_ms"] == sum(report["timings_ms"].values())
    assert (
        metrics["passages"] == 1 and metrics["tokens"] == report["embedding"]["tokens"]
    )
    assert metrics["input_bytes"] == len(raw)
    assert metrics["token_gaps"] == int(metrics["tokens"] is None)
    print(
        "TXT bytes, observed parser peak, wait, processing ms",
        len(raw),
        metrics["peak_rss_bytes"],
        metrics["wait_ms"],
        metrics["processing_ms"],
    )


def test_late_parser_cannot_change_the_new_attempt(operator: TestClient) -> None:
    owner, org = organization(operator)
    drain()
    doc = publish(owner, org, "Reader", b"Example")
    path = org + "/documents/" + doc + "/versions/1/diagnostic"
    old = ingestion.claim()
    assert old and old.doc == UUID(doc)
    previous = owner.get(path).json()
    assert previous["processing_id"] != str(old.lease)
    age(doc)
    new = ingestion.claim()
    assert new and new.doc == old.doc
    with pytest.raises(Problem):
        ingestion.record_peak(old, 999999999)
    current = owner.get(path).json()
    assert current["processing_id"] not in (str(new.lease), previous["processing_id"])
    assert current["runs"] == 2 and current["peak_rss_bytes"] is None
    assert current["wait_ms"] >= 10000
    assert ingestion.ingest_version(new) == "ready"
    final = owner.get(path).json()
    assert final["processing_id"] == current["processing_id"]
    assert 0 < final["peak_rss_bytes"] < 999999999
    with pytest.raises(Problem):
        ingestion.record_peak(new, 999999999)


def test_measure_errors_before_pagination_without_crossing_grants(
    operator: TestClient,
) -> None:
    owner, org = organization(operator)
    outsider, other = organization(operator, "Orion")
    author = add(owner, org)
    editor = add(owner, org)
    root = create(owner, org, "branches", "Division")
    team = create(owner, org, "teams", "Atlas", root)
    sibling = create(owner, org, "teams", "Hidden", root)
    assign(owner, org, author, [team])
    assign(owner, org, editor, [sibling])
    parent = folder(author, org, "Operations", team_id=team)
    child = folder(author, org, "Sub", parent, team_id=team)
    failed = publish(
        author, org, "Alpha", b"%PDF-Broken", "pdf", team_id=team, folder_id=child
    )
    live = publish(author, org, "Bravo", b"Visible", team_id=team, folder_id=parent)
    publish(editor, org, "Charlie", b"%PDF-Hidden", "pdf", team_id=sibling)
    publish(outsider, other, "Delta", b"Private", "txt")
    drain()
    route = org + "/ingestion"
    selection = {"folder_id": parent, "recursive": "true", "limit": "1"}
    result = author.get(route, params=selection).raise_for_status().json()
    assert len(result["items"]) == 1
    metrics = result["by_format"]
    assert [(m["format"], m["versions"], m["failed"]) for m in metrics] == [
        ("pdf", 1, 1),
        ("txt", 1, 0),
    ]
    assert metrics[0]["peak_rss_bytes"] > 0 and metrics[0]["tokens"] is None
    assert metrics[0]["source_bytes"] == len(b"%PDF-Broken")
    assert (
        author.get(route, params={**selection, "offset": "200"}).json()["by_format"]
        == metrics
    )
    for filters in [
        {"document_ids": live},
        {"title": "Bra"},
        {"view": "ready"},
        {"recursive": "false"},
    ]:
        assert (
            author.get(route, params={**selection, **filters}).json()["by_format"]
            == metrics[1:]
        )
    assert (
        author.get(route, params={"view": "failed"}).json()["by_format"] == metrics[:1]
    )
    assert author.get(route, params={"title": "absent"}).json()["by_format"] == []
    assert author.get(route, params={"team_id": sibling}).status_code == 404
    assert outsider.get(route).status_code == 404
    assert owner.get(route).json()["by_format"] == []
    assert author.put(
        org + "/library/archive", json={"document_ids": [failed], "archived": True}
    ).is_success
    assert author.get(route).json()["by_format"] == metrics[1:]
    assert author.post(
        org + "/documents/" + live + "/versions",
        json=file(b"# Title\nNext edition", "md"),
    ).is_success
    drain()
    assert [m["format"] for m in author.get(route).json()["by_format"]] == ["md"]
    assign(owner, org, author, [])
    assert author.get(route).json()["by_format"] == []


@pytest.mark.parametrize(
    "usage,expected",
    [(37, 74), (None, None), (-1, None), (True, None), ("37", None), (2**62, None)],
)
def test_provider_reports_are_optional_and_bounded(
    operator: TestClient, usage: object, expected: int | None
) -> None:
    owner, org = organization(operator)
    assert owner.put(
        org + "/providers/embedding", json={"provider": "OpenAI", "key": str(uuid4())}
    ).is_success
    assert owner.put(org + "/embeddings", json=INDEX).is_success
    doc = publish(owner, org, "Support", rows(), "csv")
    calls = 0

    async def report(
        dest: generation.Destination,
        key: str,
        payload: dict[str, Any],
        *,
        limit_bytes: int,
    ) -> dict[str, Any]:
        nonlocal calls
        calls += 1
        data = await fixtures.reply(dest, key, payload, limit_bytes=limit_bytes)
        data["usage"] = {"prompt_tokens": 37 if calls == 1 else usage}
        return data

    with patch.object(generation, "request_provider", report):
        drain()
    item = owner.get(org + "/documents/" + doc + "/versions/1/diagnostic").json()
    assert calls == 2 and item["state"] == "ready"
    assert item["embedding"]["tokens"] == expected
    metrics = owner.get(org + "/ingestion").json()["by_format"][0]
    assert metrics["tokens"] == expected and metrics["token_gaps"] == int(
        expected is None
    )
