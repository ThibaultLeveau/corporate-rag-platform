"""Stale text can be compared and kept separately, never used to overwrite a newer draft."""

from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from service import embeddings, generation, quotas
from service.errors import Problem
from tests.test_access import add, organization
from tests.test_articles import attach
from tests.test_folders import folder
from tests.test_knowledge import assign


def conflict(operator: TestClient) -> tuple[TestClient, TestClient, str, str, str, str]:
    owner, org = organization(operator)
    author = add(owner, org)
    assign(owner, org, author, [], common=True)
    target = folder(author, org, "Atlas")
    key = str(uuid4())
    draft = (
        author.post(
            org + "/article-drafts",
            json={"title": "Scope", "folder_id": target},
            headers={"Idempotency-Key": key},
        )
        .raise_for_status()
        .json()
    )
    path = org + "/article-drafts/" + draft["id"]
    digest = attach(author, path)
    author.put(
        path,
        json={
            "title": "Current",
            "revision": 1,
            "markdown": "# Atlas\n\nP1 · 5 minutes\n\nREF-0427",
        },
    ).raise_for_status()
    return owner, author, org, path, digest, key


def test_compare_and_recover_private_copy(operator: TestClient) -> None:
    owner, author, org, path, digest, key = conflict(operator)
    local = {
        "title": "Local",
        "revision": 1,
        "markdown": f"# Atlas\n\nP1 · 15 minutes\n\nREF-0428\n\n![Badge](media/{digest})",
    }
    header = {"Idempotency-Key": key}
    assert author.put(path, json=local).status_code == 409
    assert owner.post(path + "/comparison", json=local).status_code == 404
    assert owner.post(path + "/copies", json=local, headers=header).status_code == 404
    with (
        patch.object(embeddings, "remote") as sent,
        patch.object(generation, "complete") as chat,
    ):
        result = author.post(path + "/comparison", json=local).raise_for_status().json()
        assert result["revision"] == 2
        assert result["title"] == "Current" and "5 minutes" in result["markdown"]
        assert result["local_changes"] and result["stored_changes"]
        assert (
            author.post(path + "/copies", json=local, headers=header).status_code == 409
        )
        body = {**local, "revision": 2}
        with ThreadPoolExecutor(2) as pool:
            first, repeat = list(
                pool.map(
                    lambda _: author.post(path + "/copies", json=body, headers=header),
                    range(2),
                )
            )
        assert first.status_code == repeat.status_code == 201
        assert first.json() == repeat.json()
        copy = first.json()
        assert copy["revision"] == 1 and copy["document_id"] is None
        assert copy["markdown"] == local["markdown"] and copy["title"] == "Local"
        source = author.get(path).json()
        assert source["title"] == "Current" and source["revision"] == 2
        assert source["folder_id"] == copy["folder_id"] and source["folder_id"]
        other = org + "/article-drafts/" + copy["id"]
        assert (
            author.get(path + "/images/" + digest).content
            == author.get(other + "/images/" + digest).raise_for_status().content
        )
        assert (
            owner.get(other).status_code
            == owner.get(other + "/images/" + digest).status_code
            == 404
        )
        assert author.get(org + "/article-drafts").json()["total"] == 2
        assert author.get(org + "/documents").json()["total"] == 0
        assert (
            author.post(
                path + "/copies", json={**body, "title": "Changed"}, headers=header
            ).status_code
            == 409
        )
        sent.assert_not_called()
        chat.assert_not_called()
    author.delete(other + "?revision=1").raise_for_status()
    assert author.post(path + "/copies", json=body, headers=header).status_code == 404
    assert author.get(path + "/images/" + digest).is_success


def test_newer_save_and_revocation_win(operator: TestClient) -> None:
    owner, author, org, path, digest, key = conflict(operator)
    body = {"title": "Local", "revision": 2, "markdown": f"![Draft](media/{digest})"}
    header = {"Idempotency-Key": key}
    author.put(path, json={**body, "title": "Third"}).raise_for_status()
    assert author.post(path + "/copies", json=body, headers=header).status_code == 409
    body["revision"] = 3
    copy = (
        author.post(path + "/copies", json=body, headers=header)
        .raise_for_status()
        .json()
    )
    assign(owner, org, author, [])
    for url in (path + "/comparison", path + "/copies"):
        denied = author.post(url, json=body, headers=header)
        assert (
            denied.status_code == 404
            and "Third" not in denied.text
            and digest not in denied.text
        )
    assert (
        author.get(
            org + "/article-drafts/" + copy["id"] + "/images/" + digest
        ).status_code
        == 404
    )


@pytest.mark.parametrize("reason", ["missing", "quota"])
def test_failed_copy_is_atomic(operator: TestClient, reason: str) -> None:
    _, author, org, path, digest, key = conflict(operator)
    header = {"Idempotency-Key": key}
    body = {"title": "Local", "revision": 2, "markdown": f"![Draft](media/{digest})"}
    if reason == "missing":
        bad = {**body, "markdown": f"![Other](media/{'0' * 64})"}
        assert (
            author.post(path + "/copies", json=bad, headers=header).status_code == 404
        )
    else:
        with patch.object(
            quotas, "reserve", side_effect=[None, Problem("storage_limit", 409)]
        ):
            assert (
                author.post(path + "/copies", json=body, headers=header).status_code
                == 409
            )
    assert author.get(org + "/article-drafts").json()["total"] == 1
    assert author.post(path + "/copies", json=body, headers=header).status_code == 201


def test_bounded_comparison_covers_unicode_and_long_inputs(
    operator: TestClient,
) -> None:
    _, author, _, path, _, _ = conflict(operator)
    old = "✅ Atlas\n" + "L\n" * 56000 + "5 minutes"
    new = old.replace("5 minutes", "15 minutes")
    author.put(
        path, json={"title": "Server", "revision": 2, "markdown": old}
    ).raise_for_status()
    compared = (
        author.post(
            path + "/comparison",
            json={"title": "Local", "revision": 2, "markdown": new},
        )
        .raise_for_status()
        .json()
    )
    ranges = compared["local_changes"]
    assert ranges == [{"start": len(old) - 9, "end": len(old) - 8}]
    assert new[ranges[0]["start"] : ranges[0]["end"]] == "1"
    assert not compared["stored_changes"]
