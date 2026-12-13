"""Initial editor save and templates need only a contributor, never a provider."""

from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from service import embeddings, generation, ingestion
from service.db import engine
from tests.test_access import add, create, organization
from tests.test_folders import folder
from tests.test_knowledge import assign


def key() -> dict[str, str]:
    return {"Idempotency-Key": str(uuid4())}


@pytest.mark.parametrize("language,example", [("fr", "Procédure"), ("en", "Procedure")])
def test_local_templates(operator: TestClient, language: str, example: str) -> None:
    owner, org = organization(operator)
    author = add(owner, org)
    path = org + "/article-templates"
    assert author.get(path + "?language=" + language).status_code == 403
    team = create(
        owner, org, "teams", "Atlas", create(owner, org, "branches", "Platform")
    )
    assign(owner, org, author, [team])
    dest = folder(author, org, "Playbooks", team_id=team)
    assert author.get(path + "?language=de").status_code == 422
    with (
        patch.object(embeddings, "remote") as sent,
        patch.object(generation, "complete") as chat,
    ):
        templates = author.get(path + "?language=" + language).raise_for_status().json()
        assert [x["id"] for x in templates] == ["blank", "procedure", "faq", "incident"]
        assert templates[1]["title"] == example
        assert templates[0]["markdown"] == ""
        for item in templates:
            if item["id"] != "blank":
                assert "## " in item["markdown"]
            data = {
                "title": item["title"],
                "markdown": item["markdown"],
                "team_id": team,
                "folder_id": dest,
            }
            draft = (
                author.post(org + "/article-drafts", json=data, headers=key())
                .raise_for_status()
                .json()
            )
            assert draft["revision"] == 1 and draft["markdown"] == item["markdown"]
            assert draft["folder_id"] == dest and draft["team_id"] == team
            url = org + "/article-drafts/" + draft["id"]
            assert author.get(url).json() == draft
            assert owner.get(url).status_code == 404
            assert (
                author.put(
                    url, json={"title": "New", "revision": 1, "markdown": "New"}
                ).json()["revision"]
                == 2
            )
        listing = author.get(org + "/article-drafts").json()
        assert listing["total"] == 4 and all(
            "markdown" not in d for d in listing["items"]
        )
        assert owner.get(org + "/article-drafts").json()["total"] == 0
        assert not ingestion.process()
        sent.assert_not_called()
        chat.assert_not_called()
    assign(owner, org, author, [])
    assert author.get(path + "?language=" + language).status_code == 403


def test_replay_does_not_duplicate_overwrite_or_revive(operator: TestClient) -> None:
    owner, org = organization(operator)
    author = add(owner, org)
    assign(owner, org, author, [], common=True)
    path = org + "/article-drafts"
    header = key()
    data = {"title": "Index", "markdown": "Private first text"}
    with ThreadPoolExecutor(2) as pool:
        a, b = list(
            pool.map(lambda _: author.post(path, json=data, headers=header), range(2))
        )
    assert a.status_code == b.status_code == 201
    assert a.json() == b.json()
    draft = a.json()
    assert author.get(path).json()["total"] == 1
    assert (
        author.post(path, headers=header, json={**data, "markdown": "Else"}).status_code
        == 409
    )
    other = owner.post(path, json=data, headers=header).raise_for_status().json()
    assert other["id"] != draft["id"]
    url = path + "/" + draft["id"]
    edited = (
        author.put(
            url,
            json={"revision": 1, "title": "Edited", "markdown": "Private second text"},
        )
        .raise_for_status()
        .json()
    )
    assert author.post(path, json=data, headers=header).json() == edited
    assign(owner, org, author, [])
    denied = author.post(path, json=data, headers=header)
    assert denied.status_code in {403, 404} and "Edited" not in denied.text
    assign(owner, org, author, [], common=True)
    author.delete(url + "?revision=2").raise_for_status()
    assert author.post(path, json=data, headers=header).status_code == 404
    assert author.get(path).json()["total"] == 0
    with engine.begin() as conn:
        assert conn.scalar(
            text(
                "SELECT draft_id IS NULL FROM draft_creations WHERE org_id=:org AND request_id=:key AND draft_id IS NULL"
            ),
            {"org": org.split("/")[-1], "key": header["Idempotency-Key"]},
        )
    assert author.post(path, json=data, headers=key()).json()["id"] != draft["id"]


def test_publish_consumes_creation_key_and_preserves_legacy_body(
    operator: TestClient,
) -> None:
    owner, org = organization(operator)
    path = org + "/article-drafts"
    assert owner.post(path, json={"title": "Legacy"}).json()["markdown"] == ""
    data = {
        "title": "Runbook",
        "markdown": "## Atlas\n\nP1 response within 15 minutes.",
    }
    header = key()
    draft = owner.post(path, headers=header, json=data).raise_for_status().json()
    result = owner.post(path + "/" + draft["id"] + "/publish", json={"revision": 1})
    assert result.status_code == 202
    assert owner.post(path, headers=header, json=data).status_code == 404
    owner.delete(org + "/documents/" + result.json()["id"]).raise_for_status()
    assert owner.get(path).json()["total"] == 1


def test_invalid_body_and_destination(operator: TestClient) -> None:
    owner, org = organization(operator)
    author = add(owner, org)
    team = create(
        owner, org, "teams", "Atlas", create(owner, org, "branches", "Division")
    )
    private = folder(owner, org, "Common")
    assign(owner, org, author, [team])
    data = {"title": "Secret", "team_id": team}
    path = org + "/article-drafts"
    for content in ("x" * 120001, "NUL\x00"):
        assert (
            author.post(
                path, json={**data, "markdown": content}, headers=key()
            ).status_code
            == 422
        )
    assert (
        author.post(
            path, json={**data, "folder_id": private, "markdown": "Test"}, headers=key()
        ).status_code
        == 404
    )
    assert author.get(path).json()["total"] == 0
