"""Structured writing never delegates identity or visibility to the browser."""

from unittest.mock import patch
from uuid import UUID, uuid4

import httpx2
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from service import articles, embeddings
from service.article_structure import ArticleStructure
from service.db import engine
from tests import fixtures
from tests.test_access import add, create, organization
from tests.test_articles import attach, start
from tests.test_knowledge import assign, drain


@pytest.fixture(autouse=True)
def deterministic(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(embeddings, "remote", fixtures.vectors)


def test_nodes_survive_changes_publication_and_restore(operator: TestClient) -> None:
    owner, org = organization(operator)
    author = add(owner, org)
    team = create(
        owner, org, "teams", "API", create(owner, org, "branches", "Platform")
    )
    assign(owner, org, author, [team])
    assign(owner, org, owner, [team], role="owner")
    draft = start(author, org, team_id=team)
    digest = attach(author, draft)
    source = (
        "## P1\r\n\r\nDélai · 15 minutes.\r\n\r\n"
        "### Atlas\n\n- API\n- Support\n\n> Important\n\n"
        "```text\n## Not a heading\nVDD_IO\n```\n\n"
        "### Atlas\n\n| Agent | Code |\n|---|---|\n| Léa | INC-0427 |\n\n"
        f"![Badge](media/{digest})"
    )
    assert owner.get(draft).status_code == 404
    assert author.get(draft).json()["structure"]["blocks"] == []

    def save(url: str, revision: int, value: str) -> httpx2.Response:
        return author.put(
            url, json={"revision": revision, "title": "Support", "markdown": value}
        ).raise_for_status()

    first = save(draft, 1, source).json()["structure"]
    assert first["schema_version"] == 1
    nodes = first["blocks"]
    assert [b["kind"] for b in nodes] == [
        "heading",
        "paragraph",
        "heading",
        "list",
        "quote",
        "code",
        "heading",
        "table",
        "image",
    ]
    assert [b["level"] for b in nodes if b["kind"] == "heading"] == [2, 3, 3]
    assert len({UUID(b["id"]) for b in nodes}) == len(nodes)
    assert "".join(source[b["start"] : b["end"]] for b in nodes) == source
    updated = "Préface ✅\n\n" + source.replace("15 minutes", "5 minutes")
    second = save(draft, 2, updated).json()["structure"]
    assert [b["id"] for b in second["blocks"][1:]] == [b["id"] for b in nodes]
    assert author.get(draft).json()["structure"] == second
    assert "structure" not in author.get(org + "/article-drafts").json()["items"][0]
    assert (
        author.put(
            draft,
            json={"revision": 3, "title": "X", "markdown": updated, "structure": first},
        ).status_code
        == 422
    )
    copy = (
        author.post(
            draft + "/copies",
            headers={"Idempotency-Key": str(uuid4())},
            json={
                "title": "Copy",
                "markdown": updated,
                "revision": 3,
            },
        )
        .raise_for_status()
        .json()
    )
    assert {b["id"] for b in copy["structure"]["blocks"]}.isdisjoint(
        b["id"] for b in second["blocks"]
    )
    submitted = (
        author.post(draft + "/publish", json={"revision": 3}).raise_for_status().json()
    )
    path = org + "/documents/" + submitted["id"]
    url = path + "/versions/1/article"
    assert owner.get(url).status_code == 404
    drain()
    published = owner.get(url).raise_for_status().json()
    assert published["markdown"] == updated and published["structure"] == second
    edit = (
        author.post(path + "/draft", json={"expected_latest": 1})
        .raise_for_status()
        .json()
    )
    assert edit["structure"] == second
    next_draft = org + "/article-drafts/" + edit["id"]
    third = save(next_draft, 1, updated.replace("P1", "P2")).json()["structure"]
    assert [b["id"] for b in third["blocks"]] == [b["id"] for b in second["blocks"]]
    author.post(next_draft + "/publish", json={"revision": 2}).raise_for_status()
    drain()
    assert owner.get(url).status_code == 404
    author.post(
        path + "/versions/1/restore", json={"expected_latest": 2}
    ).raise_for_status()
    drain()
    restored = author.get(path + "/versions/3/article").raise_for_status().json()
    assert restored["structure"] == second and restored["markdown"] == updated
    assign(owner, org, author, [])
    assert author.get(path + "/versions/3/article").status_code == 404


def test_recheck_on_return_from_block_parser(operator: TestClient) -> None:
    owner, org = organization(operator)
    author = add(owner, org)
    assign(owner, org, author, [], common=True)
    draft = start(author, org)
    parse = articles.layout

    def revoke(markdown: str, previous: articles.ArticleDraft) -> ArticleStructure:
        assign(owner, org, author, [])
        return parse(markdown, previous)

    with patch.object(articles, "layout", side_effect=revoke):
        response = author.put(
            draft, json={"revision": 1, "title": "S", "markdown": "## Denied"}
        )
    assert response.status_code == 404 and "Denied" not in response.text
    assign(owner, org, author, [], common=True)
    assert author.get(draft).json()["revision"] == 1


def test_damaged_layout_blocks_publication_and_legacy_can_upgrade(
    operator: TestClient,
) -> None:
    author, org = organization(operator)
    url = org + "/article-drafts"
    reply = (
        author.post(url, json={"title": "Scope", "markdown": "# Atlas\n\n15 minutes."})
        .raise_for_status()
        .json()
    )
    draft = url + "/" + reply["id"]
    assert reply["structure"]["blocks"][0]["kind"] == "heading"
    with engine.begin() as conn:
        conn.execute(
            text("""UPDATE article_drafts SET article_layout=jsonb_set(
            article_layout,'{blocks,0,id}',to_jsonb(gen_random_uuid())) WHERE id=:id"""),
            {"id": reply["id"]},
        )
    for result in (
        author.get(draft),
        author.post(draft + "/publish", json={"revision": 1}),
    ):
        assert result.status_code == 503 and result.json()["code"] == "integrity_failed"
    assert author.get(org + "/documents").json()["total"] == 0
    with engine.begin() as conn:
        conn.execute(
            text("UPDATE article_drafts SET article_layout=NULL WHERE id=:id"),
            {"id": reply["id"]},
        )
    assert author.get(draft).json()["markdown"] == reply["markdown"]
    submitted = (
        author.post(draft + "/publish", json={"revision": 1}).raise_for_status().json()
    )
    drain()
    edition = (
        author.get(org + "/documents/" + submitted["id"] + "/versions/1/article")
        .raise_for_status()
        .json()
    )
    assert edition["structure"]["blocks"][0]["kind"] == "heading"


@pytest.mark.parametrize("event", ["before", "during"])
def test_worker_rechecks_layout_before_publication(
    operator: TestClient, event: str
) -> None:
    author, org = organization(operator)
    draft = start(author, org)
    author.put(
        draft,
        json={"title": "Support", "markdown": "## Atlas\n\n15 minutes", "revision": 1},
    ).raise_for_status()
    doc = (
        author.post(draft + "/publish", json={"revision": 2})
        .raise_for_status()
        .json()["id"]
    )

    def damage() -> None:
        with engine.begin() as conn:
            conn.execute(
                text("""UPDATE versions SET article_layout=jsonb_set(
                article_layout,'{blocks,0,id}',to_jsonb(gen_random_uuid())) WHERE document_id=:doc"""),
                {"doc": doc},
            )

    if event == "before":
        damage()
        drain()
    else:
        with patch.object(embeddings, "remote", wraps=fixtures.vectors) as call:

            def change(*args: object, **kwargs: object) -> object:
                from unittest.mock import DEFAULT

                damage()
                return DEFAULT

            call.side_effect = change
            drain()
            assert call.called
    document = author.get(org + "/documents/" + doc).raise_for_status().json()
    assert (
        document["published"] is None
        and document["latest"]["error"] == "integrity_failed"
    )
