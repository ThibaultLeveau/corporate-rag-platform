"""Review a publication without quietly replacing it or re-extracting its pages."""

from concurrent.futures import ThreadPoolExecutor
from typing import Any
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from service import embeddings, generation, ingestion, library, page_jobs, quotas
from service.db import engine
from service.errors import Problem
from service.main import app
from tests import fixtures
from tests.test_access import organization
from tests.test_corrections import CHANGE, receipt
from tests.test_knowledge import QUESTION, assign, configured, drain, file, publish
from tests.test_recognitions import draft, key


@pytest.fixture(autouse=True)
def deterministic(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(embeddings, "remote", fixtures.vectors)
    monkeypatch.setattr(generation, "request_provider", fixtures.reply)


def test_contract_exposes_only_authenticated_creation() -> None:
    route = app.openapi()["paths"][
        "/api/v1/organizations/{org_id}/documents/{document_id}/versions/{version}/review-copy"
    ]
    assert set(route) == {"post"}
    operation = route["post"]
    assert any(
        p["name"] == "Idempotency-Key" and p["required"]
        for p in operation["parameters"]
    )
    assert "Location" in operation["responses"]["202"]["headers"]


def active(operator: TestClient) -> tuple[TestClient, TestClient, TestClient, str, str]:
    owner, author, editor, org, version = draft(operator)
    configured(owner, org, "atlas")
    author.post(
        version + "/review",
        json={"revision": 2, "action": "approve", "excluded_pages": [1, 4]},
    ).raise_for_status()
    drain()
    return owner, author, editor, org, version


def test_private_copy_preserves_exclusions_edits_and_old_source(
    operator: TestClient,
) -> None:
    owner, author, editor, org, version = active(operator)
    doc = version.split("/versions")[0]
    target = doc + "/versions/3"
    create = version + "/review-copy"
    data = {"expected_latest": 2}
    headers = key()
    assert author.get(version + "/diagnostic").json()["can_open_review"]
    assert author.post(version + "/restore", json=data).status_code == 409
    assert author.post(create, json=data).status_code == 422
    assert owner.post(create, json=data, headers=headers).status_code == 404
    assert (
        editor.post(create, json={"expected_latest": 1}, headers=headers).status_code
        == 409
    )
    raw = author.get(version + "/file?original=true").raise_for_status().content
    selection = {"question": QUESTION, "document_ids": [doc.split("/")[-1]]}

    def answer() -> dict[str, Any]:
        return dict(
            author.post(org + "/answers", json=selection)
            .raise_for_status()
            .json()["turns"][0]
        )

    before = answer()
    citation = org + "/citations/" + before["citations"][0]
    assert "15 minutes" in before["answer"] and author.get(citation).json()["page"] == 2
    with ThreadPoolExecutor(2) as pool:
        copies = list(
            pool.map(
                lambda _i: editor.post(create, json=data, headers=headers), range(2)
            )
        )
    assert all(
        c.status_code == 202
        and c.headers["Location"] == target + "/diagnostic"
        and c.json()["version"] == 3
        for c in copies
    )
    assert author.post(create, json=data, headers=headers).status_code == 409
    assert (
        editor.post(create, json={"expected_latest": 3}, headers=headers).status_code
        == 409
    )
    assert editor.post(create, json=data, headers=key()).status_code == 409
    assert not author.get(version + "/diagnostic").json()["can_open_review"]
    with (
        patch.object(page_jobs, "parse_page") as parse,
        patch.object(embeddings, "remote") as vector,
        patch.object(generation, "complete") as chat,
    ):
        drain()
        parse.assert_not_called()
        vector.assert_not_called()
        chat.assert_not_called()
    report = author.get(target + "/pages").raise_for_status().json()
    assert report["total"] == 4 and all(item["reused"] for item in report["items"])
    pending = editor.get(target + "/review").raise_for_status().json()
    assert pending["excluded_pages"] == [1, 4]
    assert pending["items"][0]["chunk"]["body"] == "P1 sous 15 minutes"
    assert pending["items"][0]["chunk"]["location"]["corrected"]
    assert not pending["has_corrections"]
    assert author.get(version + "/corrections").json()["total"] == 1
    assert owner.get(target + "/review").status_code == 404
    assert owner.get(target + "/regions/1").status_code == 404
    assert editor.get(target + "/file?original=true").status_code == 404
    assert (
        editor.get(target + "/regions/1").content
        == author.get(version + "/regions/1").content
    )
    editor.post(
        target + "/review",
        json={**CHANGE, "revision": pending["revision"], "body": "P1 sous 5 minutes"},
    ).raise_for_status()
    rev = pending["revision"] + 1
    assert (
        editor.post(
            target + "/review", json={"action": "approve", "revision": rev}
        ).status_code
        == 409
    )
    assert "15 minutes" in answer()["answer"]
    assert author.get(citation).json()["version"] == 2
    editor.post(
        target + "/review",
        json={"action": "approve", "revision": rev, "excluded_pages": [1, 4]},
    ).raise_for_status()
    with patch.object(
        embeddings, "remote", side_effect=Problem("embedding_missing", 503)
    ):
        drain()
    assert "15 minutes" in answer()["answer"]
    assert author.get(version + "/file?original=true").content == raw
    assert editor.get(doc).json()["latest"]["state"] == "failed"
    editor.post(doc + "/retry").raise_for_status()
    new = editor.get(target + "/review").json()
    assert new["items"][0]["chunk"]["body"] == "P1 sous 5 minutes"
    editor.post(
        target + "/review",
        json={
            "action": "approve",
            "revision": new["revision"],
            "excluded_pages": [1, 4],
        },
    ).raise_for_status()
    with patch.object(page_jobs, "parse_page") as parse:
        drain()
        parse.assert_not_called()
    assert editor.get(target + "/file?original=true").content == raw
    assert author.get(citation).status_code == 404
    latest = answer()
    assert "5 minutes" in latest["answer"] and "15 minutes" not in latest["answer"]
    assert (
        author.get(org + "/citations/" + latest["citations"][0]).json()["version"] == 3
    )
    assert editor.post(create, json=data, headers=headers).json()["version"] == 3
    assert editor.get(target + "/corrections").json()["total"] == 1
    editor.delete(doc).raise_for_status()
    with engine.begin() as conn:
        assert not conn.scalar(
            # Other tests can keep their own review copies. Deleting this
            # document must remove all of its versions and its receipt.
            text(
                "SELECT 1 FROM versions WHERE document_id=:doc OR review_copy_id=:receipt"
            ),
            {"doc": doc.rsplit("/", 1)[1], "receipt": copies[0].json()["id"]},
        )


@pytest.mark.parametrize(
    "event", ["delete", "revoke", "lease", "reject", "quota", "tamper", "supersede"]
)
def test_failed_copy_cannot_replace_the_source(
    operator: TestClient, event: str
) -> None:
    owner, author, editor, org, version = active(operator)
    doc = version.split("/versions")[0]
    target = doc + "/versions/3"
    headers = key()

    def start() -> int:
        return editor.post(
            version + "/review-copy", json={"expected_latest": 2}, headers=headers
        ).status_code

    if event == "quota":
        with patch.object(quotas, "reserve", side_effect=Problem("storage_limit", 409)):
            assert start() == 409
        assert editor.get(doc).json()["latest"]["number"] == 2
    if event == "tamper":
        with engine.begin() as conn:
            storage = conn.scalar(
                text(
                    "SELECT storage FROM versions WHERE document_id=:doc AND number=2"
                ),
                {"doc": doc.split("/")[-1]},
            )
        # The recovery drill later snapshots this same test database and volume.
        path = library.FILES / str(storage)
        pristine = path.read_bytes()
        try:
            path.write_bytes(b"corrupt")
            assert start() == 503
            assert editor.get(doc).json()["latest"]["number"] == 2
        finally:
            path.write_bytes(pristine)
        assert (
            editor.get(version + "/file?original=true").raise_for_status().content
            == pristine
        )
        return
    assert start() == 202
    job = ingestion.claim()
    assert job and job.number == 3
    if event == "delete":
        author.delete(doc).raise_for_status()
    elif event == "revoke":
        assign(owner, org, editor, [])
        assert start() == 404
    elif event == "lease":
        with engine.begin() as conn:
            conn.execute(
                text(
                    "UPDATE versions SET available=clock_timestamp() WHERE lease=:lease"
                ),
                job.model_dump(),
            )
    elif event == "supersede":
        author.post(doc + "/versions", json=file(b"New")).raise_for_status()
    if event in ("delete", "revoke", "lease", "supersede"):
        with pytest.raises(Problem):
            ingestion.ingest_version(job)
        assert editor.get(target + "/review").status_code == 404
    else:
        assert ingestion.ingest_version(job) == "review"
        editor.post(
            target + "/review", json={"action": "reject", "revision": 1}
        ).raise_for_status()
    if event != "delete":
        assert author.get(doc).json()["published"] == 2
        assert author.get(version + "/file?original=true").is_success


def test_uncorrected_image_can_be_reviewed_without_repeating_ocr(
    operator: TestClient,
) -> None:
    owner, org = organization(operator)
    path = receipt(owner, org)
    owner.post(
        path + "/versions/1/review", json={"action": "approve", "revision": 1}
    ).raise_for_status()
    drain()
    owner.put(org + "/capture", json={"threshold": 1}).raise_for_status()
    create = path + "/versions/1/review-copy"
    headers = key()
    owner.post(create, json={"expected_latest": 1}, headers=headers).raise_for_status()
    with (
        patch.object(page_jobs, "parse_image") as parser,
        patch.object(embeddings, "remote") as encode,
    ):
        drain()
        assert owner.get(path).json()["latest"]["details"]["state"] == "review"
        owner.post(
            path + "/versions/2/review", json={"action": "approve", "revision": 1}
        ).raise_for_status()
        drain()
        parser.assert_not_called()
        encode.assert_not_called()
    assert owner.get(path).json()["latest"]["reused_count"] == 1
    other = org + "/documents/" + publish(owner, org, "Text", b"Not an image")
    drain()
    assert not owner.get(other + "/versions/1/diagnostic").json()["can_open_review"]
    assert (
        owner.post(
            other + "/versions/1/review-copy",
            json={"expected_latest": 1},
            headers=key(),
        ).status_code
        == 422
    )
    assert (
        owner.post(
            other + "/versions/1/review-copy",
            json={"expected_latest": 1},
            headers=headers,
        ).status_code
        == 409
    )
