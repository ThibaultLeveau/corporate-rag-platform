"""An unpublished revision can only be compared by its current author."""

from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.pool import QueuePool

from service import draft_comparison, embeddings
from service.db import engine
from tests import fixtures
from tests.test_access import add, organization, profile
from tests.test_article_attachments import BINARY, RAW, key, reserve
from tests.test_articles import start, submit
from tests.test_knowledge import assign, drain

OLD = "# Astreinte\n\n🔔 Délai confirmé • 15 minutes.\n\nOffice in London."
NEW = "# Astreinte\n\n🔔 Délai confirmé • 5 minutes.\n\nOffice in Madrid."
PATH = "/publication-comparison"


@pytest.fixture(autouse=True)
def deterministic(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(embeddings, "remote", fixtures.vectors)


def open_draft(client: TestClient, org: str, doc: str) -> str:
    response = client.post(doc + "/draft", json={"expected_latest": 1})
    return org + "/article-drafts/" + str(response.raise_for_status().json()["id"])


def test_private_change_and_attachments(operator: TestClient) -> None:
    owner, org = organization(operator)
    other, second = organization(operator, "Luna")
    author, peer, reader = (add(owner, org) for _ in range(3))
    for member in (author, peer):
        assign(owner, org, member, [], common=True)
    first = start(author, org, markdown=OLD)
    assert author.get(first + PATH + "?revision=1").status_code == 404
    slot = reserve(author, first, downloadable=True)
    author.put(
        slot + "/file?revision=2", content=RAW, headers=BINARY
    ).raise_for_status()
    drain()
    record = author.post(first + "/publish", json={"revision": 2}).raise_for_status()
    doc = org + "/documents/" + record.json()["id"]
    drain()
    draft = open_draft(author, org, doc)
    url = draft + PATH
    for invalid in ("", "?revision=0", "?revision=2147483648"):
        assert author.get(url + invalid).status_code == 422
    same = author.get(url + "?revision=1").raise_for_status().json()
    assert same["draft"] == same["published"] == OLD
    assert same["draft_changes"] == same["published_changes"] == []
    assert (
        same["draft_attachments"]
        == same["published_attachments"]
        == [{"filename": "Délai.txt", "downloadable": True, "changed": False}]
    )
    author.delete(
        draft + "/attachments/" + slot.split("/")[-1] + "?revision=1"
    ).raise_for_status()
    replacement = reserve(author, draft, name="Private.txt", revision=2)
    author.put(
        replacement + "/file?revision=3", content=RAW, headers=BINARY
    ).raise_for_status()
    drain()
    saved = (
        author.put(draft, json={"revision": 3, "title": "Support", "markdown": NEW})
        .raise_for_status()
        .json()
    )
    assert saved["revision"] == 4
    author.post(
        draft + "/reviews",
        json={"reviewer_id": profile(peer)["id"], "revision": 4},
        headers=key(),
    ).raise_for_status()
    assert author.get(url + "?revision=1").status_code == 409
    url += "?revision=4"
    for caller in (owner, peer, reader, other):
        denied = caller.get(url)
        assert (
            denied.status_code == 404
            and "Private" not in denied.text
            and "Madrid" not in denied.text
        )
    assert other.get(url.replace(org, second)).status_code == 404
    result = author.get(url).raise_for_status()
    assert result.headers["cache-control"] == "private, no-store"
    data = result.json()
    assert data["revision"] == 4 and data["version"] == 1
    assert data["draft"] == NEW and data["published"] == OLD
    assert data["draft_attachments"] == [
        {"filename": "Private.txt", "downloadable": False, "changed": True}
    ]
    assert data["published_attachments"] == [
        {"filename": "Délai.txt", "downloadable": True, "changed": True}
    ]
    assert RAW.decode() not in result.text
    for field, expected in (
        ("draft", ["5", "Madrid"]),
        ("published", ["15", "London"]),
    ):
        assert [
            data[field][b["start"] : b["end"]] for b in data[field + "_changes"]
        ] == expected
    assert author.get(draft).json() == saved
    assert reader.get(doc + "/versions/1/article").json()["markdown"] == OLD
    author.delete(draft + "?revision=4").raise_for_status()
    assert author.get(url).status_code == 404


@pytest.mark.parametrize(
    "event",
    ["revoked", "logout", "archived", "deleted", "expired", "saved", "published"],
)
def test_access_and_both_versions_are_checked_after_comparison(
    operator: TestClient, event: str
) -> None:
    owner, org = organization(operator)
    author = add(owner, org)
    assign(owner, org, author, [], common=True)
    ident = submit(owner, start(owner, org), OLD)
    doc = org + "/documents/" + ident
    drain()
    draft = open_draft(author, org, doc)
    author.put(
        draft, json={"revision": 1, "title": "Support", "markdown": NEW}
    ).raise_for_status()
    compare = draft_comparison.ranges

    def change(
        a: str, b: str, *, whole_numbers: bool
    ) -> tuple[list[draft_comparison.DraftSpan], list[draft_comparison.DraftSpan]]:
        assert isinstance(engine.pool, QueuePool)
        assert engine.pool.checkedout() == 0
        if event == "revoked":
            assign(owner, org, author, [])
        elif event == "logout":
            author.delete("/api/v1/session").raise_for_status()
        elif event == "archived":
            owner.put(
                org + "/library/archive",
                json={"document_ids": [ident], "archived": True},
            ).raise_for_status()
        elif event == "deleted":
            owner.delete(doc).raise_for_status()
        elif event == "expired":
            with engine.begin() as conn:
                conn.execute(
                    text(
                        "UPDATE documents SET expires_at=clock_timestamp(),review_at=NULL WHERE id=:doc"
                    ),
                    {"doc": ident},
                )
        elif event == "saved":
            author.put(
                draft, json={"revision": 2, "title": "Support", "markdown": OLD}
            ).raise_for_status()
        else:
            assert (
                submit(owner, open_draft(owner, org, doc), OLD + " Changed.") == ident
            )
            drain()
        return compare(a, b, whole_numbers=whole_numbers)

    with patch.object(draft_comparison, "ranges", side_effect=change) as check:
        result = author.get(draft + PATH + "?revision=2")
        check.assert_called_once_with(NEW, OLD, whole_numbers=True)
    assert result.status_code == (409 if event in {"saved", "published"} else 404)
    assert "Madrid" not in result.text and "London" not in result.text
