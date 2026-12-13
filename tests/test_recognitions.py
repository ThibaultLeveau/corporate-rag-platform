"""Targeted OCR is a private comparison, never an implicit publication."""

from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from service import embeddings, generation, ingestion, page_jobs, review
from service.blocks import Chunk, ExtractedPage, Region
from service.db import engine
from service.errors import Problem
from tests import fixtures
from tests.ocr_checks import acceptance_pdf
from tests.test_access import add, create, organization
from tests.test_knowledge import assign, drain, file, publish
from tests.test_partial_publication import pages


@pytest.fixture(autouse=True)
def deterministic(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(embeddings, "remote", fixtures.vectors)
    monkeypatch.setattr(generation, "request_provider", fixtures.reply)


def draft(operator: TestClient) -> tuple[TestClient, TestClient, TestClient, str, str]:
    owner, org = organization(operator)
    author, editor = add(owner, org), add(owner, org)
    team = create(
        owner, org, "teams", "Atlas", create(owner, org, "branches", "Division")
    )
    for member in (editor, author):
        assign(owner, org, member, [team])
    path = org + "/documents/" + publish(author, org, "Atlas", b"Archive", team_id=team)
    drain()
    author.post(
        path + "/versions", json=file(acceptance_pdf(), "pdf")
    ).raise_for_status()
    with patch.object(page_jobs, "parse_page", side_effect=pages()):
        drain()
    v = path + "/versions/2"
    author.post(
        v + "/review",
        json={
            "action": "correct",
            "position": 1,
            "body": "P1 sous 15 minutes",
            "revision": 1,
            "reason": "number",
        },
    ).raise_for_status()
    return owner, author, editor, org, v


def key() -> dict[str, str]:
    return {"Idempotency-Key": str(uuid4())}


def result(n: int) -> ExtractedPage:
    region = Region(left=0.1, top=0.1, right=0.8, bottom=0.8, confidence=96)
    return ExtractedPage(
        number=n,
        total=4,
        status="ocr",
        scanned=True,
        chunks=[Chunk(page=n, location=region, body=f"Trial {n}")],
    )


REQUEST = {"revision": 2, "mode": "force", "language": "fr", "pages": [1, 4]}


def test_select_apply_and_replay(operator: TestClient) -> None:
    owner, author, editor, _, v = draft(operator)
    path = v.split("/versions")[0]
    start = v + "/recognitions"
    header = key()
    invalid: list[tuple[dict[str, object], int]] = [
        ({"pages": []}, 422),
        ({"pages": [True]}, 422),
        ({"pages": [1, 1]}, 422),
        ({"pages": [5]}, 422),
        ({"revision": 1}, 409),
    ]
    for changes, code in invalid:
        assert (
            editor.post(start, json={**REQUEST, **changes}, headers=header).status_code
            == code
        )
    assert owner.post(start, json=REQUEST, headers=header).status_code == 404
    response = editor.post(start, json=REQUEST, headers=header)
    assert response.status_code == 202
    status = response.headers["Location"]
    assert status == start + "/" + response.json()["id"]
    assert (
        editor.post(start, json=REQUEST, headers=header).headers["Location"] == status
    )
    assert (
        editor.post(
            start, json={**REQUEST, "language": "en"}, headers=header
        ).status_code
        == 409
    )
    assert editor.get(status).json()["state"] == "pending"
    assert editor.get(status + "/pages/1/original").status_code == 404
    with (
        patch.object(
            page_jobs, "parse_page", side_effect=[result(1), result(4)]
        ) as call,
        patch.object(page_jobs, "PAGES_PER_TURN", 1),
        patch.object(embeddings, "remote") as sent,
        patch.object(generation, "complete") as chat,
    ):
        assert ingestion.process()
        assert editor.get(status).json()["processed"] == 1
        assert "Trial" not in editor.get(status).text
        drain()
        sent.assert_not_called()
        chat.assert_not_called()
    assert [c.args[2] for c in call.call_args_list] == [1, 4]
    assert [c.args[3] for c in call.call_args_list] == [1, 2]
    assert all(
        c.args[1].force and c.args[1].languages == "fr" for c in call.call_args_list
    )
    assert author.get(path + "/passages").json()[0]["body"] == "Archive"
    assert owner.get(status).status_code == 404
    assert author.get(status + "?page=2").status_code == 404
    assert editor.get(status + "/pages/2/original").status_code == 404
    assert (
        editor.get(status + "/pages/4/original")
        .raise_for_status()
        .content.startswith(b"\x89PNG")
    )
    compared = editor.get(status + "?page=4").raise_for_status().json()
    assert compared["state"] == "ready" and compared["before"] == []
    assert compared["after"][0]["body"] == "Trial 4"
    assert "77 minutes" not in str(compared)
    current = author.get(v + "/review").json()
    assert current["recognition_id"] == response.json()["id"]
    rev = current["revision"]
    assert (
        author.post(
            v + "/review",
            json={"revision": rev, "action": "approve", "excluded_pages": [1, 4]},
        ).status_code
        == 409
    )
    decision = status + "/decision"
    accept = {"action": "apply", "revision": rev}
    assert (
        editor.put(
            decision, json={**accept, "revision": rev - 1}, headers=key()
        ).status_code
        == 409
    )
    assert owner.put(decision, json=accept, headers=key()).status_code == 404
    vote = key()
    with ThreadPoolExecutor(2) as pool:
        replies = list(
            pool.map(
                lambda c: c.put(decision, json=accept, headers=vote).status_code,
                [editor, author],
            )
        )
    assert sorted(replies) == [200, 409]
    winner = editor if replies[0] == 200 else author
    assert winner.put(decision, json=accept, headers=vote).json()["state"] == "applied"
    assert (
        winner.put(
            decision, json={**accept, "action": "discard"}, headers=vote
        ).status_code
        == 409
    )
    assert editor.post(start, json=REQUEST, headers=header).json()["state"] == "applied"
    assert "Trial" not in editor.get(status).text
    assert editor.get(status + "/pages/4/original").status_code == 404
    changed = author.get(v + "/review").json()
    assert not changed.get("excluded_pages")
    assert [x["chunk"]["body"] for x in changed["items"]] == [
        "Trial 1",
        "P1 sous 15 minutes",
        "Trial 4",
    ]
    assert author.get(v + "/corrections").json()["total"] == 1
    assert author.get(v + "/pages").json()["attention"] == 0
    assert author.get(path).json()["published"] == 1
    author.post(
        v + "/review", json={"action": "approve", "revision": changed["revision"]}
    ).raise_for_status()
    with patch.object(page_jobs, "parse_page") as reread:
        drain()
        reread.assert_not_called()
    assert [x["page"] for x in author.get(path + "/passages").json()] == [1, 2, 4]
    with engine.begin() as conn:
        assert not conn.scalar(text("SELECT 1 FROM ocr_run_pages"))
    author.delete(path).raise_for_status()
    with engine.begin() as conn:
        assert not conn.scalar(
            text("SELECT 1 FROM ocr_runs WHERE document_id=:doc"),
            {"doc": path.split("/")[-1]},
        )


@pytest.mark.parametrize(
    "event",
    [
        "discard",
        "expired",
        "tamper",
        "lease",
        "author",
        "editor",
        "deleted",
        "replaced",
        "preview",
    ],
)
def test_abandon_or_interrupt(operator: TestClient, event: str) -> None:
    owner, author, editor, org, v = draft(operator)
    path = v.split("/versions")[0]
    status = (
        editor.post(v + "/recognitions", json={**REQUEST, "pages": [2]}, headers=key())
        .raise_for_status()
        .headers["Location"]
    )
    if event == "lease":
        job = ingestion.claim()
        assert job
        with engine.begin() as conn:
            conn.execute(
                text("UPDATE versions SET available=now() WHERE lease=:lease"),
                job.model_dump(),
            )
        with pytest.raises(Problem):
            ingestion.ingest_version(job)

    def parse(*args: object) -> ExtractedPage:
        with engine.begin() as conn:
            assert not conn.scalar(
                text(
                    "SELECT 1 FROM pg_stat_activity WHERE datname=current_database() AND state='idle in transaction'"
                )
            )
        if event == "deleted":
            author.delete(path).raise_for_status()
        if event == "replaced":
            author.post(path + "/versions", json=file(b"New")).raise_for_status()
        if event in ("author", "editor"):
            actor = author if event == "author" else editor
            assign(owner, org, actor, [])
            assert actor.get(status).status_code == 404
        return result(2)

    with patch.object(page_jobs, "parse_page", side_effect=parse):
        drain()
    if event in ("deleted", "replaced", "editor", "author"):
        if event in ("deleted", "replaced"):
            assert editor.get(status).status_code == 404
        else:
            remaining = author if event == "editor" else editor
            assert remaining.get(path).json()["published"] == 1
            assert remaining.get(status + "/pages/2/original").status_code == 404
    else:
        compared = editor.get(status).raise_for_status().json()
        assert compared["before"][0]["body"] == "P1 sous 15 minutes"
        assert compared["after"][0]["body"] == "Trial 2"
        if event == "preview":

            def revoke(*args: object) -> bytes:
                assign(owner, org, editor, [])
                return b"secret"

            with patch.object(review, "render", side_effect=revoke):
                response = editor.get(status + "/pages/2/original")
                assert response.status_code == 404 and b"secret" not in response.content
        if event == "expired":
            with engine.begin() as conn:
                conn.execute(text("UPDATE ocr_runs SET expires_at=now()"))
            assert "Trial" not in author.get(status).text
            ingestion.purge()
        else:
            if event == "tamper":
                with engine.begin() as conn:
                    conn.execute(text("UPDATE ocr_run_pages SET payload='tampered'"))
                assert author.get(status).status_code == 503
                assert (
                    author.put(
                        status + "/decision",
                        json={"action": "apply", "revision": compared["revision"]},
                        headers=key(),
                    ).status_code
                    == 503
                )
            author.put(
                status + "/decision",
                json={"action": "discard", "revision": compared["revision"]},
                headers=key(),
            ).raise_for_status()
        old = author.get(v + "/review").json()
        assert "P1 sous 15 minutes" in str(old) and "Trial" not in str(old)
        assert not old.get("recognition_id") and old["excluded_pages"] == [1, 4]
    with engine.begin() as conn:
        assert not conn.scalar(text("SELECT 1 FROM ocr_run_pages"))


def test_removing_last_text_requires_discard(operator: TestClient) -> None:
    _, author, _, _, v = draft(operator)
    status = (
        author.post(
            v + "/recognitions",
            json={**REQUEST, "pages": [2], "mode": "disabled"},
            headers=key(),
        )
        .raise_for_status()
        .headers["Location"]
    )
    with patch.object(
        page_jobs,
        "parse_page",
        return_value=ExtractedPage(number=2, total=4, status="disabled", chunks=[]),
    ) as scan:
        drain()
        assert not scan.call_args.args[1].enabled
    compared = author.get(status).raise_for_status().json()
    assert compared["after"] == []
    revision = compared["revision"]
    assert (
        author.put(
            status + "/decision",
            json={"action": "apply", "revision": revision},
            headers=key(),
        ).status_code
        == 422
    )
    author.put(
        status + "/decision",
        json={"action": "discard", "revision": revision},
        headers=key(),
    ).raise_for_status()
    assert "P1 sous 15 minutes" in author.get(v + "/review").text


def test_oversized_trial_preserves_last_review(operator: TestClient) -> None:
    _, author, _, _, v = draft(operator)
    status = (
        author.post(v + "/recognitions", json=REQUEST, headers=key())
        .raise_for_status()
        .headers["Location"]
    )
    with patch.object(
        page_jobs, "parse_page", side_effect=[result(1), Problem("parser_limit", 422)]
    ):
        drain()
    assert author.get(status).json()["state"] == "failed"
    path = v.split("/versions")[0]
    assert author.get(path).json()["latest"]["retryable"]
    author.post(path + "/retry").raise_for_status()
    assert "P1 sous 15 minutes" in author.get(v + "/review").text
    with engine.begin() as conn:
        assert not conn.scalar(text("SELECT 1 FROM ocr_run_pages"))
