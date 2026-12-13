"""Review grants never delegate editing, publication or access to the next revision."""

from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from service import articles, embeddings, generation
from service.db import engine
from tests import fixtures
from tests.test_access import add, create, organization, profile
from tests.test_articles import attach, start
from tests.test_folders import folder
from tests.test_knowledge import assign, configured, drain


def key() -> dict[str, str]:
    return {"Idempotency-Key": str(uuid4())}


def test_only_selected_pairs_can_read_and_comment(
    operator: TestClient,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    owner, org = organization(operator)
    other, second = organization(operator, "Orion")
    author, peer, reader = (add(owner, org) for _ in range(3))
    branch = create(owner, org, "branches", "Platform")
    api = create(owner, org, "teams", "API", branch)
    sales = create(owner, org, "teams", "Sales", branch)
    for client in (author, peer, reader):
        assign(owner, org, client, [api])
    assign(owner, org, owner, [sales], role="owner")
    path = start(author, org, team_id=api)
    digest = attach(author, path)
    source = f"## Atlas\n\nIncident P1. 15 minutes.\n\n![Atlas](media/{digest})"
    block = (
        author.put(path, json={"title": "Support", "markdown": source, "revision": 1})
        .raise_for_status()
        .json()["structure"]["blocks"][0]["id"]
    )
    request = path + "/reviews"
    pool = path + "/reviewers?revision=2"
    assert peer.get(pool).status_code == 404
    candidates = author.get(pool + "&limit=1&name=lé").raise_for_status().json()
    assert candidates["total"] == 2 and len(candidates["items"]) == 1
    assert author.get(pool + "&name=none").json()["total"] == 0
    data = {"reviewer_id": profile(peer)["id"], "revision": 2}
    for blocked in (author, owner, other):
        assert (
            author.post(
                request,
                json={**data, "reviewer_id": profile(blocked)["id"]},
                headers=key(),
            ).status_code
            == 404
        )
    assert author.post(request, json=data).status_code == 422
    assert peer.post(request, json=data, headers=key()).status_code == 404
    receipts = key()
    inbox = org + "/article-reviews"
    with patch.object(embeddings, "embed") as unused:
        reply = author.post(request, json=data, headers=receipts)
        assert reply.status_code == 201
        details = reply.json()
        review = inbox + "/" + details["id"]
        assert details["author"]["id"] == profile(author)["id"]
        assert author.post(request, json=data, headers=receipts).json() == details
        third = {**data, "reviewer_id": profile(reader)["id"]}
        assert author.post(request, json=third, headers=receipts).status_code == 409
        assert author.post(request, json=data, headers=key()).status_code == 409
        assert peer.get(inbox).json() == {"total": 1, "items": [details]}
        assert author.get(inbox + "?view=sent").json()["items"] == [details]
        assert author.get(inbox).json()["total"] == 0
        assert peer.get(path).status_code == 404
        assert peer.get(path + "/images/" + digest).status_code == 404
        assert peer.post(path + "/publish", json={"revision": 2}).status_code == 404
        assert peer.delete(review + "?revision=2").status_code == 404
        assert peer.get(review).json()["markdown"] == source
        picture = review + "/images/" + digest
        assert peer.get(picture).content.startswith(b"\x89PNG")
        comments = review + "/comments"
        note = {
            "text": "PRIVATE_COMMENT <script>1</script>",
            "revision": 2,
            "block_id": block,
        }
        for client, base in ((owner, org), (reader, org), (other, second)):
            assert client.get(inbox.replace(org, base)).json()["total"] == 0
            assert client.get(review.replace(org, base)).status_code == 404
            assert client.get(picture.replace(org, base)).status_code == 404
            assert (
                client.post(
                    comments.replace(org, base), json=note, headers=key()
                ).status_code
                == 404
            )
        assert (
            peer.post(comments, json={**note, "text": "   "}, headers=key()).status_code
            == 422
        )
        assert (
            peer.post(
                comments, json={**note, "block_id": str(uuid4())}, headers=key()
            ).status_code
            == 422
        )
        assert (
            peer.post(comments, json={**note, "revision": 1}, headers=key()).status_code
            == 409
        )
        comment_key = key()
        with ThreadPoolExecutor(2) as threads:
            results = list(
                threads.map(
                    lambda _: peer.post(comments, json=note, headers=comment_key),
                    range(2),
                )
            )
        assert all(r.status_code == 201 for r in results)
        assert results[0].json() == results[1].json()
        assert (
            peer.post(
                comments, json={**note, "text": "Another"}, headers=comment_key
            ).status_code
            == 409
        )
        author.post(
            comments, json={"text": "Thanks", "revision": 2}, headers=comment_key
        ).raise_for_status()
        detail = author.get(review + "?offset=1&limit=1").json()
        assert detail["total"] == 2 and len(detail["comments"]) == 1
        assert (
            detail["comments"][0]["text"] == "Thanks"
            and detail["comments"][0]["by_author"]
        )
        assert peer.get(review).json()["comments"][0]["block_id"] == block
        another = (
            author.post(request, json=third, headers=key()).raise_for_status().json()
        )
        assert reader.get(inbox + "/" + another["id"]).json()["total"] == 0
        assert reader.get(review).status_code == 404
        assert author.get(inbox + "?view=sent&limit=1&offset=1").json()["total"] == 2
        assert peer.get(org + "/documents").json()["total"] == 0
        unused.assert_not_called()
    configured(owner, org, "atlas")
    monkeypatch.setattr(embeddings, "remote", fixtures.vectors)
    monkeypatch.setattr(generation, "request_provider", fixtures.reply)
    with (
        patch.object(embeddings, "embed", wraps=embeddings.embed) as embed,
        patch.object(generation, "complete", wraps=generation.complete) as outbound,
    ):
        saved = (
            author.post(path + "/publish", json={"revision": 2})
            .raise_for_status()
            .json()
        )
        drain()
        doc = org + "/documents/" + saved["id"]
        assert peer.get(doc + "/versions/1/article").json()["markdown"] == source
        peer.post(
            org + "/answers", json={"question": "Quel délai pour un incident P1 ?"}
        ).raise_for_status()
        assert embed.called and outbound.called
        assert (
            "PRIVATE_COMMENT"
            not in str(embed.call_args_list)
            + str(outbound.call_args_list)
            + caplog.text
        )
    assert peer.get(review).status_code == peer.get(picture).status_code == 404
    assert peer.get(inbox).json()["total"] == 0
    with engine.begin() as conn:
        assert not conn.scalar(
            text("SELECT 1 FROM article_comments WHERE org_id=:org"),
            {"org": org.split("/")[-1]},
        )
        assert not conn.scalar(
            text(
                "SELECT 1 FROM review_actions WHERE org_id=:org AND review_id IS NOT NULL"
            ),
            {"org": org.split("/")[-1]},
        )


def test_close_save_archive_and_revoke(operator: TestClient) -> None:
    owner, org = organization(operator)
    author, peer = add(owner, org), add(owner, org)
    for client in (author, peer):
        assign(owner, org, client, [], common=True)
    root = folder(author, org, "Support")
    path = start(author, org, folder_id=root, markdown="Incident P1. 15 minutes.")
    unused = attach(author, path)
    url = path + "/reviews"
    body = {"revision": 1, "reviewer_id": profile(peer)["id"]}
    inbox = org + "/article-reviews"

    def invite(headers: dict[str, str]) -> str:
        ident = (
            author.post(url, json=body, headers=headers).raise_for_status().json()["id"]
        )
        return inbox + "/" + str(ident)

    headers = key()
    review = invite(headers)
    assert peer.get(review + "/images/" + unused).status_code == 404
    assert author.delete(review + "?revision=2").status_code == 409
    author.delete(review + "?revision=1").raise_for_status()
    assert peer.get(review).status_code == 404
    assert author.post(url, json=body, headers=headers).status_code == 404
    review = invite(key())
    for archived in (True, False):
        author.put(
            org + "/library/archive", json={"folder_id": root, "archived": archived}
        ).raise_for_status()
        assert peer.get(review).status_code == (404 if archived else 200)
    changed = {"title": "Support", "revision": 1, "markdown": "New timing"}
    author.put(path, json=changed).raise_for_status()
    assert peer.get(review).status_code == 404
    assert (
        peer.post(
            review + "/comments", headers=key(), json={"text": "Hello", "revision": 1}
        ).status_code
        == 404
    )
    assert author.post(url, json=body, headers=key()).status_code == 409
    body["revision"] = 2
    for target in (peer, author):
        review = invite(key())
        assign(owner, org, target, [])
        for client in (author, peer):
            assert client.get(review).status_code == 404
            assert client.get(inbox + "?view=sent").json()["total"] == 0
            assert client.get(inbox).json()["total"] == 0
        assign(owner, org, target, [], common=True)
        assert peer.get(review).status_code == 404
    review = invite(key())
    author.delete(path + "?revision=2").raise_for_status()
    assert peer.get(review).status_code == 404


def test_recheck_after_validation_and_concurrent_retries(operator: TestClient) -> None:
    owner, org = organization(operator)
    peer = add(owner, org)
    assign(owner, org, peer, [], common=True)
    path = start(owner, org, markdown="Atlas")
    body = {"revision": 1, "reviewer_id": profile(peer)["id"]}
    headers = key()
    original = articles.prepare

    def revoke(*args: object, **kwargs: object) -> object:
        result = wrapped(*args, **kwargs)
        assign(owner, org, peer, [])
        return result

    with (
        patch.object(articles, "prepare", wraps=original) as wrapped,
        patch.object(articles, "prepare", side_effect=revoke),
    ):
        assert (
            owner.post(path + "/reviews", json=body, headers=headers).status_code == 404
        )
    assign(owner, org, peer, [], common=True)
    with ThreadPoolExecutor(2) as pool:
        results = list(
            pool.map(
                lambda _: owner.post(path + "/reviews", json=body, headers=headers),
                range(2),
            )
        )
    assert all(r.status_code == 201 for r in results)
    assert results[0].json()["id"] == results[1].json()["id"]
    bad = start(owner, org, markdown='<img src="https://example.org/x">')
    assert owner.post(bad + "/reviews", json=body, headers=key()).status_code == 422
