from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from service import embeddings, ingestion, library, page_jobs
from service.blocks import Chunk, ExtractedPage, Region
from service.db import engine
from service.errors import Problem
from tests import fixtures
from tests.corpus import pdf, scan
from tests.test_access import add, create, organization, profile
from tests.test_folders import folder
from tests.test_knowledge import assign, drain, file, publish


@pytest.fixture(autouse=True)
def deterministic(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(embeddings, "remote", fixtures.vectors)


def test_failed_purge_does_not_hold_other_files_or_expose_paths(
    caplog: pytest.LogCaptureFixture, monkeypatch: pytest.MonkeyPatch
) -> None:
    while ingestion.purge():
        pass
    blocked, other = uuid4(), uuid4()
    with engine.begin() as conn:
        conn.execute(
            text("INSERT INTO file_purges(storage) VALUES (:first),(:second)"),
            {"first": blocked, "second": other},
        )
    paths = [library.FILES / str(key) for key in (blocked, other)]
    for path in paths:
        path.write_bytes(b"synthetic")
        path.with_suffix(".part").write_bytes(b"synthetic")
    unlink = Path.unlink

    def selective(path: Path, missing_ok: bool = False) -> None:
        if path == paths[0]:
            raise PermissionError(f"unavailable {path}")
        unlink(path, missing_ok=missing_ok)

    with monkeypatch.context() as scoped:
        scoped.setattr(Path, "unlink", selective)
        assert ingestion.purge()
    assert paths[0].exists() and not paths[1].exists()
    assert not paths[1].with_suffix(".part").exists()
    assert "purge" in caplog.text and str(blocked) not in caplog.text
    with engine.begin() as conn:
        assert conn.scalars(text("SELECT storage FROM file_purges")).all() == [blocked]
        assert conn.scalar(text("SELECT available > now() FROM file_purges"))
        conn.execute(text("UPDATE file_purges SET available=now()"))
    assert ingestion.purge() and not paths[0].exists()
    assert not ingestion.purge()


def test_processing_measurements_and_version_reuse(operator: TestClient) -> None:
    owner, org = organization(operator)
    data = b"ID,Comment\nA,Secret operations\nB,Urgent"
    doc = publish(owner, org, "Atlas", data, "csv")
    path = org + "/documents/" + doc + "/versions"
    diag = path + "/1/diagnostic"
    queue = org + "/ingestion"
    before = owner.get(diag).json()
    assert before["runs"] is before["quality"] is before["phase"] is None
    assert owner.get(queue).json()["processing"] == 1
    drain()
    result = owner.get(diag)
    assert "Secret operations" not in result.text
    for private in ("sha256", "storage", "pending", "lease", "author", "working_copy"):
        assert private not in result.json()
    ready = result.json()
    count = ready["quality"]["cell_passages"]
    assert count > 1 and count == ready["window_count"] == ready["quality"]["passages"]
    assert ready["quality"]["ocr_passages"] == ready["reused_count"] == 0
    assert ready["quality"]["confidence_min"] is None
    assert ready["quality"]["characters"] > 0
    assert all(v >= 0 for v in ready["timings_ms"].values())
    assert (
        ready["state"] == "ready"
        and ready["phase"] == "publication"
        and ready["runs"] == 1
    )
    assert owner.post(
        path, json=file(data.replace(b"Urgent", b"Standard"), "csv")
    ).is_success
    drain()
    latest = owner.get(path + "/2/diagnostic").json()
    assert 0 < latest["reused_count"] < count
    assert owner.get(diag).json()["quality"] == ready["quality"]
    assert owner.get(diag).json()["latest"] == 2
    assert owner.get(path + "/3/diagnostic").status_code == 404
    assert owner.get(queue).json()["ready"] == 1
    assert owner.delete(org + "/documents/" + doc).is_success
    assert owner.get(diag).status_code == 404
    with engine.begin() as conn:
        assert not conn.scalar(
            text("SELECT 1 FROM versions WHERE document_id=:doc"), {"doc": doc}
        )


def test_review_signals_and_rejection(operator: TestClient) -> None:
    owner, org = organization(operator)
    region = Region(left=0.1, top=0.3, right=0.9, bottom=0.4, confidence=42)
    doc = publish(owner, org, "Scan", scan(), "png")
    path = org + "/documents/" + doc + "/versions"
    review = path + "/1/review"
    diag = path + "/1/diagnostic"
    chunks = [Chunk(page=1, body="Wrong�", location=region)] * 2
    result_page = ExtractedPage(
        number=1, total=1, status="ocr", scanned=True, chunks=chunks
    )
    with patch.object(page_jobs, "parse_image", return_value=result_page):
        drain()
    staged = owner.get(diag).json()
    assert staged["state"] == "review" and staged["timings_ms"]["embedding"] is None
    assert (
        staged["quality"]["confidence_min"] == 42
        and staged["quality"]["below_threshold"] == 2
    )
    assert (
        staged["quality"]["pages_with_text"] == 1
        and staged["quality"]["repeated_passages"] == 1
    )
    assert staged["quality"]["replacement_characters"] == 2
    assert owner.post(
        review,
        json={"action": "correct", "revision": 1, "position": 1, "body": "On call"},
    ).is_success
    fixed = owner.get(diag).json()["quality"]
    assert (
        fixed["corrected"] == fixed["replacement_characters"] == 1
        and not fixed["repeated_passages"]
    )
    assert owner.post(review, json={"action": "approve", "revision": 2}).is_success
    drain()
    result = owner.get(diag).json()
    assert result["runs"] == 2 and result["quality"] == fixed
    assert result["timings_ms"]["extraction"] == staged["timings_ms"]["extraction"]
    assert result["timings_ms"]["publication"] is not None
    assert owner.post(path, json=file(scan(), "png")).is_success
    with patch.object(page_jobs, "parse_image", return_value=result_page):
        drain()
    assert owner.post(
        path + "/2/review", json={"action": "reject", "revision": 1}
    ).is_success
    failure = owner.get(path + "/2/diagnostic").json()
    assert failure["error"] == "review_rejected" and failure["published"] == 1
    assert failure["window_count"] is None


def test_delay_and_recovered_lease(operator: TestClient) -> None:
    owner, org = organization(operator)
    doc = publish(owner, org, "Runbook", b"Atlas")
    diag = org + "/documents/" + doc + "/versions/1/diagnostic"
    work = org + "/ingestion?view=delayed"

    def advance() -> None:
        with engine.begin() as conn:
            conn.execute(
                text(
                    "UPDATE versions SET available=now()-interval '4 minutes' WHERE document_id=:doc"
                ),
                {"doc": doc},
            )
        assert owner.get(work).json()["delayed"] == 1

    assert not owner.get(work).json()["items"]
    advance()
    old = ingestion.claim()
    assert old and old.doc.hex == doc.replace("-", "")
    ingestion.progress(old, "extraction")
    assert owner.get(diag).json()["phase"] == "extraction"
    advance()
    new = ingestion.claim()
    assert new
    with pytest.raises(Problem):
        ingestion.progress(old, "embedding")
    current = owner.get(diag).json()
    assert (
        current["runs"] == 2
        and current["phase"] == "integrity"
        and not current["delayed"]
    )
    assert all(value is None for value in current["timings_ms"].values())
    assert ingestion.ingest_version(new) == "ready"
    assert owner.get(work).json()["total"] == 0
    with pytest.raises(Problem):
        ingestion.progress(new, "embedding")


def test_failed_stage_and_retry(operator: TestClient) -> None:
    owner, org = organization(operator)
    doc = publish(owner, org, "Empty", pdf(None), "pdf")
    path = org + "/documents/" + doc
    diag = path + "/versions/1/diagnostic"
    drain()
    failure = owner.get(diag).json()
    assert failure["error"] == "no_text" and failure["phase"] == "extraction"
    assert failure["timings_ms"]["extraction"] is not None
    assert failure["quality"] is failure["timings_ms"]["publication"] is None
    assert owner.post(path + "/retry?expected_latest=2").status_code == 409
    assert owner.post(path + "/retry?expected_latest=1").is_success
    drain()
    assert owner.get(diag).json()["runs"] == 2
    assert owner.get(org + "/ingestion?view=failed").json()["total"] == 1


def test_scope_precedes_counts_pagination_and_diagnostics(operator: TestClient) -> None:
    owner, org = organization(operator)
    foreign, other = organization(operator, "Orion")
    author = add(owner, org)
    peer = add(owner, org)
    reader = add(owner, org)
    root = create(owner, org, "branches", "Division")
    team = create(owner, org, "teams", "Atlas", root)
    sibling = create(owner, org, "teams", "Other", root)
    assign(owner, org, author, [team], [root])
    assign(owner, org, peer, [sibling])
    assert owner.put(
        org + "/members/" + profile(reader)["id"],
        json={
            "active": True,
            "role": "member",
            "teams": [team],
            "grants": {"common": False, "teams": [], "branches": []},
        },
    ).is_success
    folder_root = folder(author, org, "Manuals", team_id=team)
    child = folder(author, org, "Product", folder_root, team_id=team)
    doc = publish(
        author, org, "Atlas operations", b"confidential", team_id=team, folder_id=child
    )
    publish(author, org, "Atlas contacts", b"confidential", branch_id=root)
    publish(peer, org, "Other", pdf(None), "pdf", team_id=sibling)
    drain()
    queue = org + "/ingestion"
    address = "/documents/" + doc + "/versions/1/diagnostic"
    assert reader.get(org + "/documents/" + doc).is_success
    for user in [foreign, peer, reader, owner]:
        assert user.get(org + address).status_code == 404
    assert foreign.get(other + address).status_code == 404
    assert foreign.get(queue).status_code == 404
    assert reader.get(queue).json()["total"] == 0
    assert peer.get(queue).json()["failed"] == 1
    assert owner.get(queue).json()["total"] == 0
    result = author.get(queue, params={"limit": 1, "branch_id": root}).json()
    assert result["total"] == result["ready"] == 2 and len(result["items"]) == 1
    assert result["failed"] == result["processing"] == 0
    assert author.get(queue, params={"team_id": team}).json()["total"] == 1
    assert author.get(queue, params={"team_id": sibling}).status_code == 404
    assert author.get(queue, params={"folder_id": folder_root}).json()["total"] == 0
    assert author.get(queue, params={"include_subfolders": True}).status_code == 422
    assert peer.get(queue, params={"folder_id": folder_root}).status_code == 404
    nested = author.get(
        queue,
        params={"folder_id": folder_root, "include_subfolders": True, "title": "Opera"},
    ).json()
    assert nested["total"] == 1 and nested["items"][0]["document_id"] == doc
    assert author.get(org + address).is_success
    assert author.put(
        org + "/library/archive", json={"document_ids": [doc], "archived": True}
    ).is_success
    assert author.get(org + address).status_code == 404
    assert author.get(queue).json()["total"] == 1
    assert author.put(
        org + "/library/archive", json={"document_ids": [doc], "archived": False}
    ).is_success
    assert author.get(org + address).is_success
    assign(owner, org, author, [])
    assert author.get(org + address).status_code == 404
    assert author.get(queue).json()["total"] == 0


def test_transfer_and_expiry_restrict_diagnostics(operator: TestClient) -> None:
    owner, org = organization(operator)
    root = create(owner, org, "branches", "Division")
    team = create(owner, org, "teams", "Atlas", root)
    assign(owner, org, owner, [team], role="owner", common=True)
    doc = publish(owner, org, "Support", b"first")
    drain()
    path = org + "/documents/" + doc
    assert owner.post(path + "/versions", json=file(b"second")).is_success
    drain()
    one = path + "/versions/1/diagnostic"
    two = path + "/versions/2/diagnostic"
    assert owner.get(one).is_success
    move = {
        "source": {"document_ids": [doc]},
        "destination": {"team_id": team, "folder_id": None},
    }
    route = org + "/library/moves"
    preview = owner.post(route + "/preview", json=move).json()
    assert owner.post(
        route, json={**move, "confirmation": preview["confirmation"]}
    ).is_success
    assert owner.get(one).status_code == 404 and owner.get(two).is_success
    with engine.begin() as conn:
        conn.execute(
            text("UPDATE documents SET expires_at=now() WHERE id=:doc"), {"doc": doc}
        )
    assert owner.get(two).status_code == 404
    assert owner.get(org + "/ingestion").json()["total"] == 0
