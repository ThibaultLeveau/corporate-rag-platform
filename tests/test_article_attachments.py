"""An article and all its required attachments become visible together."""

import hashlib
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from service import attachment_jobs, embeddings, parsers
from service.db import engine
from service.errors import Problem
from tests import fixtures
from tests.test_access import add, create, organization, profile
from tests.test_articles import start
from tests.test_knowledge import assign, drain

RAW = "Délai technique Atlas P1 • 15 minutes".encode()
BINARY = {"Content-Type": "application/octet-stream"}


def key() -> dict[str, str]:
    return {"Idempotency-Key": str(uuid4())}


def declaration(
    raw: bytes = RAW,
    name: str = "Délai.txt",
    revision: int = 1,
    downloadable: bool = False,
) -> dict[str, object]:
    return {
        "filename": name,
        "size": len(raw),
        "sha256": hashlib.sha256(raw).hexdigest(),
        "revision": revision,
        "downloadable": downloadable,
    }


@pytest.fixture(autouse=True)
def deterministic(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(embeddings, "remote", fixtures.vectors)


def reserve(
    client: TestClient,
    path: str,
    raw: bytes = RAW,
    name: str = "Délai.txt",
    revision: int = 1,
    downloadable: bool = False,
) -> str:
    reply = client.post(
        path + "/attachments",
        json=declaration(raw, name, revision, downloadable),
        headers=key(),
    )
    assert reply.status_code == 201
    return path + "/attachments/" + str(reply.json()["id"])


def test_required_attachment_blocks_partial_publication_and_review(
    operator: TestClient,
) -> None:
    owner, org = organization(operator)
    peer = add(owner, org)
    assign(owner, org, peer, [], common=True)
    path = start(owner, org, markdown="## Atlas\n\nP1")
    collection = path + "/attachments"
    params = declaration()
    headers = key()
    with ThreadPoolExecutor(2) as pool:
        replies = list(
            pool.map(
                lambda _: owner.post(collection, json=params, headers=headers), range(2)
            )
        )
    assert all(r.status_code == 201 for r in replies)
    item = replies[0].json()
    assert replies[1].json() == item
    assert item["state"] == "waiting" and item["revision"] == 2
    slot = collection + "/" + item["id"]
    assert (
        owner.post(
            collection, json=declaration(name="Other.txt"), headers=headers
        ).status_code
        == 409
    )
    assert owner.post(collection, json=params, headers=key()).status_code == 409
    assert (
        owner.post(collection, json=declaration(revision=2), headers=key()).status_code
        == 409
    )
    assert owner.get(path).json()["attachments"][0]["id"] == item["id"]
    peer_request = {"reviewer_id": profile(peer)["id"], "revision": 2}
    content = slot + "/file?revision=2"
    assert peer.put(content, headers=BINARY, content=RAW).status_code == 404
    assert peer.get(slot).status_code == 404
    assert (
        owner.put(content, content=RAW[:-1] + b"0", headers=BINARY).status_code == 422
    )
    assert (
        owner.put(
            content, content=RAW, headers={"Content-Type": "text/plain"}
        ).status_code
        == 422
    )
    preview = org + "/article-attachments/" + item["id"]
    draft = "?draft_id=" + path.split("/")[-1]
    with patch.object(embeddings, "embed") as sent:
        for i in range(2):
            assert (
                owner.post(path + "/publish", json={"revision": 2}).json()["code"]
                == "attachment_incomplete"
            )
            assert (
                owner.post(
                    path + "/reviews", json=peer_request, headers=key()
                ).status_code
                == 409
            )
            assert owner.get(preview + draft).status_code == 404
            accepted = owner.put(content, content=RAW, headers=BINARY)
            assert accepted.status_code == 202 and accepted.headers["Location"] == slot
            assert accepted.json()["state"] == "pending"
        assert owner.get(org + "/documents").json()["total"] == 0
        drain()
        sent.assert_not_called()
        assert owner.get(slot).json()["state"] == "ready"
        assert (
            owner.put(content, content=RAW, headers=BINARY).json()["state"] == "ready"
        )
        assert owner.get(preview + draft).json()["items"][0]["body"] == RAW.decode()
        assert owner.get(preview + "/file" + draft).status_code == 404
        assert peer.get(preview + draft).status_code == 404
        response = (
            owner.post(path + "/reviews", json=peer_request, headers=key())
            .raise_for_status()
            .json()
        )
        review = org + "/article-reviews/" + response["id"]
        assert peer.get(review).json()["attachments"][0]["filename"] == "Délai.txt"
        scoped = "?review_id=" + response["id"]
        assert peer.get(preview + scoped).json()["total"] == 1
        assert peer.get(preview + "/file" + scoped).status_code == 404
        assert (
            peer.get(preview + scoped + "&draft_id=" + path.split("/")[-1]).status_code
            == 422
        )
        sent.assert_not_called()
    copied = (
        owner.post(
            path + "/copies",
            json={"revision": 2, "title": "Other", "markdown": "Copy"},
            headers=key(),
        )
        .raise_for_status()
        .json()
    )
    assert copied["attachments"][0]["filename"] == "Délai.txt"
    owner.delete(
        org + "/article-drafts/" + copied["id"] + "?revision=1"
    ).raise_for_status()
    doc = (
        org
        + "/documents/"
        + owner.post(path + "/publish", json={"revision": 2})
        .raise_for_status()
        .json()["id"]
    )
    assert peer.get(preview + scoped).status_code == 404
    public = "?document_id=" + doc.split("/")[-1] + "&version=1"
    assert peer.get(preview + public).status_code == 404
    drain()
    assert peer.get(preview + public).json()["items"][0]["body"] == RAW.decode()
    assert peer.get(preview + "/file" + public).status_code == 404
    assert owner.get(preview + draft).status_code == 404
    assert owner.post(collection, json=params, headers=headers).status_code == 404


def test_private_original_versions_restore_transfer_and_delete(
    operator: TestClient,
) -> None:
    owner, org = organization(operator)
    outside, second = organization(operator, "Orion")
    peer = add(owner, org)
    branch = create(owner, org, "branches", "Platform")
    api = create(owner, org, "teams", "API", branch)
    sales = create(owner, org, "teams", "Sales", branch)
    assign(owner, org, owner, [api, sales], role="owner")
    assign(owner, org, peer, [api])
    path = start(
        owner, org, team_id=api, markdown="## Support\n\nIncident P1. 15 minutes."
    )
    slot = reserve(owner, path, downloadable=True)
    ident = slot.split("/")[-1]
    url = org + "/article-attachments/" + ident + "/file"
    owner.put(slot + "/file?revision=2", content=RAW, headers=BINARY).raise_for_status()
    drain()
    assert owner.get(url + "?draft_id=" + path.split("/")[-1]).content == RAW
    entry = (
        owner.post(path + "/publish", json={"revision": 2}).raise_for_status().json()
    )
    doc = org + "/documents/" + entry["id"]
    first = url + "?document_id=" + entry["id"] + "&version=1"
    assert peer.get(first).status_code == 404
    drain()
    response = peer.get(first)
    assert (
        response.content == RAW
        and "attachment" in response.headers["Content-Disposition"]
    )
    assert response.headers["Cache-Control"] == "private, no-store"
    assert outside.get(first.replace(org, second)).status_code == 404
    assert peer.get(doc + "/versions/1/article").json()["attachments"][0]["id"] == ident
    edit = (
        owner.post(doc + "/draft", json={"expected_latest": 1})
        .raise_for_status()
        .json()
    )
    assert edit["attachments"][0]["id"] == ident
    path = org + "/article-drafts/" + edit["id"]
    owner.delete(path + "/attachments/" + ident + "?revision=1").raise_for_status()
    assert owner.get(path).json()["revision"] == 2
    owner.put(
        path, json={"title": "Support", "markdown": "New update", "revision": 2}
    ).raise_for_status()
    with patch.object(
        embeddings, "embed", side_effect=Problem("embedding_missing", 503)
    ):
        owner.post(path + "/publish", json={"revision": 3}).raise_for_status()
        drain()
    assert peer.get(first).content == RAW and peer.get(doc).json()["published"] == 1
    owner.post(doc + "/retry").raise_for_status()
    drain()
    assert peer.get(first).status_code == 404 and peer.get(doc).json()["published"] == 2
    owner.post(
        doc + "/versions/1/restore", json={"expected_latest": 2}
    ).raise_for_status()
    drain()
    restored = first[:-1] + "3"
    assert peer.get(restored).content == RAW
    for archived in (True, False):
        owner.put(
            org + "/library/archive",
            json={"document_ids": [entry["id"]], "archived": archived},
        ).raise_for_status()
        assert peer.get(restored).status_code == (404 if archived else 200)
    move = {
        "source": {"document_ids": [entry["id"]]},
        "destination": {"folder_id": None, "team_id": sales},
    }
    impact = (
        owner.post(org + "/library/moves/preview", json=move).raise_for_status().json()
    )
    assert impact["attachments"] == 1 and impact["originals"] == 1
    owner.post(
        org + "/library/moves", json={**move, "confirmation": impact["confirmation"]}
    ).raise_for_status()
    assert peer.get(restored).status_code == 404
    assert owner.get(restored).content == RAW
    assert owner.get(first).status_code == 404
    assert (
        owner.post(doc + "/versions/1/restore", json={"expected_latest": 3}).status_code
        == 404
    )
    owner.delete(doc).raise_for_status()
    assert owner.get(restored).status_code == 404
    with engine.begin() as conn:
        assert not conn.scalar(
            text("SELECT 1 FROM article_attachments WHERE id=:id"), {"id": ident}
        )


def test_invalid_content_remains_blocking_and_late_work_cannot_restore_it(
    operator: TestClient,
) -> None:
    owner, org = organization(operator)
    path = start(owner, org, markdown="Atlas")
    for name in (
        "../a.txt",
        "private/a.txt",
        "missing.zzz",
        ".private.txt",
        "bad\u202e.txt",
    ):
        assert (
            owner.post(
                path + "/attachments", json=declaration(name=name), headers=key()
            ).status_code
            == 422
        )
    raw = b"%PDF-broken"
    slot = reserve(owner, path, raw, "Atlas.pdf")
    owner.put(slot + "/file?revision=2", content=raw, headers=BINARY).raise_for_status()
    drain()
    assert owner.get(slot).json()["state"] == "failed"
    assert owner.post(path + "/publish", json={"revision": 2}).status_code == 409
    assert owner.delete(slot + "?revision=1").status_code == 409
    owner.delete(slot + "?revision=2").raise_for_status()
    slot = reserve(owner, path, revision=3)
    owner.put(slot + "/file?revision=4", content=RAW, headers=BINARY).raise_for_status()
    original = parsers.run

    def remove(*args: object, **kwargs: object) -> object:
        result = wrapped(*args, **kwargs)
        owner.delete(slot + "?revision=4").raise_for_status()
        return result

    with (
        patch.object(parsers, "run", wraps=original) as wrapped,
        patch.object(parsers, "run", side_effect=remove),
    ):
        assert attachment_jobs.process()
    assert owner.get(slot).status_code == 404
    assert owner.get(path).json()["revision"] == 5
    assert owner.post(path + "/publish", json={"revision": 5}).status_code == 202
    drain()


def test_revoke_during_parse_and_missing_part_before_cutover(
    operator: TestClient,
) -> None:
    owner, org = organization(operator)
    author = add(owner, org)
    assign(owner, org, author, [], common=True)
    path = start(author, org, markdown="Atlas")
    slot = reserve(author, path)
    author.put(
        slot + "/file?revision=2", content=RAW, headers=BINARY
    ).raise_for_status()
    original = parsers.run

    def revoke(*args: object, **kwargs: object) -> object:
        result = wrapped(*args, **kwargs)
        assign(owner, org, author, [])
        return result

    with (
        patch.object(parsers, "run", wraps=original) as wrapped,
        patch.object(parsers, "run", side_effect=revoke),
    ):
        assert attachment_jobs.process()
    assert author.get(slot).status_code == 404
    assign(owner, org, author, [], common=True)
    assert author.get(slot).json()["state"] == "failed"
    author.put(
        slot + "/file?revision=2", content=RAW, headers=BINARY
    ).raise_for_status()
    drain()
    doc = (
        author.post(path + "/publish", json={"revision": 2})
        .raise_for_status()
        .json()["id"]
    )
    with engine.begin() as conn:
        conn.execute(
            text("DELETE FROM article_attachments WHERE document_id=:doc"), {"doc": doc}
        )
    with patch.object(embeddings, "embed") as encode:
        drain()
        encode.assert_not_called()
    current = author.get(org + "/documents/" + doc).json()
    assert not current["published"] and current["latest"]["error"] == "integrity_failed"


def test_quota_and_checked_text_survive_a_worker_restart(operator: TestClient) -> None:
    owner, org = organization(operator)
    outside, other = organization(operator)
    path = start(owner, org, markdown="Atlas")
    limits = org + "/import-limits"
    assert owner.put(limits, json={"storage_mib": 1}).is_success
    used = owner.get(limits).json()["used_bytes"]
    full = owner.post(
        path + "/attachments", json={**declaration(), "size": 1048576}, headers=key()
    )
    assert full.status_code == 409 and full.json()["code"] == "storage_limit"
    assert owner.get(path).json()["revision"] == 1
    assert owner.get(limits).json()["used_bytes"] == used
    owner.put(org + "/capture", json={"validation": "all"}).raise_for_status()
    slot = reserve(owner, path)
    upload = slot + "/file?revision=2"
    assert owner.put(upload, content=RAW, headers=BINARY).status_code == 202
    assert owner.get(limits).json()["used_bytes"] == used + len(RAW)
    orphan = attachment_jobs.claim()
    assert orphan and str(orphan.id) == slot.rsplit("/", 1)[1]
    assert not attachment_jobs.claim()
    with engine.begin() as conn:
        conn.execute(
            text(
                "UPDATE article_attachments SET available=now()-interval '1 second' WHERE lease=:lease"
            ),
            {"lease": orphan.lease},
        )
    assert attachment_jobs.process()
    with pytest.raises(Problem):
        attachment_jobs.validate(orphan)
    assert owner.get(slot).json()["state"] == "review"
    with engine.connect() as conn:
        row = conn.execute(
            text(
                "SELECT content,attempts,octet_length(preview) FROM article_attachments WHERE id=:id"
            ),
            {"id": orphan.id},
        ).one()
        assert row[0] is None and row[1] == 2 and row[2] > 0
    assert owner.get(limits).json()["used_bytes"] == used + len(RAW) + row[2]
    preview = (
        org
        + "/article-attachments/"
        + str(orphan.id)
        + "?draft_id="
        + str(orphan.draft)
    )
    assert owner.get(preview).json()["items"][0]["body"] == RAW.decode()
    assert (
        outside.get(preview).status_code
        == outside.get(preview.replace(org, other)).status_code
        == 404
    )
    assert owner.post(path + "/publish", json={"revision": 2}).status_code == 409
    decision = key()
    for _ in range(2):
        result = owner.post(slot + "/approve", json={"revision": 2}, headers=decision)
        assert result.status_code == 200 and result.json()["state"] == "ready"
    assert (
        owner.post(
            slot + "/approve", json={"revision": 1}, headers=decision
        ).status_code
        == 409
    )
    owner.delete(slot + "?revision=2").raise_for_status()
    assert owner.get(limits).json()["used_bytes"] == used
    assert (
        owner.post(
            slot + "/approve", json={"revision": 2}, headers=decision
        ).status_code
        == 404
    )


def test_last_expired_attempt_cannot_block_other_uploads(operator: TestClient) -> None:
    owner, org = organization(operator)
    path = start(owner, org, markdown="Recovery")
    slot = reserve(owner, path)
    upload = slot + "/file?revision=2"
    assert owner.put(upload, content=RAW, headers=BINARY).status_code == 202
    orphan = attachment_jobs.claim()
    assert orphan
    with engine.begin() as conn:
        conn.execute(
            text(
                "UPDATE article_attachments SET attempts=4, available=now()-interval '1 second' WHERE lease=:lease"
            ),
            {"lease": orphan.lease},
        )
    with patch.object(parsers, "run") as parse:
        assert attachment_jobs.process()
        parse.assert_not_called()
    assert owner.get(slot).json()["error"] == "interrupted"
    owner.put(upload, content=RAW, headers=BINARY).raise_for_status()
    assert attachment_jobs.process()
    assert owner.get(slot).json()["state"] == "ready"
