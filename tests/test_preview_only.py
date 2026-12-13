"""Check every publication path for original files with excluded information."""

from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from service import embeddings, generation, page_jobs
from service.blocks import Chunk, ExtractedPage, Region
from tests import fixtures
from tests.corpus import scan
from tests.price_book import workbook
from tests.test_access import add, create, organization, profile
from tests.test_imports import archive, encoded, request, zipped
from tests.test_knowledge import assign, configured, drain, file


@pytest.fixture(autouse=True)
def deterministic(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(embeddings, "remote", fixtures.vectors)
    monkeypatch.setattr(generation, "request_provider", fixtures.reply)


def no_file(client: TestClient, path: str) -> None:
    for query in ("", "?original=true", "?original=false"):
        result = client.get(path + "/file" + query)
        assert result.status_code == 404
        assert "content-disposition" not in result.headers
        assert result.json() == {"code": "not_found"}


def test_only_the_selected_evidence_is_published(operator: TestClient) -> None:
    owner, org = organization(operator)
    outside, _ = organization(operator, "Orion")
    configured(owner, org, "prices")
    author, reader = add(owner, org), add(owner, org)
    team = create(owner, org, "teams", "Sales", create(owner, org, "branches", "HQ"))
    assign(owner, org, author, [team])
    owner.put(
        org + "/members/" + profile(reader)["id"],
        json={"role": "member", "active": True, "teams": [team], "grants": {}},
    ).raise_for_status()
    args = {"title": "Atlas", "team_id": team, **file(workbook(), "xlsx")}
    documents = org + "/documents"
    assert (
        author.post(documents, json={**args, "preview_only": "false"}).status_code
        == 422
    )
    body = (
        author.post(documents, json={**args, "preview_only": True})
        .raise_for_status()
        .json()
    )
    assert body["latest"]["preview_only"]
    drain()
    path = documents + "/" + body["id"]
    versions = path + "/versions"
    for client in (reader, author, outside):
        no_file(client, versions + "/1")
    assert reader.get(path).json()["published_preview_only"]
    query = {"team_id": team, "question": "Quel est le tarif Pro 2026 ?"}
    hit = reader.post(org + "/search", json=query).raise_for_status().json()[0]
    assert hit["preview_only"] and hit["location"]["address"] == "D12"
    with patch.object(generation, "complete", wraps=generation.complete) as outbound:
        turn = (
            reader.post(org + "/answers", json=query)
            .raise_for_status()
            .json()["turns"][0]
        )
    payload = str(outbound.call_args.args[-1])
    assert "149 € HT" in payload and "MASKED" not in payload and "999 €" not in payload
    citation = org + "/citations/" + turn["citations"][0]
    assert reader.get(citation).json() == hit
    assert reader.get(citation + "/row").status_code == 200
    assert outside.get(citation).status_code == 404
    assign(owner, org, reader, [])
    assert (
        reader.get(citation).status_code
        == reader.get(citation + "/row").status_code
        == 404
    )
    # V1 callers omit the flag. They cannot silently lift the restriction.
    assert author.post(versions, json=file(b"new")).json()["latest"]["preview_only"]
    drain()
    no_file(author, versions + "/2")
    author.post(versions + "/1/restore", json={"expected_latest": 2}).raise_for_status()
    drain()
    no_file(author, versions + "/3")
    assert author.get(path).json()["published"] == 3
    assert all(v["preview_only"] for v in author.get(versions).json())


@pytest.mark.parametrize("zip_file", [True, False])
def test_private_import_mode_is_bound_to_the_batch(
    operator: TestClient, zip_file: bool
) -> None:
    owner, org = organization(operator)
    raw = b"Atlas 2026"
    files = {"Department/Rules.txt": raw}
    url = org + "/imports"
    plan = zipped(archive(files)) if zip_file else request(files)
    create_path = url + ("/zip" if zip_file else "")
    policy = {**plan, "preview_only": True}
    created = owner.post(create_path, json=policy).raise_for_status().json()
    assert created["preview_only"]
    assert owner.post(create_path, json=policy).json() == created
    assert owner.post(create_path, json=plan).status_code == 409
    batch = url + "/" + created["id"]
    assert owner.get(batch).json()["preview_only"]
    action = {} if zip_file else {"content": encoded(raw)}
    owner.put(batch + "/items/1", json=action).raise_for_status()
    drain()
    item = owner.get(batch).json()["items"][0]
    assert item["state"] == "ready"
    no_file(owner, org + "/documents/" + item["document_id"] + "/versions/1")


def test_replacement_does_not_change_the_active_policy_early(
    operator: TestClient,
) -> None:
    owner, org = organization(operator)
    current = owner.post(
        org + "/documents", json={"title": "Atlas", **file(b"first")}
    ).json()
    doc = org + "/documents/" + current["id"]
    drain()
    raw = b"New version"
    batch = (
        owner.post(
            org + "/imports", json={**request({"Atlas.txt": raw}), "preview_only": True}
        )
        .raise_for_status()
        .json()
    )
    change = {
        "action": "replace",
        "expected_document": current["id"],
        "expected_latest": 1,
        "content": encoded(raw),
    }
    target = org + "/imports/" + batch["id"] + "/items/1"
    assert owner.put(target, json={**change, "expected_latest": 2}).status_code == 409
    owner.put(target, json=change).raise_for_status()
    pending = owner.get(doc).json()
    assert pending["latest"]["preview_only"] and not pending.get(
        "published_preview_only"
    )
    assert owner.get(doc + "/versions/1/file").content == b"first"
    drain()
    assert owner.get(doc).json()["published_preview_only"]
    no_file(owner, doc + "/versions/2")
    no_file(owner, doc + "/versions/1")
    owner.post(
        doc + "/versions/1/restore", json={"expected_latest": 2}
    ).raise_for_status()
    drain()
    no_file(owner, doc + "/versions/3")


def test_moving_and_archiving_never_widen_downloads(operator: TestClient) -> None:
    owner, org = organization(operator)
    root = create(owner, org, "branches", "HQ")
    first = create(owner, org, "teams", "Support", root)
    second = create(owner, org, "teams", "Sales", root)
    left, right = add(owner, org), add(owner, org)
    assign(owner, org, left, [first])
    assign(owner, org, right, [second])
    data = {
        "title": "Rules",
        **file(b"Support only"),
        "team_id": first,
        "preview_only": True,
    }
    doc = left.post(org + "/documents", json=data).raise_for_status().json()["id"]
    drain()
    base = org + "/documents/" + doc
    action = {
        "source": {"document_ids": [doc]},
        "destination": {"team_id": second, "folder_id": None},
    }
    move = org + "/library/moves"
    assert owner.post(move + "/preview", json=action).status_code == 404
    assign(owner, org, owner, [first, second], role="owner")
    token = (
        owner.post(move + "/preview", json=action)
        .raise_for_status()
        .json()["confirmation"]
    )
    owner.post(move, json={**action, "confirmation": token}).raise_for_status()
    assert left.get(base).status_code == 404
    assert right.get(base).json()["published_preview_only"]
    for archived in (True, False):
        right.put(
            org + "/library/archive", json={"document_ids": [doc], "archived": archived}
        ).raise_for_status()
        no_file(right, base + "/versions/1")
    assert right.get(base + "/passages").json()[0]["body"] == "Support only"
    assert left.get(base + "/passages").status_code == 404


def test_private_scan_review_cannot_be_used_as_a_download(operator: TestClient) -> None:
    owner, org = organization(operator)
    reader = add(owner, org)
    owner.put(
        org + "/capture", json={"enabled": True, "validation": "scans"}
    ).raise_for_status()
    data = {"title": "Scan", **file(scan(), "png"), "preview_only": True}
    doc = owner.post(org + "/documents", json=data).raise_for_status().json()
    # Use the same OCR lines across machines. The review route still renders
    # a real crop of the submitted image in the isolated process.
    region = Region(left=0.02, top=0.45, right=0.47, bottom=0.62, confidence=87)
    page = ExtractedPage(
        number=1,
        total=1,
        status="ocr",
        scanned=True,
        chunks=[Chunk(body="Incident P1 · 15 minutes", location=region, page=1)],
    )
    with patch.object(page_jobs, "parse_image", return_value=page):
        drain()
    base = org + "/documents/" + doc["id"] + "/versions/1"
    preview = base + "/regions/1"
    assert owner.get(preview).status_code == 200
    assert reader.get(preview).status_code == 403
    owner.post(
        base + "/review", json={"action": "approve", "revision": 1}
    ).raise_for_status()
    drain()
    assert reader.get(org + "/documents/" + doc["id"]).json()["published"] == 1
    for client in (reader, owner):
        assert (
            client.get(preview).status_code
            == client.get(preview + "?enhanced=true").status_code
            == 404
        )
        no_file(client, base)
