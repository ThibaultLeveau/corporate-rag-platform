"""An inline illustration is a private resource scoped to the current author and revision."""

import json
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from service import articles, embeddings, generation
from service.db import engine
from tests import fixtures
from tests.test_access import add, organization
from tests.test_articles import illustration, start
from tests.test_knowledge import assign, configured, drain

ALT = "Atlas · Incident P1 · 15 minutes"


def test_versioned_paste_and_private_image(
    operator: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    owner, org = organization(operator)
    author, reader = add(owner, org), add(owner, org)
    assign(owner, org, author, [], common=True)
    path = start(author, org)
    images = path + "/images"
    upload = {**illustration(), "revision": 1, "alternative": ALT}
    with patch.object(embeddings, "embed") as sent:
        result = author.post(images, json=upload)
        assert result.status_code == 201
        data = result.json()
        digest = data["sha256"]
        alt = f"![{ALT}](media/{digest})"
        assert data["markdown"] == alt
        assert author.post(images, json=upload).json() == data
        assert author.post(images, json=illustration()).json() == {"sha256": digest}
        assert author.get(path).json()["markdown"] == ""
        assert author.get(org + "/documents").json()["total"] == 0
        with engine.begin() as conn:
            assert (
                conn.scalar(
                    text("SELECT count(*) FROM draft_images WHERE draft_id=:id"),
                    {"id": path.split("/")[-1]},
                )
                == 1
            )
        sent.assert_not_called()
    original = images + "/" + digest
    for other in (reader, owner, operator):
        assert other.get(original).status_code == 404
        assert other.post(images, json=upload).status_code == 404
    author.put(
        path, json={"title": "Support", "markdown": alt, "revision": 1}
    ).raise_for_status()
    assert author.post(images, json=upload).status_code == 409
    configured(owner, org, "atlas")
    monkeypatch.setattr(generation, "request_provider", fixtures.reply)
    monkeypatch.setattr(embeddings, "remote", fixtures.vectors)
    with patch.object(embeddings, "embed", wraps=embeddings.embed) as embed:
        created = (
            author.post(path + "/publish", json={"revision": 2})
            .raise_for_status()
            .json()
        )
        assert author.get(original).status_code == 404
        drain()
        payload = str(embed.call_args_list)
        assert ALT in payload and digest not in payload and "base64" not in payload
    doc = org + "/documents/" + created["id"]
    saved = doc + "/versions/1/article"
    assert reader.get(saved).json()["markdown"] == alt
    assert reader.get(saved + "/images/" + digest).content.startswith(b"\x89PNG")
    with patch.object(generation, "complete", wraps=generation.complete) as outbound:
        turn = (
            reader.post(
                org + "/answers", json={"question": "Quel délai pour un incident P1 ?"}
            )
            .raise_for_status()
            .json()["turns"][0]
        )
        prompt = json.loads(outbound.call_args.args[-1])
        assert (
            ALT in str(prompt)
            and digest not in str(prompt)
            and "base64" not in str(prompt)
        )
    assert "15 minutes" in turn["answer"]
    source = (
        reader.get(org + "/citations/" + turn["citations"][0]).raise_for_status().json()
    )
    assert (
        source["body"] == ALT
        and source["origin"]["article_block_id"]
        == reader.get(saved).json()["structure"]["blocks"][0]["id"]
    )
    owner.delete(doc).raise_for_status()
    assert reader.get(saved + "/images/" + digest).status_code == 404


def test_recheck_before_retaining_a_pasted_image(operator: TestClient) -> None:
    owner, org = organization(operator)
    author = add(owner, org)
    assign(owner, org, author, [], common=True)
    path = start(author, org)
    upload = {**illustration(), "revision": 1, "alternative": ALT}
    images = path + "/images"
    normalize = articles.normalized

    def changed(data: articles.ArticleImage) -> bytes:
        author.put(
            path, json={"title": "Support", "markdown": "Other", "revision": 1}
        ).raise_for_status()
        return normalize(data)

    with patch.object(articles, "normalized", side_effect=changed):
        assert author.post(images, json=upload).status_code == 409

    def revoke(data: articles.ArticleImage) -> bytes:
        assign(owner, org, author, [])
        return normalize(data)

    with patch.object(articles, "normalized", side_effect=revoke):
        assert author.post(images, json={**upload, "revision": 2}).status_code == 404
    with engine.begin() as conn:
        assert not conn.scalar(
            text("SELECT 1 FROM draft_images WHERE draft_id=:id"),
            {"id": path.split("/")[-1]},
        )
    assign(owner, org, author, [], common=True)
    image = (
        author.post(images, json={**upload, "revision": 2}).raise_for_status().json()
    )
    author.delete(path + "?revision=2").raise_for_status()
    assert author.get(images + "/" + image["sha256"]).status_code == 404


def test_bad_description_and_disguised_picture(operator: TestClient) -> None:
    owner, org = organization(operator)
    path = start(owner, org) + "/images"
    image = illustration()
    for alt in (
        "",
        " ",
        "x" * 161,
        "End]",
        "[start",
        "missing\\",
        "a\nb",
        "<html>",
        "x\x00",
    ):
        assert (
            owner.post(
                path, json={**image, "revision": 1, "alternative": alt}
            ).status_code
            == 422
        )
    for fields in (
        {"alternative": ALT},
        {"revision": 1},
        {"revision": 1, "alternative": ALT, "format": "webp"},
    ):
        assert owner.post(path, json={**image, **fields}).status_code == 422
