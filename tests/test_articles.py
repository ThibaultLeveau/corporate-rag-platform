"""Verify author-only working copies, portable originals and version isolation."""

import hashlib
import io
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from PIL import Image, PngImagePlugin

from service import embeddings, generation, ingestion
from service.blocks import Chunk
from tests import fixtures
from tests.test_access import add, create, organization
from tests.test_folders import folder
from tests.test_knowledge import QUESTION, assign, configured, drain, file


@pytest.fixture(autouse=True)
def deterministic(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(embeddings, "remote", fixtures.vectors)
    monkeypatch.setattr(generation, "request_provider", fixtures.reply)


def illustration() -> dict[str, str]:
    out = io.BytesIO()
    metadata = PngImagePlugin.PngInfo()
    metadata.add_text("author", "PRIVATE_AUTHOR")
    Image.new("RGB", (64, 48), "teal").save(out, "PNG", pnginfo=metadata)
    data = out.getvalue()
    return {**file(data, "png"), "sha256": hashlib.sha256(data).hexdigest()}


def start(client: TestClient, org: str, **scope: str) -> str:
    path = org + "/article-drafts"
    reply = client.post(path, json={"title": "Support", **scope})
    assert reply.status_code == 201, reply.text
    return path + "/" + str(reply.json()["id"])


def attach(client: TestClient, path: str) -> str:
    result = client.post(path + "/images", json=illustration())
    assert result.status_code == 201, result.text
    return str(result.json()["sha256"])


def submit(client: TestClient, path: str, markdown: str, revision: int = 1) -> str:
    result = client.put(
        path, json={"title": "Support", "markdown": markdown, "revision": revision}
    )
    assert result.is_success, result.text
    published = client.post(path + "/publish", json={"revision": revision + 1})
    assert published.status_code == 202, published.text
    assert published.json()["article"]
    return str(published.json()["id"])


def test_article_publication_and_restore(
    operator: TestClient, caplog: pytest.LogCaptureFixture
) -> None:
    owner, org = organization(operator)
    configured(owner, org, "fixture")
    author = add(owner, org)
    reader = add(owner, org)
    assign(owner, org, author, [], common=True)
    root = folder(author, org, "Service")
    draft = start(author, org, folder_id=root)
    digest = attach(author, draft)
    assert attach(author, draft) == digest
    image_path = draft + "/images/" + digest
    preview = author.get(image_path)
    assert (
        preview.headers["content-type"] == "image/png"
        and b"PRIVATE_AUTHOR" not in preview.content
    )
    assert hashlib.sha256(preview.content).hexdigest() == digest
    for other in (owner, reader):
        assert other.get(draft).status_code == other.get(image_path).status_code == 404
        assert other.get(org + "/article-drafts").json()["total"] == 0
        assert other.post(draft + "/publish", json={"revision": 1}).status_code == 404
    assert reader.post(org + "/article-drafts", json={"title": "X"}).status_code == 403
    source = f"""# Incidents

Incident **P1** : 15 minutes.

- [Portail](https://support.example.com)
- Procédure de secours

![Badge Atlas](media/{digest})

## Références

| Service | Identifiant |
| --- | --- |
| Atlas | REF-3141 |
"""
    update = {"title": "Support", "markdown": source, "revision": 1}
    saved = author.put(draft, json=update)
    assert saved.is_success, saved.text
    assert author.put(draft, json=update).json() == saved.json()
    assert (
        author.put(draft, json={**update, "markdown": "Lost edits"}).status_code == 409
    )
    assert author.delete(draft, params={"revision": 1}).status_code == 409
    assert author.get(draft).json()["markdown"] == source
    assert author.get(org + "/documents").json()["total"] == 0
    assert author.post(org + "/search", json={"question": "REF-3141"}).json() == []
    assert author.post(draft + "/publish", json={"revision": 1}).status_code == 409
    result = author.post(draft + "/publish", json={"revision": 2})
    assert result.status_code == 202, result.text
    doc = result.json()["id"]
    path = org + "/documents/" + doc
    edition = path + "/versions/1/article"
    image = edition + "/images/" + digest
    assert author.get(draft).status_code == author.get(image_path).status_code == 404
    assert author.get(edition).status_code == author.get(image).status_code == 404
    assert (
        author.post(path + "/versions", json=file(b"replacement", "md")).status_code
        == 409
    )
    drain()
    assert reader.get(edition).json()["markdown"] == source
    assert reader.get(image).content == preview.content
    assert reader.get(image).headers["cache-control"] == "private, no-store"
    assert reader.get(edition + "/images/" + "f" * 64).status_code == 404
    original = reader.get(path + "/versions/1/file").content
    assert b"data:image/png;base64," in original and b"PRIVATE_AUTHOR" not in original
    passages = reader.get(path + "/passages").json()
    assert all(
        p["article"] and "base64" not in p["body"] and digest not in p["body"]
        for p in passages
    )
    assert "Badge Atlas" in passages[0]["body"]
    hits = reader.post(
        org + "/search", json={"question": "REF-3141", "folder_id": root}
    ).json()
    assert hits[0]["location"] == {
        "kind": "cell",
        "address": "B2",
        "sheet": "Références",
        "label": "Atlas",
        "heading": "Identifiant",
        "value": "REF-3141",
    }
    print("Article Recall@5 (cell)", float(hits[0]["document_id"] == doc))
    with patch.object(generation, "complete", wraps=generation.complete) as sent:
        response = reader.post(
            org + "/answers", json={"question": QUESTION, "document_ids": [doc]}
        )
        assert response.is_success, response.text
        assert (
            "base64" not in sent.call_args.args[-1]
            and digest not in sent.call_args.args[-1]
        )
    answer = response.json()["turns"][0]
    assert "15 minutes" in answer["answer"]
    citation = org + "/citations/" + answer["citations"][0]
    assert reader.get(citation).json()["article"]
    assert reader.post(path + "/draft", json={"expected_latest": 1}).status_code == 403
    revised = author.post(path + "/draft", json={"expected_latest": 1}).json()
    assert revised["markdown"] == source
    assert author.post(path + "/draft", json={"expected_latest": 1}).json() == revised
    revision = org + "/article-drafts/" + revised["id"]
    assert author.get(revision + "/images/" + digest).content == preview.content
    competing = owner.post(path + "/draft", json={"expected_latest": 1}).json()
    assert submit(author, revision, source.replace("15 minutes", "20 minutes")) == doc
    assert reader.get(edition).json()["markdown"] == source
    assert reader.get(citation).is_success
    assert (
        owner.post(
            org + "/article-drafts/" + competing["id"] + "/publish",
            json={"revision": 1},
        ).status_code
        == 409
    )
    drain()
    assert reader.get(citation).status_code == reader.get(image).status_code == 404
    assert reader.get(edition).status_code == 404
    assert "20 minutes" in reader.get(path + "/versions/2/article").json()["markdown"]
    assert author.get(path).json()["latest"]["reused_count"] > 0
    assert author.get(path + "/versions/1/compare?against=2").json()["changed"] == 1
    assert (
        author.post(
            path + "/versions/1/restore", json={"expected_latest": 2}
        ).status_code
        == 202
    )
    drain()
    assert reader.get(path + "/versions/3/article").json()["markdown"] == source
    assert (
        reader.get(path + "/versions/3/article/images/" + digest).content
        == preview.content
    )
    assert reader.get(path + "/versions/3/file").content == original
    assert author.delete(path).is_success
    assert reader.get(path + "/versions/3/article").status_code == 404
    assert owner.get(org + "/article-drafts").json()["total"] == 0
    assert (
        "PRIVATE_AUTHOR" not in caplog.text
        and digest not in caplog.text
        and "REF-3141" not in caplog.text
    )


@pytest.mark.parametrize(
    "source",
    [
        "<img src='http://outside.example.com'>",
        "<script>alert(1)</script>",
        "[Read](javascript:alert(1))",
        "[Danger](file:///index)",
        "[Read](https://user:token@example.com/)",
        "[Information](http://example.com/)",
        "![Remote](https://example.com/picture.png)",
        "![Unknown](media/" + "a" * 64 + ")",
        "![Local](data:image/png;base64,AAAA)",
        "![](media/" + "b" * 64 + ")",
    ],
)
def test_unsafe_article_is_not_published(operator: TestClient, source: str) -> None:
    owner, org = organization(operator)
    draft = start(owner, org)
    assert owner.put(
        draft, json={"title": "Support", "markdown": source, "revision": 1}
    ).is_success
    with patch.object(embeddings, "encode") as embedded:
        result = owner.post(draft + "/publish", json={"revision": 2})
        assert (
            result.status_code == 422 and result.json()["code"] == "unsafe_article"
        ), result.text
        embedded.assert_not_called()
    assert owner.get(org + "/documents").json()["total"] == 0
    assert owner.get(draft).json()["markdown"] == source
    assert owner.delete(draft, params={"revision": 2}).is_success


def test_private_images_and_limits(operator: TestClient) -> None:
    owner, org = organization(operator)
    draft = start(owner, org)
    endpoint = draft + "/images"
    assert (
        owner.post(endpoint, json={**illustration(), "sha256": "0" * 64}).json()["code"]
        == "checksum_mismatch"
    )
    corrupt = b"\x89PNG\r\n\x1a\nnot valid"
    assert (
        owner.post(
            endpoint,
            json={
                **file(corrupt, "png"),
                "sha256": hashlib.sha256(corrupt).hexdigest(),
            },
        ).json()["code"]
        == "invalid_file"
    )
    assert (
        owner.post(endpoint, json={**illustration(), "format": "webp"}).status_code
        == 422
    )
    digest = attach(owner, draft)
    initial = owner.get(org + "/import-limits").json()["used_bytes"]
    assert initial == len(owner.get(endpoint + "/" + digest).content)
    assert owner.put(org + "/import-limits", json={"storage_mib": 1}).is_success
    source = "a" * 120000
    for _ in range(8):
        item = start(owner, org)
        assert owner.put(
            item, json={"title": "Support", "markdown": source, "revision": 1}
        ).is_success
    full = owner.put(
        draft, json={"title": "Support", "markdown": source, "revision": 1}
    )
    assert full.status_code == 409 and full.json()["code"] == "storage_limit"
    assert owner.get(draft).json()["markdown"] == ""
    assert owner.delete(draft, params={"revision": 1}).is_success
    assert owner.get(endpoint + "/" + digest).status_code == 404
    assert owner.get(org + "/import-limits").json()["used_bytes"] == 8 * 120000


def test_draft_revocation_and_transfer(operator: TestClient) -> None:
    owner, org = organization(operator)
    outside, second = organization(operator, "Orion")
    branch = create(owner, org, "branches", "Platform")
    api = create(owner, org, "teams", "API", branch)
    network = create(owner, org, "teams", "Network", branch)
    author = add(owner, org)
    peer = add(owner, org)
    assign(owner, org, author, [api])
    assign(owner, org, peer, [network])
    assign(owner, org, owner, [api, network], role="owner")
    root = folder(author, org, "Service", team_id=api)
    assert (
        author.post(
            org + "/article-drafts", json={"title": "S", "team_id": network}
        ).status_code
        == 404
    )
    private = start(author, org, team_id=api, folder_id=root)
    digest = attach(author, private)
    markdown = "Incident P1. 15 minutes.\n\n![Badge](media/" + digest + ")"
    assert author.put(
        private, json={"revision": 1, "title": "Support", "markdown": markdown}
    ).is_success
    assert outside.get(private.replace(org, second)).status_code == 404
    assert outside.get(private).status_code == 404
    assert peer.get(private + "/images/" + digest).status_code == 404

    def revoked(fmt: str, raw: bytes) -> list[Chunk]:
        assign(owner, org, author, [])
        return parse(fmt, raw)

    parse = ingestion.extract
    with patch.object(ingestion, "extract", revoked):
        assert (
            author.post(private + "/publish", json={"revision": 2}).status_code == 404
        )
    assert author.get(private).status_code == 404
    assert author.get(private + "/images/" + digest).status_code == 404
    assert author.get(org + "/article-drafts").json()["total"] == 0
    assert owner.get(org + "/documents").json()["total"] == 0
    assign(owner, org, author, [api])
    doc = submit(author, private, markdown, revision=2)
    drain()
    path = org + "/documents/" + doc
    edition = path + "/versions/1/article"
    source = edition + "/images/" + digest
    assert peer.get(source).status_code == 404
    assert outside.get(source.replace(org, second)).status_code == 404
    draft = author.post(path + "/draft", json={"expected_latest": 1}).json()
    revision = org + "/article-drafts/" + draft["id"]
    independent = start(author, org, team_id=api, folder_id=root)
    archived = {"folder_id": root, "archived": True}
    assert owner.put(org + "/library/archive", json=archived).is_success
    for route in [revision, independent, source, edition]:
        assert author.get(route).status_code == 404
    assert owner.put(
        org + "/library/archive", json={**archived, "archived": False}
    ).is_success
    move = {
        "source": {"folder_id": root},
        "destination": {"team_id": network, "folder_id": None},
    }
    preview = owner.post(org + "/library/moves/preview", json=move).json()
    assert owner.post(
        org + "/library/moves", json={**move, "confirmation": preview["confirmation"]}
    ).is_success
    assert author.get(edition).status_code == author.get(source).status_code == 404
    assert peer.get(source).is_success
    assert author.get(revision).status_code == peer.get(revision).status_code == 404
    assert owner.get(revision + "/images/" + digest).status_code == 404
    detached = author.get(independent).json()
    assert (
        detached["folder_id"] is None
        and detached["team_id"] == api
        and detached["revision"] == 2
    )
    assert peer.get(independent).status_code == 404
    assert author.delete(independent, params={"revision": 1}).status_code == 409


def test_article_concurrency_and_review(operator: TestClient) -> None:
    owner, org = organization(operator)
    assert owner.put(org + "/capture", json={"validation": "all"}).is_success
    draft = start(owner, org)
    with ThreadPoolExecutor(max_workers=2) as pool:
        writes = list(
            pool.map(
                lambda value: owner.put(
                    draft, json={"title": "Support", "markdown": value, "revision": 1}
                ),
                ["one", "two"],
            )
        )
    assert sorted(result.status_code for result in writes) == [200, 409]
    with ThreadPoolExecutor(max_workers=2) as pool:
        decisions = list(
            pool.map(
                lambda _: owner.post(draft + "/publish", json={"revision": 2}), range(2)
            )
        )
    assert sorted(result.status_code for result in decisions) == [202, 404]
    drain()
    docs = owner.get(org + "/documents").json()
    assert (
        docs["total"] == 1
        and docs["items"][0]["latest"]["details"]["state"] == "review"
    )
    path = org + "/documents/" + docs["items"][0]["id"]
    assert owner.get(path + "/versions/1/article").status_code == 404
    review = path + "/versions/1/review"
    pending = owner.get(review).json()
    assert owner.post(
        review, json={"action": "reject", "revision": pending["revision"]}
    ).is_success
    draft_data = owner.post(path + "/draft", json={"expected_latest": 1}).json()
    assert draft_data["markdown"] in ("one", "two")
    ident = submit(
        owner, org + "/article-drafts/" + draft_data["id"], "Incident P1. 15 minutes."
    )
    assert ident == docs["items"][0]["id"]
    drain()
    review = path + "/versions/2/review"
    assert owner.post(
        review,
        json={"action": "approve", "revision": owner.get(review).json()["revision"]},
    ).is_success
    drain()
    assert owner.get(path + "/versions/2/article").is_success
