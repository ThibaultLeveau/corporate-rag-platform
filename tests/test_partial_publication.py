"""An incomplete page and all of its regions must stay outside the index."""

import json
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from service import embeddings, generation, page_jobs
from service.blocks import Chunk, ExtractedPage, Region
from service.db import engine
from service.errors import Problem
from tests import fixtures
from tests.ocr_checks import acceptance_pdf
from tests.test_access import add, create, organization
from tests.test_knowledge import QUESTION, assign, configured, drain, file, publish


@pytest.fixture(autouse=True)
def deterministic(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(embeddings, "remote", fixtures.vectors)
    monkeypatch.setattr(generation, "request_provider", fixtures.reply)


def pages() -> list[ExtractedPage]:
    area = Region(left=0.1, top=0.2, right=0.7, bottom=0.6, confidence=97)
    return [
        ExtractedPage(
            number=1,
            total=4,
            status="disabled",
            chunks=[Chunk(page=1, body="P1 99 minutes")],
        ),
        ExtractedPage(
            number=2,
            total=4,
            status="ocr",
            scanned=True,
            chunks=[Chunk(page=2, body="P1 sous 51 minutes", location=area)],
        ),
        ExtractedPage(number=3, total=4, status="blank", chunks=[]),
        ExtractedPage(
            number=4,
            total=4,
            status="failed",
            error="ocr_failed",
            scanned=True,
            chunks=[Chunk(page=4, body="P1 77 minutes")],
        ),
    ]


def test_confirmation_is_exact_search_and_history_follow_the_source(
    operator: TestClient,
) -> None:
    owner, org = organization(operator)
    configured(owner, org, "atlas")
    editor, reader = add(owner, org), add(owner, org)
    team = create(
        owner, org, "teams", "Atlas", create(owner, org, "branches", "Division")
    )
    assign(owner, org, editor, [team])
    assign(owner, org, reader, [team])
    doc = publish(editor, org, "Atlas", b"Archive", team_id=team)
    path = org + "/documents/" + doc
    drain()
    raw = acceptance_pdf()
    version = path + "/versions/2"
    review = version + "/review"
    editor.post(path + "/versions", json=file(raw, "pdf")).raise_for_status()
    with (
        patch.object(page_jobs, "parse_page", side_effect=pages()),
        patch.object(embeddings, "remote") as sent,
    ):
        drain()
        sent.assert_not_called()
    pending = editor.get(path).json()
    assert (
        pending["published"] == 1 and pending["latest"]["details"]["state"] == "review"
    )
    assert reader.get(path + "/passages").json()[0]["body"] == "Archive"
    assert reader.get(version + "/file").status_code == 404
    draft = editor.get(review).raise_for_status().json()
    assert draft["excluded_pages"] == pending["latest"]["excluded_pages"] == [1, 4]
    assert draft["total"] == 1 and draft["items"][0]["chunk"]["page"] == 2
    assert "99 minutes" not in str(draft) and "77 minutes" not in str(draft)
    rev = draft["revision"]
    approval = {"action": "approve", "revision": rev}
    assert editor.post(review, json=approval).status_code == 409
    for wrong in [[1], [1, 3, 4], [4, 1], [1, 4, 4]]:
        assert (
            editor.post(review, json={**approval, "excluded_pages": wrong}).status_code
            == 409
        )
    for invalid in [[True, 4], [1, 301], [-1]]:
        assert (
            editor.post(
                review, json={**approval, "excluded_pages": invalid}
            ).status_code
            == 422
        )
    approval["excluded_pages"] = [1, 4]
    assert owner.post(review, json=approval).status_code == 404
    assert editor.post(review, json={**approval, "action": "reject"}).status_code == 422
    editor.post(
        review,
        json={
            "action": "correct",
            "position": 1,
            "body": "P1 sous 15 minutes",
            "revision": rev,
            "reason": "number",
        },
    ).raise_for_status()
    assert editor.post(review, json=approval).status_code == 409
    approval["revision"] = rev + 1
    headers = {"Idempotency-Key": str(uuid4())}
    with ThreadPoolExecutor(2) as pool:
        results = list(
            pool.map(
                lambda client: (
                    client.post(review, json=approval, headers=headers).status_code
                ),
                [editor, reader],
            )
        )
    # A serialized second submit no longer sees a pending review.
    assert sorted(results) == [200, 404]
    winner = next(
        client
        for client, status in zip([editor, reader], results, strict=True)
        if status == 200
    )
    assert winner.post(review, json=approval, headers=headers).status_code == 200
    assert winner.post(
        review, json={**approval, "excluded_pages": [1]}, headers=headers
    ).json() == {"code": "conflict"}
    with (
        patch.object(page_jobs, "parse_page") as reread,
        patch.object(embeddings, "remote", wraps=fixtures.vectors) as vectors,
    ):
        drain()
        reread.assert_not_called()
        assert "15 minutes" in str(vectors.call_args_list)
        assert not any(
            x in str(vectors.call_args_list)
            for x in ("99 minutes", "77 minutes", "51 minutes")
        )
    assert reader.get(path).json()["latest"]["excluded_pages"] == [1, 4]
    assert reader.get(path + "/versions").json()[0]["excluded_pages"] == [1, 4]
    assert reader.get(version + "/diagnostic").json()["excluded_pages"] == [1, 4]
    for suffix in ("/pages", "/corrections", "/blocks"):
        assert reader.get(version + suffix).raise_for_status().json()[
            "excluded_pages"
        ] == [1, 4]
    for suffix in ("/regions/1", "/corrections/2/region"):
        assert (
            reader.get(version + suffix).raise_for_status().headers["X-Excluded-Pages"]
            == "1,4"
        )
    original = reader.get(version + "/file").raise_for_status()
    assert original.content == raw and original.headers["X-Excluded-Pages"] == "1,4"
    query = {"team_id": team, "question": QUESTION}
    results_search = reader.post(org + "/search", json=query).raise_for_status().json()
    assert len(results_search) == 1 and results_search[0]["excluded_pages"] == [1, 4]
    assert results_search[0]["page"] == 2
    with patch.object(generation, "complete", wraps=generation.complete) as outbound:
        session = reader.post(org + "/answers", json=query).raise_for_status().json()
        sent = json.loads(outbound.call_args.args[-1])
        assert all(
            x not in str(sent) for x in ("99 minutes", "77 minutes", "51 minutes")
        )
    turn = session["turns"][0]
    assert "15 minutes" in turn["answer"]
    limitation = [
        {"document_id": doc, "version": 2, "title": "Atlas", "excluded_pages": [1, 4]}
    ]
    assert turn["partial_sources"] == limitation
    citation = org + "/citations/" + turn["citations"][0]
    assert (
        reader.get(citation).json()
        == reader.get(path + "/passages").json()[0]
        == results_search[0]
    )
    history = org + "/conversations/" + session["id"]
    reply = (
        reader.post(
            org + "/answers",
            json={
                **query,
                "conversation_id": session["id"],
                "question": "Et le taux ?",
            },
        )
        .raise_for_status()
        .json()
    )
    assert reply["turns"][-1]["partial_sources"] == limitation
    assert reader.get(history).json()["turns"] == reply["turns"]
    assign(owner, org, reader, [])
    for url in (path, version + "/file", citation, history, review):
        assert reader.get(url).status_code == 404
    assert reader.get(org + "/conversations").json() == []
    editor.post(path + "/versions", json=file(b"New policy")).raise_for_status()
    assert editor.get(path).json()["published_excluded_pages"] == [1, 4]
    drain()
    assert editor.get(citation).status_code == 404
    editor.post(version + "/restore", json={"expected_latest": 3}).raise_for_status()
    with patch.object(page_jobs, "parse_page") as reread:
        drain()
        reread.assert_not_called()
    restored = path + "/versions/4"
    assert editor.get(path).json()["published"] == 3
    copy = editor.get(restored + "/review").raise_for_status().json()
    assert (
        copy["excluded_pages"] == [1, 4]
        and copy["items"][0]["chunk"]["body"] == "P1 sous 15 minutes"
    )
    assert editor.get(restored + "/pages").json()["attention"] == 2
    editor.post(
        restored + "/review", json={**approval, "revision": copy["revision"]}
    ).raise_for_status()
    drain()
    assert editor.get(path).json()["published"] == 4
    assert editor.get(path + "/passages").json()[0]["excluded_pages"] == [1, 4]
    editor.delete(path).raise_for_status()
    with engine.begin() as conn:
        assert not conn.scalar(
            text("SELECT 1 FROM extraction_pages WHERE document_id=:doc"), {"doc": doc}
        )


def test_partial_review_rejection_is_recoverable_without_implicit_approval(
    operator: TestClient,
) -> None:
    owner, org = organization(operator)
    owner.put(org + "/capture", json={"enabled": False}).raise_for_status()
    doc = publish(owner, org, "Atlas", acceptance_pdf(), "pdf")
    path = org + "/documents/" + doc
    review = path + "/versions/1/review"
    for attempt in range(2):
        drain()
        current = owner.get(review).raise_for_status().json()
        assert current["excluded_pages"] == [2, 4] and current["total"] == 1
        assert not owner.get(path).json()["published"]
        owner.post(
            review, json={"action": "reject", "revision": current["revision"]}
        ).raise_for_status()
        assert owner.get(review).status_code == 404
        result = owner.get(path).json()["latest"]
        assert result["error"] == "review_rejected" and not result.get("excluded_pages")
        if not attempt:
            owner.post(path + "/retry").raise_for_status()


@pytest.mark.parametrize("event", ["parser_limit", "integrity_failed", "encrypted"])
def test_hard_errors_cannot_be_approved_as_partial(
    operator: TestClient, event: str
) -> None:
    owner, org = organization(operator)
    path = org + "/documents/" + publish(owner, org, "Atlas", acceptance_pdf(), "pdf")
    with (
        patch.object(
            page_jobs, "parse_page", side_effect=[*pages()[:2], Problem(event, 422)]
        ),
        patch.object(embeddings, "remote") as sent,
    ):
        drain()
        sent.assert_not_called()
    assert owner.get(path).json()["latest"]["error"] == event
    assert owner.get(path + "/versions/1/review").status_code == 404
    assert owner.get(path + "/passages").json() == []
