"""A change in a private article must not reach a reader before an atomic cutover."""

import json
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from service import embeddings, generation
from service.db import engine
from service.errors import Problem
from tests import fixtures
from tests.test_access import add, create, organization, profile
from tests.test_articles import start, submit
from tests.test_knowledge import assign, configured, drain


@pytest.fixture(autouse=True)
def deterministic(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(embeddings, "remote", fixtures.vectors)
    monkeypatch.setattr(generation, "request_provider", fixtures.reply)


@pytest.mark.parametrize("language", ["fr", "en"])
def test_article_cutover_and_exact_heading(operator: TestClient, language: str) -> None:
    owner, org = organization(operator)
    configured(owner, org, "atlas")
    author = add(owner, org)
    reader = add(owner, org)
    team = create(
        owner, org, "teams", "API", create(owner, org, "branches", "Platform")
    )
    assign(owner, org, author, [team])
    owner.put(
        org + "/members/" + profile(reader)["id"],
        json={
            "role": "member",
            "active": True,
            "teams": [team],
            "grants": {},
        },
    ).raise_for_status()
    draft = start(author, org, team_id=team)
    title = "Astreinte" if language == "fr" else "On-call"
    question = (
        "Quel délai pour un incident P1 ?"
        if language == "fr"
        else "What is the P1 response time?"
    )
    first = f"## {title}\n\nAtlas\n\n## {title}\n\nIncident P1 · 15 minutes"
    second = first.replace("15 minutes", "5 minutes")
    doc = submit(author, draft, first)
    path = org + "/documents/" + doc
    drain()
    v1 = path + "/versions/1/article"
    blocks = reader.get(v1).raise_for_status().json()["structure"]["blocks"]
    heading = blocks[2]["id"]
    assert blocks[0]["id"] != heading
    query = {"team_id": team, "document_ids": [doc], "question": question}

    def check(number: int, delay: str) -> str:
        expected = f"Incident P1 · {delay} minutes"
        absent = second.split("\n")[-1] if number != 2 else first.split("\n")[-1]
        hits = reader.post(org + "/search", json=query).raise_for_status().json()
        assert any(expected in hit["body"] for hit in hits[:5])
        with patch.object(
            generation, "complete", wraps=generation.complete
        ) as outbound:
            answer = (
                reader.post(org + "/answers", json=query)
                .raise_for_status()
                .json()["turns"][0]
            )
            sent = json.loads(outbound.call_args.args[-1])
            assert expected in str(sent) and absent not in str(sent)
        assert f" {delay} minutes" in answer["answer"]
        assert isinstance(answer["citations"][0], str)
        citation = org + "/citations/" + answer["citations"][0]
        passage = reader.get(citation).raise_for_status().json()
        assert passage["document_id"] == doc and passage["version"] == number
        assert passage["section"] == title and expected in passage["body"]
        assert passage["origin"]["method"] == "article"
        match = passage["origin"].get("article_block_id") == heading
        print(
            "Article", language, "v", number, "Recall@5", 1, "exact heading", int(match)
        )
        assert match and any(hit == passage for hit in hits)
        return citation

    revision = (
        author.post(path + "/draft", json={"expected_latest": 1})
        .raise_for_status()
        .json()
    )
    private = org + "/article-drafts/" + revision["id"]
    changes = {"title": "Support", "markdown": second, "revision": 1}
    saved = author.put(private, json=changes).raise_for_status().json()
    assert saved["structure"]["blocks"][2]["id"] == heading
    assert author.put(private, json={**changes, "markdown": "Stale"}).status_code == 409
    assert reader.get(private).status_code == 404
    assert reader.post(path + "/draft", json={"expected_latest": 1}).status_code == 403
    old = check(1, "15")
    with patch.object(
        embeddings, "embed", side_effect=Problem("embedding_missing", 503)
    ):
        author.post(private + "/publish", json={"revision": 2}).raise_for_status()
        drain()
    assert author.get(path).json()["latest"]["state"] == "failed"
    assert reader.get(path + "/versions/2/article").status_code == 404
    check(1, "15")
    assert reader.get(old).status_code == 200
    recovered = (
        author.post(path + "/draft", json={"expected_latest": 2})
        .raise_for_status()
        .json()
    )
    recovered_path = org + "/article-drafts/" + recovered["id"]
    diff_url = recovered_path + "/publication-comparison?revision=1"
    result = author.get(diff_url).raise_for_status().json()
    assert result["draft"] == second and result["published"] == first
    assert result["version"] == 1 and recovered["base_version"] == 2
    assert reader.get(diff_url).status_code == 404
    author.delete(recovered_path + "?revision=1").raise_for_status()
    author.post(path + "/retry", params={"expected_latest": 2}).raise_for_status()
    drain()
    assert reader.get(old).status_code == reader.get(v1).status_code == 404
    current = check(2, "5")
    assert author.put(private, json=changes).status_code == 404
    assert owner.get(current).status_code == 404
    author.post(
        path + "/versions/1/restore", json={"expected_latest": 2}
    ).raise_for_status()
    drain()
    assert reader.get(current).status_code == 404
    restored = check(3, "15")
    assign(owner, org, reader, [])
    for url in (path, path + "/versions/3/article", restored):
        assert reader.get(url).status_code == 404
    assert reader.post(org + "/search", json=query).status_code == 404


def test_long_article_code_and_duplicate_tables(operator: TestClient) -> None:
    author, org = organization(operator)
    draft = start(author, org)
    source = "## Atlas\n\n" + ("journal " * 96) + "\n\n```text\nVDD_IO\n```\n\n"
    source += "| Ref | Code |\n|---|---|\n| API | PDK_3.4 |\n\n" * 2
    doc = submit(author, draft, source)
    drain()
    path = org + "/documents/" + doc
    layout = (
        author.get(path + "/versions/1/article")
        .raise_for_status()
        .json()["structure"]["blocks"]
    )
    records = author.get(path + "/passages").raise_for_status().json()
    cell = [
        p for p in records if p.get("location") and p["location"]["address"] == "B2"
    ]
    assert len(cell) == 2
    assert [p["origin"]["article_block_id"] for p in cell] == [
        b["id"] for b in layout if b["kind"] == "table"
    ]
    assert all(p["location"]["value"] == "PDK_3.4" for p in cell)
    with engine.begin() as conn:
        assert conn.scalar(
            text(
                "SELECT bool_and(article_index IS NOT NULL) FROM passages WHERE document_id=:id"
            ),
            {"id": doc},
        )
    assert all(
        p["origin"]["article_block_id"] in {b["id"] for b in layout} for p in records
    )
