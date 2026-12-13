"""Local capture, human approval and revocation on the real publication path."""

from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import text

from service import embeddings, generation, ingestion, library, page_jobs, review
from service.blocks import CaptureSettings, Chunk, ExtractedPage, Region
from service.db import engine
from service.errors import Problem
from tests import fixtures
from tests.corpus import pdf, scan
from tests.test_access import add, create, organization
from tests.test_knowledge import QUESTION, assign, configured, drain, file, publish


@pytest.fixture(autouse=True)
def deterministic(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(embeddings, "remote", fixtures.vectors)
    monkeypatch.setattr(generation, "request_provider", fixtures.reply)


def test_settings_isolation_and_policy(operator: TestClient) -> None:
    owner, path = organization(operator)
    foreign, other = organization(operator, "Orion")
    url = path + "/capture"
    config = owner.get(url).json()
    assert config == CaptureSettings().model_dump()
    for actor in [add(owner, path), add(owner, path, "admin")]:
        assert actor.get(url).status_code == 403
        assert actor.put(url, json=config).status_code == 403
    assert foreign.put(url, json=config).status_code == 404
    for invalid in [
        {"threshold": 0},
        {"page_limit": 101},
        {"languages": "url"},
        {"enabled": "false"},
        {"host": "example"},
    ]:
        assert owner.put(url, json=invalid).status_code == 422
    assert owner.put(url, json={"enabled": False}).is_success
    assert foreign.get(other + "/capture").json() == config
    assert (
        owner.post(
            path + "/documents", json={"title": "Photo", **file(scan(), "txt")}
        ).status_code
        == 422
    )
    assert (
        owner.post(
            path + "/documents", json={"title": "Photo", **file(scan(), "jpg")}
        ).status_code
        == 422
    )
    doc = publish(owner, path, "Atlas", scan(), "png")
    assert owner.put(url, json=config).status_code == 409
    drain()
    assert (
        owner.get(path + "/documents/" + doc).json()["latest"]["error"]
        == "ocr_disabled"
    )
    assert owner.put(url, json=config).is_success
    region = Region(left=0.1, top=0.2, right=0.9, bottom=0.6, confidence=80)
    lines = [Chunk(body="Atlas", location=region, page=1)]
    assert not review.requires_review(CaptureSettings(), lines)
    assert review.requires_review(CaptureSettings(threshold=81), lines)
    assert review.requires_review(CaptureSettings(validation="scans"), lines)
    assert not review.requires_review(
        CaptureSettings(validation="scans"), [Chunk(body="Atlas")]
    )
    corrupted = b"\x89PNG\r\n\x1a\nempty"
    with pytest.raises(Problem, match="invalid_file"):
        ingestion.extract("png", corrupted)
    with (
        patch("service.scans.MAX_PIXELS", 10),
        pytest.raises(ValueError, match="parser_limit"),
    ):
        from service.scans import frames

        list(frames("png", scan(), 1))


def test_review_replace_and_revoke(
    operator: TestClient, caplog: pytest.LogCaptureFixture
) -> None:
    owner, path = organization(operator)
    author, editor, peer = [add(owner, path) for _ in range(3)]
    branch = create(owner, path, "branches", "Division")
    team = create(owner, path, "teams", "Atlas", branch)
    sibling = create(owner, path, "teams", "B", branch)
    assign(owner, path, author, [team])
    assign(owner, path, editor, [team])
    assign(owner, path, peer, [sibling])
    other, _ = organization(operator, "Other")
    configured(owner, path, "synthetic")
    identity = publish(author, path, "Policy", b"Old version", "txt", team_id=team)
    drain()
    doc = path + "/documents/" + identity
    versions = doc + "/versions"
    url = versions + "/2/review"
    visual = versions + "/2/regions/1"
    assert author.post(versions, json=file(scan(), "png")).is_success
    region = Region(left=0.02, top=0.45, right=0.47, bottom=0.62, confidence=54)
    # This deterministic recognizer simulates a single bad line for the authorization tests.
    with (
        patch.object(
            page_jobs,
            "parse_image",
            return_value=ExtractedPage(
                number=1,
                total=1,
                status="ocr",
                scanned=True,
                chunks=[
                    Chunk(body="Incident P1 : I5 minutes", location=region, page=1)
                ],
            ),
        ),
        patch.object(embeddings, "encode") as encode,
    ):
        drain()
        encode.assert_not_called()
    data = editor.get(url).json()
    assert data["total"] == 1 and data["revision"] == 1
    assert not editor.get(url + "?offset=1").json()["items"]
    assert author.get(doc).json()["published"] == 1
    assert author.get(doc + "/passages").json()[0]["body"] == "Old version"
    assert author.get(versions + "/2/file").status_code == 404
    assert not ingestion.claim()
    action = {
        "action": "correct",
        "revision": 1,
        "position": 1,
        "body": "Incident P1 : 15 minutes",
    }
    for actor in (peer, owner, other):
        assert actor.get(url).status_code == actor.get(visual).status_code == 404
        assert actor.post(url, json=action).status_code == 404
    assert (
        author.put(
            path + "/library/archive",
            json={"document_ids": [identity], "archived": True},
        ).status_code
        == 409
    )
    assert author.post(url, json={**action, "action": "approve"}).status_code == 422
    assert author.post(url, json={**action, "body": "\u00ad"}).status_code == 422
    assert author.post(url, json={**action, "position": 2}).status_code == 404
    assert editor.get(visual[:-1] + "2").status_code == 404
    shown = editor.get(visual)
    assert (
        shown.headers["content-type"] == "image/png"
        and "no-store" in shown.headers["cache-control"]
    )
    assert Image.open(BytesIO(shown.content)).width < 1400
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(
            pool.map(lambda c: c.post(url, json=action).status_code, [editor, author])
        )
        assert sorted(results) == [200, 409]
    assert (
        editor.post(url, json={"action": "approve", "revision": 1}).status_code == 409
    )
    assert editor.post(url, json={"action": "approve", "revision": 2}).is_success
    assert editor.get(url).status_code == 404
    assign(owner, path, editor, [])
    with patch.object(embeddings, "encode") as encode:
        drain()
        encode.assert_not_called()
    assert author.get(doc).json()["published"] == 1
    assert author.get(doc).json()["latest"]["state"] == "failed"
    assert author.post(doc + "/retry").json()["latest"]["details"]["state"] == "review"
    revision = author.get(url).json()["revision"]
    assert author.post(url, json={"action": "approve", "revision": revision}).is_success
    with patch.object(embeddings, "encode", wraps=embeddings.encode) as encode:
        drain()
        assert encode.call_args.args[-1] == [action["body"]]
    result = author.get(doc).json()
    assert result["published"] == 2
    assert result["latest"]["corrected_count"] == result["latest"]["ocr_count"] == 1
    assert author.get(visual).content == shown.content
    assert editor.get(visual).status_code == 404
    query = {"team_id": team, "question": QUESTION}
    results_list = author.post(path + "/search", json=query).json()
    assert results_list[0]["location"]["corrected"] and results_list[0]["position"] == 1
    assert results_list[0]["body"] == action["body"]
    print(
        "Corrected scan Recall@5",
        float(any(r["document_id"] == identity for r in results_list[:5])),
    )
    answer = author.post(path + "/answers", json=query).json()["turns"][0]
    assert "15 minutes" in answer["answer"]
    citation = path + "/citations/" + answer["citations"][0]
    assert author.get(citation).json()["location"]["confidence"] == 54
    assert author.post(versions, json=file(b"Third")).is_success
    drain()
    assert author.get(visual).status_code == 404
    assert (
        author.post(versions + "/2/restore", json={"expected_latest": 3}).status_code
        == 202
    )
    job = ingestion.claim()
    assert job and ingestion.ingest_version(job) == "review"
    fourth = versions + "/4/review"
    assert author.get(fourth).json()["items"][0]["chunk"]["body"] == action["body"]
    assert author.post(fourth, json={"action": "approve", "revision": 1}).is_success
    drain()
    assert author.get(versions + "/4/regions/1").content == shown.content
    assert author.get(visual).status_code == author.get(citation).status_code == 404
    assert str(action["body"]) not in caplog.text
    with engine.begin() as conn:
        assert not conn.scalar(
            text(
                "SELECT 1 FROM versions WHERE document_id=:doc AND working_copy IS NOT NULL"
            ),
            {"doc": identity},
        )


def test_pdf_and_review_disposal(operator: TestClient) -> None:
    owner, path = organization(operator)
    reader = add(owner, path)
    assert owner.put(path + "/capture", json={"validation": "all"}).is_success
    identity = publish(owner, path, "Guide", pdf(), "pdf")
    doc = path + "/documents/" + identity
    versions = doc + "/versions"
    draft = versions + "/1/review"
    preview = versions + "/1/regions/2"
    drain()
    assert not reader.get(doc + "/passages").json()
    assert reader.get(draft).status_code == reader.get(preview).status_code == 403
    assert owner.get(draft).json()["total"] == 2
    assert (
        owner.post(
            draft,
            json={
                "action": "correct",
                "revision": 1,
                "position": 1,
                "body": "Invented",
            },
        ).status_code
        == 422
    )
    assert owner.post(draft, json={"action": "approve", "revision": 1}).is_success
    drain()
    assert reader.get(preview).content.startswith(b"\x89PNG")
    with engine.begin() as conn:
        stored = conn.scalar(
            text("SELECT storage FROM versions WHERE document_id=:doc AND number=1"),
            {"doc": identity},
        )
    original = library.FILES / str(stored)
    clean = original.read_bytes()
    original.write_bytes(clean[:-1] + b"z")
    assert reader.get(preview).status_code == 503
    original.write_bytes(clean)
    assert owner.post(versions, json=file(b"Manual review")).is_success
    drain()
    draft = versions + "/2/review"
    assert (
        reader.post(draft, json={"action": "approve", "revision": 1}).status_code == 403
    )
    assert (
        owner.post(draft, json={"action": "reject", "revision": 1}).json()["latest"][
            "error"
        ]
        == "review_rejected"
    )
    assert owner.get(draft).status_code == 404
    assert owner.post(doc + "/retry").is_success
    drain()
    assert owner.get(draft).json()["revision"] > 1
    assert owner.post(versions, json=file(b"Supersedes")).is_success
    drain()
    assert owner.get(draft).status_code == 404
    assert owner.get(doc).json()["published"] == 1
    assert owner.delete(doc).is_success
    assert (
        owner.get(versions + "/3/review").status_code
        == reader.get(preview).status_code
        == 404
    )
    ingestion.purge()
    assert not original.exists()
    with engine.begin() as conn:
        assert not conn.scalar(
            text("SELECT 1 FROM versions WHERE document_id=:doc"), {"doc": identity}
        )
