"""One draft, illustration or attachment per accepted action, even after loss."""

import base64
import hashlib
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from service import articles, embeddings
from service.db import engine
from tests import fixtures
from tests.test_access import add, organization
from tests.test_article_attachments import BINARY, RAW, key, reserve
from tests.test_articles import illustration, start, submit
from tests.test_knowledge import assign, drain


@pytest.fixture(autouse=True)
def deterministic(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(embeddings, "remote", fixtures.vectors)


def test_late_edit_cannot_reopen_a_discarded_draft(operator: TestClient) -> None:
    owner, org = organization(operator)
    author = add(owner, org)
    assign(owner, org, author, [], common=True)
    links = [
        org + "/documents/" + submit(owner, start(owner, org), body) + "/draft"
        for body in ("Atlas P1", "Atlas P2")
    ]
    drain()
    one, two = links
    headers = key()
    data = {"expected_latest": 1}
    with ThreadPoolExecutor(2) as pool:
        a, b = pool.map(
            lambda _: (
                author.post(one, json=data, headers=headers).raise_for_status().json()
            ),
            range(2),
        )
    assert a == b
    assert author.post(one, json={"expected_latest": 2}, headers=headers).json() == {
        "code": "conflict"
    }
    assert author.post(two, json=data, headers=headers).status_code == 409
    assert owner.post(one, json=data, headers=headers).json()["id"] != a["id"]
    path = org + "/article-drafts/" + a["id"]
    changed = (
        author.put(
            path,
            json={
                "title": a["title"],
                "revision": a["revision"],
                "markdown": "Atlas revised",
            },
        )
        .raise_for_status()
        .json()
    )
    assert author.post(one, json=data, headers=headers).json() == changed
    assign(owner, org, author, [])
    assert author.post(two, json=data, headers=headers).status_code == 404
    assign(owner, org, author, [], common=True)
    author.delete(path, params={"revision": changed["revision"]}).raise_for_status()
    assert author.post(one, json=data, headers=headers).status_code == 404
    assert author.get(org + "/article-drafts").json()["total"] == 0
    assert author.post(one, json=data, headers=key()).json()["id"] != a["id"]


def test_image_recovery_is_bound_to_the_actual_bytes_and_caption(
    operator: TestClient,
) -> None:
    owner, org = organization(operator)
    author = add(owner, org)
    assign(owner, org, author, [], common=True)
    draft = start(author, org)
    path = draft + "/images"
    headers = key()
    data = {**illustration(), "revision": 1, "alternative": "Private caption"}
    with ThreadPoolExecutor(2) as pool:
        a, b = pool.map(
            lambda _: (
                author.post(path, json=data, headers=headers).raise_for_status().json()
            ),
            range(2),
        )
    assert a == b and a["markdown"] == "![Private caption](media/" + a["sha256"] + ")"
    raw = author.get(path + "/" + a["sha256"]).raise_for_status().content
    assert base64.b64encode(raw).decode() != data["content"]
    normalized = {
        "content": base64.b64encode(raw).decode(),
        "sha256": hashlib.sha256(raw).hexdigest(),
    }
    with patch.object(articles, "normalized", side_effect=AssertionError):
        assert author.post(path, json=data, headers=headers).json() == a
        for change in (
            normalized,
            {"content": "AAAA"},
            {"alternative": "Other"},
            {"revision": 2},
        ):
            assert author.post(
                path, json={**data, **change}, headers=headers
            ).json() == {"code": "conflict"}
    other = start(author, org) + "/images"
    assert author.post(other, json=data, headers=headers).status_code == 409
    assert owner.post(path, json=data, headers=headers).status_code == 404
    assign(owner, org, author, [])
    assert author.post(path, json=data, headers=headers).status_code == 404
    assign(owner, org, author, [], common=True)
    author.delete(draft, params={"revision": 1}).raise_for_status()
    assert author.post(other, json=data, headers=key()).json() == a
    assert author.post(other, json=data, headers=headers).status_code == 404
    with engine.connect() as conn:
        assert conn.scalar(
            text("""SELECT draft_id IS NULL AND digest IS NULL AND fingerprint IS NULL
          FROM draft_actions WHERE request_id=:key"""),
            {"key": headers["Idempotency-Key"]},
        )


def test_attachment_replay_does_not_restart_a_failed_check(
    operator: TestClient,
) -> None:
    owner, org = organization(operator)
    draft = start(owner, org)
    url = reserve(owner, draft)
    path = url + "/file?revision=2"
    headers = {**BINARY, **key()}
    assert owner.put(path, content=RAW + b"!", headers=headers).status_code == 422
    with ThreadPoolExecutor(2) as pool:
        a, b = pool.map(
            lambda _: owner.put(path, content=RAW, headers=headers), range(2)
        )
    assert a.status_code == b.status_code == 202 and a.json() == b.json()
    assert a.headers["Location"] == b.headers["Location"] == url
    assert owner.put(path, content=RAW + b"!", headers=headers).status_code == 409
    assert owner.put(url + "/file?revision=3", content=RAW, headers=headers).json() == {
        "code": "conflict"
    }
    with engine.begin() as conn:
        conn.execute(
            text("""UPDATE article_attachments SET state='failed',content=NULL,error='parser_limit'
          WHERE id=:id"""),
            {"id": url.split("/")[-1]},
        )
    assert owner.put(path, content=RAW, headers=headers).json()["state"] == "failed"
    assert (
        owner.put(path, content=RAW, headers={**BINARY, **key()}).json()["state"]
        == "pending"
    )
    drain()
    assert owner.put(path, content=RAW, headers=headers).json()["state"] == "ready"
    owner.delete(url, params={"revision": 2}).raise_for_status()
    other = reserve(owner, draft, revision=3)
    assert (
        owner.put(other + "/file?revision=4", content=RAW, headers=headers).status_code
        == 404
    )
    assert owner.get(other).json()["state"] == "waiting"
