"""An article attachment is evidence only for the active, complete publication."""

import json
from unittest.mock import patch
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from service import embeddings, generation, identity, parsers, retrieval, review
from service.db import engine
from service.errors import Problem
from service.schemas import Search
from service.visibility import visibility
from tests import fixtures
from tests.corpus import scan
from tests.test_access import add, create, organization, profile
from tests.test_article_attachments import BINARY, key, reserve
from tests.test_articles import start
from tests.test_folders import folder
from tests.test_knowledge import assign, configured, drain
from tests.test_recognitions import result


@pytest.fixture(autouse=True)
def deterministic(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(embeddings, "remote", fixtures.vectors)
    monkeypatch.setattr(generation, "request_provider", fixtures.reply)


def attach(
    client: TestClient,
    path: str,
    raw: bytes,
    name: str = "Policy.txt",
    revision: int = 1,
) -> str:
    slot = reserve(client, path, raw, name, revision)
    client.put(
        slot + f"/file?revision={revision + 1}", content=raw, headers=BINARY
    ).raise_for_status()
    drain()
    assert client.get(slot).json()["state"] == "ready"
    return slot.rsplit("/", 1)[1]


def publish(client: TestClient, path: str, revision: int = 2) -> str:
    result = (
        client.post(path + "/publish", json={"revision": revision})
        .raise_for_status()
        .json()
    )
    return str(result["id"])


@pytest.mark.parametrize("language", ["fr", "en"])
def test_scoped_attachment_recall_and_citation(
    operator: TestClient, language: str
) -> None:
    owner, org = organization(operator)
    other, elsewhere = organization(operator, "Outside")
    author = add(owner, org)
    reader = add(owner, org)
    configured(owner, org, "atlas")
    branch = create(owner, org, "branches", "Platform")
    api = create(owner, org, "teams", "API", branch)
    sibling = create(owner, org, "teams", "Network", branch)
    assign(owner, org, author, [api, sibling])
    owner.put(
        org + "/members/" + profile(reader)["id"],
        json={"role": "member", "active": True, "teams": [api], "grants": {}},
    ).raise_for_status()
    folder_id = folder(author, org, "Response", team_id=api)
    hidden = start(author, org, team_id=sibling, markdown="Network")
    forbidden = attach(
        author,
        hidden,
        "\n".join(
            f"# Code {i}\nIncident P1 P1 P1 P1 · 90 minutes. DO-NOT-SEND"
            for i in range(25)
        ).encode(),
        "Network.md",
    )
    hidden_doc = publish(author, hidden)
    drain()
    question = (
        "Quel délai pour un incident P1 ?"
        if language == "fr"
        else "What is the P1 response time?"
    )
    expected = (
        "Incident P1 · 15 minutes"
        if language == "fr"
        else "P1 response time · 15 minutes"
    )
    path = start(
        author, org, team_id=api, folder_id=folder_id, markdown="## Atlas\n\nSupport"
    )
    raw = ("## Atlas\n\n" + expected).encode()
    item = attach(author, path, raw, "P1.md")
    query = {"team_id": api, "question": question}
    assert reader.post(org + "/search", json=query).json() == []
    with patch.object(
        embeddings, "embed", side_effect=Problem("embedding_missing", 503)
    ):
        doc = publish(author, path)
        drain()
    base = org + "/documents/" + doc
    assert author.get(base).json()["latest"]["state"] == "failed"
    assert reader.post(org + "/search", json=query).json() == []
    author.post(base + "/retry").raise_for_status()
    drain()
    counts = []
    with Session(engine) as db:
        rights = visibility(
            db,
            UUID(org.split("/")[-1]),
            identity.identify(db, reader.cookies["corporate"]),
        )
        for hybrid in (False, True):
            hits = retrieval.search(
                db, rights, Search(question=question), hybrid=hybrid
            )
            assert all(str(hit.document_id) != hidden_doc for hit in hits)
            counts.append(int(any(expected in hit.body for hit in hits[:5])))
    print("Attachment", language, "Recall@5 lexical / hybrid", counts)
    assert counts == [1, 1]
    for selection in (
        {},
        {"team_id": api},
        {"branch_id": branch},
        {"folder_id": folder_id},
        {"document_ids": [doc]},
    ):
        results = reader.post(org + "/search", json={"question": question, **selection})
        hits_json = results.raise_for_status().json()
        assert any(expected in hit["body"] for hit in hits_json[:5])
        assert all(hit["document_id"] == doc for hit in hits_json)
    with patch.object(generation, "complete", wraps=generation.complete) as outbound:
        chat = reader.post(org + "/answers", json=query).raise_for_status().json()
        prompt = json.loads(outbound.call_args.args[-1])
        assert expected in str(prompt)
        for word in ("DO-NOT-SEND", forbidden, "90 minutes", "Network.md"):
            assert word not in str(prompt)
    answer = chat["turns"][0]
    assert "15 minutes" in answer["answer"]
    url = org + "/citations/" + answer["citations"][0]
    passage = reader.get(url).raise_for_status().json()
    origin = passage["origin"]
    assert origin["attachment"] == {
        "id": item,
        "filename": "P1.md",
        "position": 1,
        "downloadable": False,
    }
    assert origin["method"] == "native" and "article_block_id" not in origin
    assert (
        passage["document_id"] == doc
        and passage["section"] == "Atlas"
        and passage["version"] == 1
    )
    assert (
        owner.get(url).status_code
        == other.get(url.replace(org, elsewhere)).status_code
        == 404
    )
    file = org + "/article-attachments/" + item
    q = "?document_id=" + doc + "&version=1"
    assert reader.get(file + q).json()["items"][0]["body"] == passage["body"]
    assert reader.get(file + "/file" + q).status_code == 404
    assert (
        reader.post(org + "/search", json={**query, "team_id": sibling}).status_code
        == 404
    )
    assign(owner, org, reader, [])
    for request in (
        url,
        file + q,
        base + "/passages",
        org + "/conversations/" + chat["id"],
    ):
        assert reader.get(request).status_code == 404
    assert not reader.get(org + "/conversations").json()
    assert reader.post(org + "/search", json={"question": question}).json() == []


def test_identical_files_keep_distinct_stable_blocks_and_no_duplicates_on_restore(
    operator: TestClient,
) -> None:
    author, org = organization(operator)
    path = start(author, org, markdown="## Atlas\n\nReference")
    raw = b"Ref,Code\nAtlas,OPS-512\n"
    first = attach(author, path, raw, "First.csv")
    second = attach(author, path, raw, "Second.csv", 2)
    doc = publish(author, path, 3)
    drain()
    base = org + "/documents/" + doc
    records = author.get(base + "/passages").raise_for_status().json()
    cells = [
        p for p in records if p.get("location") and p["location"]["address"] == "B2"
    ]
    assert len(cells) == 2
    assert {c["origin"]["attachment"]["id"] for c in cells} == {first, second}
    assert len({c["origin"]["block_id"] for c in cells}) == 2
    assert all(c["origin"]["attachment"]["position"] == 4 for c in cells)
    for cell in cells:
        row = (
            author.get(org + "/citations/" + cell["id"] + "/row")
            .raise_for_status()
            .json()
        )
        assert row["total"] == 2
        assert row["items"][1]["passage_id"] == cell["id"]
    with engine.begin() as conn, pytest.raises(IntegrityError), conn.begin_nested():
        conn.execute(
            text("UPDATE passages SET attachment_id=gen_random_uuid() WHERE id=:id"),
            {"id": cells[0]["id"]},
        )
    edit = (
        author.post(base + "/draft", json={"expected_latest": 1})
        .raise_for_status()
        .json()
    )
    path = org + "/article-drafts/" + edit["id"]
    author.delete(path + "/attachments/" + first + "?revision=1").raise_for_status()
    publish(author, path)
    drain()
    current = author.get(base + "/passages").raise_for_status().json()
    b2 = next(
        p for p in current if p.get("location") and p["location"]["address"] == "B2"
    )
    assert b2["origin"] == cells[1]["origin"]
    author.post(
        base + "/versions/1/restore", json={"expected_latest": 2}
    ).raise_for_status()
    drain()
    restored = author.get(base + "/passages").raise_for_status().json()
    assert [p["origin"] for p in restored] == [p["origin"] for p in records]
    for archived in (True, False):
        author.put(
            org + "/library/archive", json={"document_ids": [doc], "archived": archived}
        ).raise_for_status()
        assert author.get(base + "/passages").status_code == (404 if archived else 200)
    author.delete(base).raise_for_status()
    assert author.get(base + "/passages").status_code == 404


def test_combined_budget_preserves_previous_index(operator: TestClient) -> None:
    author, org = organization(operator)
    path = start(author, org, markdown="Original")
    doc = publish(author, path, 1)
    drain()
    base = org + "/documents/" + doc
    edit = (
        author.post(base + "/draft", json={"expected_latest": 1})
        .raise_for_status()
        .json()
    )
    path = org + "/article-drafts/" + edit["id"]
    for i in (1, 2):
        attach(author, path, b"Atlas " * 14500, f"{i}.txt", i)
    with patch.object(embeddings, "embed") as sent:
        publish(author, path, 3)
        drain()
        sent.assert_not_called()
    report = author.get(base).raise_for_status().json()
    assert report["published"] == 1 and report["latest"]["error"] == "parser_limit"
    assert author.get(base + "/passages").json()[0]["body"] == "Original"


@pytest.mark.parametrize("share", [False, True])
def test_reviewed_scan_never_uses_markdown_as_the_original(
    operator: TestClient, share: bool
) -> None:
    author, org = organization(operator)
    path = start(author, org, markdown="Reader")
    image = scan()
    slot = reserve(author, path, image, "Atlas.png", downloadable=share)
    author.put(
        slot + "/file?revision=2", content=image, headers=BINARY
    ).raise_for_status()
    # Deterministic OCR at the parser boundary. The crop runs with the actual image.
    with patch.object(parsers, "run", return_value=result(1).chunks):
        drain()
    assert author.get(slot).json()["state"] == "review"
    author.post(
        slot + "/approve", json={"revision": 2}, headers=key()
    ).raise_for_status()
    doc = publish(author, path)
    drain()
    base = org + "/documents/" + doc
    proof = author.get(base + "/passages").raise_for_status().json()[-1]
    assert proof["origin"]["attachment"]["downloadable"] is share
    assert proof["origin"]["method"] == "ocr"
    url = base + "/versions/1/regions/" + str(proof["position"])
    with patch.object(review, "render", wraps=review.render) as render:
        response = author.get(url)
        if share:
            assert response.status_code == 200 and response.content.startswith(
                b"\x89PNG"
            )
            assert render.call_args.args[:2] == ("png", image)
        else:
            assert response.status_code == 404
            render.assert_not_called()
    author.delete(base).raise_for_status()
    assert author.get(url).status_code == 404
