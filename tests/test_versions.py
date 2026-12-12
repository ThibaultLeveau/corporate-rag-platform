"""An old publication is available only through contributor workflows."""

from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from service import embeddings, generation, ingestion, library
from service.db import engine
from service.errors import Problem
from tests import fixtures
from tests.test_access import add, create, organization, profile
from tests.test_knowledge import QUESTION, assign, configured, drain, file, publish

ORIGINAL = (
    b"# Incident\nP1 : 15 minutes.\n# Contacts\nAnnuaire\n# Outdated\nRetire this"
)
REPLACEMENT = b"# Incident\nP1 : 35 minutes.\n# Contacts\nAnnuaire\n# Outdated\nRetire this\n# Shift\nCall 24/7"


@pytest.fixture(autouse=True)
def deterministic(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(embeddings, "remote", fixtures.vectors)
    monkeypatch.setattr(generation, "request_provider", fixtures.reply)


def test_compare_and_restore_does_not_republish_history(operator: TestClient) -> None:
    owner, org = organization(operator)
    configured(owner, org, "fixture")
    doc = publish(owner, org, "Policy", ORIGINAL, "md")
    drain()
    url = org + "/documents/" + doc
    versions = url + "/versions"
    query = {"question": QUESTION, "document_ids": [doc]}
    first = owner.post(org + "/answers", json=query).json()
    old = org + "/citations/" + first["turns"][0]["citations"][0]
    assert owner.get(old).is_success
    with patch.object(embeddings, "encode", wraps=embeddings.encode) as encode:
        assert owner.post(versions, json=file(REPLACEMENT, "md")).is_success
        drain()
        encode.assert_called_once()
        assert encode.call_args.args[-1] == [
            "# Incident\nP1 : 35 minutes.",
            "# Shift\nCall 24/7",
        ]
    history = owner.get(versions).json()
    assert history[0]["passage_count"] == 4 and history[0]["reused_count"] == 2
    assert history[1]["passage_count"] == 3 and history[1]["reused_count"] == 0
    assert owner.get(old).status_code == 404
    assert owner.get(versions + "/1/file").status_code == 404
    diff = versions + "/1/compare"
    result = owner.get(diff, params={"against": 2, "limit": 1})
    assert result.is_success
    report = result.json()
    assert report["total"] == 2
    assert [report[k] for k in ("added", "removed", "changed", "unchanged")] == [
        1,
        0,
        1,
        2,
    ]
    (change,) = report["items"]
    assert change["kind"] == "changed"
    assert change["before"]["section"] == "Incident"
    assert "15 minutes" in change["before"]["body"]
    assert "35 minutes" in change["after"]["body"]
    item = owner.get(diff, params={"against": 2, "offset": 1}).json()["items"][0]
    assert item["kind"] == "added" and item["before"] is None
    assert item["after"]["position"] == 4
    reverse = owner.get(versions + "/2/compare?against=1&changes_only=false").json()
    assert reverse["total"] == 4 and reverse["removed"] == 1
    assert owner.get(diff + "?against=1").status_code == 422
    assert owner.get(diff + "?against=8").status_code == 404
    restore = versions + "/1/restore"
    assert (
        owner.post(versions + "/2/restore", json={"expected_latest": 2}).status_code
        == 409
    )
    assert owner.post(restore, json={"expected_latest": 1}).status_code == 409
    with ThreadPoolExecutor(2) as pool:
        results = list(
            pool.map(
                lambda _: owner.post(restore, json={"expected_latest": 2}).status_code,
                range(2),
            )
        )
        assert sorted(results) == [202, 409]
    waiting = owner.get(url).json()
    assert waiting["published"] == 2 and waiting["latest"]["restored_from"] == 1
    assert owner.get(versions + "/2/file").content == REPLACEMENT
    assert (
        "35 minutes"
        in owner.post(org + "/answers", json=query).json()["turns"][0]["answer"]
    )
    with patch.object(embeddings, "encode") as encode:
        drain()
        encode.assert_not_called()
    last = owner.get(url).json()
    assert last["published"] == last["latest"]["number"] == 3
    assert last["latest"]["reused_count"] == 3
    assert owner.get(versions + "/3/file").content == ORIGINAL
    assert owner.get(versions + "/1/file").status_code == 404
    assert owner.get(versions + "/2/file").status_code == 404
    assert owner.get(diff + "?against=3").json()["total"] == 0
    assert owner.get(old).status_code == 404
    assert not owner.get(org + "/conversations").json()
    final = owner.post(org + "/answers", json=query).json()["turns"][0]
    assert "15 minutes" in final["answer"]
    assert owner.get(org + "/citations/" + final["citations"][0]).json()["version"] == 3
    with engine.connect() as conn:
        keys = conn.scalars(
            text("SELECT storage FROM versions WHERE document_id=:doc"), {"doc": doc}
        ).all()
    assert len(set(keys)) == 3
    assert owner.delete(url).is_success
    while ingestion.purge():
        pass
    assert all(not (library.FILES / str(key)).exists() for key in keys)


def test_history_is_contributor_only_and_revocation_stops_restore(
    operator: TestClient,
) -> None:
    owner, org = organization(operator)
    outside, foreign = organization(operator, "Outside")
    author = add(owner, org)
    reader = add(owner, org)
    root = create(owner, org, "branches", "Platform")
    api = create(owner, org, "teams", "API", root)
    sibling = create(owner, org, "teams", "Network", root)
    assign(owner, org, author, [api])
    assign(owner, org, owner, [sibling], role="owner")
    assert owner.put(
        org + "/members/" + profile(reader)["id"],
        json={"teams": [api], "grants": {}, "role": "member", "active": True},
    ).is_success
    doc = publish(author, org, "Policy", ORIGINAL, "md", team_id=api)
    drain()
    versions = f"/documents/{doc}/versions"
    assert author.post(org + versions, json=file(REPLACEMENT, "md")).is_success
    drain()
    for client, base, status in [
        (reader, org, 403),
        (owner, org, 404),
        (outside, foreign, 404),
        (outside, org, 404),
    ]:
        result = client.get(base + versions + "/1/compare?against=2")
        assert result.status_code == status and "15 minutes" not in result.text
        assert (
            client.post(
                base + versions + "/1/restore", json={"expected_latest": 2}
            ).status_code
            == status
        )
    assert reader.get(org + versions + "/2/file").is_success
    assert author.post(
        org + versions + "/1/restore", json={"expected_latest": 2}
    ).is_success
    job = ingestion.claim()
    assert job
    assign(owner, org, author, [])
    with patch.object(embeddings, "encode") as sent, pytest.raises(Problem):
        ingestion.ingest_version(job)
    sent.assert_not_called()
    assert author.get(org + versions + "/1/compare?against=2").status_code == 404
    assert reader.get(org + versions + "/2/file").content == REPLACEMENT
    assign(owner, org, author, [api])
    assert author.delete(org + "/documents/" + doc).is_success
    assert ingestion.purge()


def test_restore_refuses_corruption_failure_and_concurrent_work(
    operator: TestClient,
) -> None:
    owner, org = organization(operator)
    doc = publish(owner, org, "Original", b"old")
    drain()
    versions = f"{org}/documents/{doc}/versions"
    assert owner.post(versions, json=file(b"new")).is_success
    drain()
    assert owner.post(versions, json=file(b"  ")).is_success
    restore = versions + "/1/restore"
    assert owner.post(restore, json={"expected_latest": 3}).status_code == 409
    drain()
    assert (
        owner.post(versions + "/3/restore", json={"expected_latest": 3}).status_code
        == 404
    )
    assert owner.get(versions + "/3/compare?against=2").status_code == 404
    with engine.connect() as conn:
        key = conn.scalar(
            text("SELECT storage FROM versions WHERE document_id=:doc AND number=1"),
            {"doc": doc},
        )
    (library.FILES / str(key)).write_bytes(b"bad")
    result = owner.post(restore, json={"expected_latest": 3})
    assert result.status_code == 503 and result.json() == {"code": "integrity_failed"}
    assert owner.get(versions + "/2/file").content == b"new"
    assert len(owner.get(versions).json()) == 3
    assert owner.delete(org + "/documents/" + doc).is_success
    assert ingestion.purge()


def test_vector_reuse_is_local_to_document_and_model(operator: TestClient) -> None:
    owner, org = organization(operator)
    raw = b"# Same\nP1\n# Same\nP1"
    one = publish(owner, org, "One", raw, "md")
    drain()
    with patch.object(embeddings, "encode", wraps=embeddings.encode) as sent:
        publish(owner, org, "Two", raw, "md")
        drain()
        sent.assert_called_once()
        assert sent.call_args.args[-1] == ["# Same\nP1"]
    url = f"{org}/documents/{one}"
    with engine.begin() as conn:
        conn.execute(
            text("UPDATE versions SET profile='legacy' WHERE document_id=:doc"),
            {"doc": one},
        )
    with patch.object(embeddings, "encode", wraps=embeddings.encode) as sent:
        assert owner.post(url + "/versions", json=file(raw, "md")).is_success
        drain()
        sent.assert_called_once()
    latest = owner.get(url).json()["latest"]
    assert latest["passage_count"] == 2 and latest["reused_count"] == 1
    assert len(owner.get(url + "/passages").json()) == 2
