"""OCR history is private evidence and never an input to retrieval."""

from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw, ImageFont
from sqlalchemy import text

from service import embeddings, page_jobs, review
from service.blocks import Chunk, ExtractedPage, Region
from service.db import engine
from tests import fixtures
from tests.test_access import add, create, organization, profile
from tests.test_knowledge import assign, drain, file, publish

CHANGE = {
    "action": "correct",
    "revision": 1,
    "position": 1,
    "body": "Total TTC 149 EUR",
    "reason": "number",
}
VALUE = "Total TTC 149,50 EUR"


@pytest.fixture(autouse=True)
def deterministic(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(embeddings, "remote", fixtures.vectors)


def invoice() -> bytes:
    image = Image.new("L", (1200, 220), "white")
    ImageDraw.Draw(image).text(
        (40, 60), VALUE, font=ImageFont.load_default(size=64), fill=0
    )
    output = BytesIO()
    image.save(output, "PNG")
    return output.getvalue()


def receipt(user: TestClient, org: str, **scope: str) -> str:
    doc = publish(user, org, "Atlas", invoice(), "png", **scope)
    area = Region(left=0.02, top=0.16, right=0.82, bottom=0.81, confidence=47)
    with patch.object(
        page_jobs,
        "parse_image",
        return_value=ExtractedPage(
            number=1,
            total=1,
            status="ocr",
            scanned=True,
            chunks=[Chunk(body="Total TTC 99 EUR", location=area, page=1)],
        ),
    ):
        drain()
    return org + "/documents/" + doc


def test_each_confirmed_revision_matches_the_original_until_removed(
    operator: TestClient, caplog: pytest.LogCaptureFixture
) -> None:
    owner, org = organization(operator)
    reader = add(owner, org)
    other, other_org = organization(operator, "Homonym")
    receipt(other, other_org)
    doc = receipt(owner, org)
    version = doc + "/versions/1"
    log = version + "/corrections"
    url = version + "/review"
    region = log + "/2/region"
    assert not owner.get(url).json()["has_corrections"]
    assert owner.get(log).json() == {"total": 0, "items": []}
    original = owner.get(version + "/regions/1").raise_for_status().content
    assert owner.post(url, json={**CHANGE, "reason": "invalid"}).status_code == 422
    assert (
        owner.post(
            url, json={"action": "approve", "revision": 1, "reason": "number"}
        ).status_code
        == 422
    )
    assert (
        owner.post(url, json={**CHANGE, "body": "Total TTC 99 EUR"}).status_code == 422
    )
    for actor in (reader, other):
        assert actor.get(log).status_code == actor.get(region).status_code == 404
        assert actor.post(url, json=CHANGE).status_code == (
            403 if actor is reader else 404
        )
    with caplog.at_level("INFO"), ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(
            pool.map(lambda _: owner.post(url, json=CHANGE).status_code, range(2))
        ) == [200, 409]
    assert owner.get(url).json()["has_corrections"]
    assert owner.get(region).content == original
    assert owner.get(log + "/9/region").status_code == 404
    legacy = {"action": "correct", "position": 1, "revision": 2, "body": VALUE}
    owner.post(url, json=legacy).raise_for_status()
    first = owner.get(log + "?position=1&limit=1")
    assert "no-store" in first.headers["cache-control"]
    history = first.json()
    assert history["total"] == 2 and len(history["items"]) == 1
    entry = history["items"][0]
    assert entry["revision"] == 3 and entry["before"] == CHANGE["body"]
    assert entry["after"] == VALUE and entry["reason"] is None
    older = owner.get(log + "?offset=1&limit=1").json()["items"][0]
    assert older["revision"] == 2 and older["position"] == older["page"] == 1
    assert older["before"] == "Total TTC 99 EUR" and older["after"] == CHANGE["body"]
    assert (
        older["reason"] == "number" and older["author_name"] == profile(owner)["name"]
    )
    assert (
        older["author_id"] == profile(owner)["id"]
        and older["created"] <= entry["created"]
    )
    assert older["location"]["confidence"] == 47
    assert owner.get(log + "?position=2").json()["total"] == 0
    for query in ("?offset=-1", "?limit=21", "?position=0"):
        assert owner.get(log + query).status_code == 422
    with (
        caplog.at_level("INFO"),
        patch.object(page_jobs, "parse_image") as extract,
        patch.object(embeddings, "remote", wraps=fixtures.vectors) as remote,
    ):
        owner.post(url, json={"action": "approve", "revision": 3}).raise_for_status()
        drain()
        extract.assert_not_called()
        assert remote.call_args.args[-1] == [VALUE]
    assert owner.get(log).json()["items"] == [entry, older]
    assert owner.get(version + "/diagnostic").json()["has_corrections"]
    visual = owner.get(region)
    assert visual.content == original and "no-store" in visual.headers["cache-control"]
    assert reader.get(version + "/file?original=true").content == invoice()
    assert reader.get(doc + "/passages").json()[0]["body"] == VALUE
    for actor in (reader, other):
        assert actor.get(log).status_code == actor.get(region).status_code == 404
    assert other.get(log.replace(org, other_org)).status_code == 404
    assert all(v not in caplog.text for v in (VALUE, older["before"], older["after"]))
    owner.post(doc + "/versions", json=file(b"New release")).raise_for_status()
    drain()
    assert owner.get(region).content == original
    owner.delete(doc).raise_for_status()
    assert owner.get(log).status_code == owner.get(region).status_code == 404
    with engine.begin() as conn:
        assert not conn.scalar(
            text("SELECT 1 FROM ocr_corrections WHERE document_id=:doc"),
            {"doc": doc.split("/")[-1]},
        )


def test_same_document_in_a_different_audience_does_not_transfer_private_notes(
    operator: TestClient,
) -> None:
    owner, org = organization(operator)
    root = create(owner, org, "branches", "Platform")
    first, second = [
        create(owner, org, "teams", name, root) for name in ("Billing", "Ops")
    ]
    assign(owner, org, owner, [first, second], role="owner")
    member = add(owner, org)
    assign(owner, org, member, [second])
    doc = receipt(owner, org, team_id=first)
    version = doc + "/versions/1"
    url = version + "/review"
    owner.post(url, json=CHANGE).raise_for_status()
    owner.post(url, json={"action": "approve", "revision": 2}).raise_for_status()
    drain()
    assert owner.get(version + "/corrections").json()["total"] == 1
    move = {
        "source": {"document_ids": [doc.split("/")[-1]]},
        "destination": {"team_id": second, "folder_id": None},
    }
    route = org + "/library/moves"
    confirmation = (
        owner.post(route + "/preview", json=move)
        .raise_for_status()
        .json()["confirmation"]
    )
    owner.post(route, json={**move, "confirmation": confirmation}).raise_for_status()
    for actor in (member, owner):
        assert actor.get(doc).json()["published"] == 1
        assert not actor.get(version + "/diagnostic").json()["has_corrections"]
        assert actor.get(version + "/corrections").json() == {"total": 0, "items": []}
        assert actor.get(version + "/corrections/2/region").status_code == 404


@pytest.mark.parametrize("endpoint", ["/regions/1", "/corrections/2/region"])
def test_revocation_during_render_checks_the_open_session_again(
    operator: TestClient,
    endpoint: str,
) -> None:
    owner, org = organization(operator)
    member = add(owner, org)
    assign(owner, org, member, [], common=True)
    doc = receipt(owner, org)
    version = doc + "/versions/1"
    member.post(version + "/review", json=CHANGE).raise_for_status()

    def revoke(*args: object) -> bytes:
        with engine.begin() as conn:
            assert not conn.scalar(
                text(
                    "SELECT 1 FROM pg_stat_activity WHERE datname=current_database() AND state='idle in transaction'"
                )
            )
        assign(owner, org, member, [])
        return b"private"

    with patch.object(review, "render", side_effect=revoke) as rendering:
        response = member.get(version + endpoint)
        assert response.status_code in (403, 404) and b"private" not in response.content
        rendering.assert_called_once()
    assert member.get(version + "/corrections").status_code == 404
    assert (
        member.post(
            version + "/review", json={"action": "approve", "revision": 2}
        ).status_code
        == 403
    )


def test_changed_draft_and_replaced_publication_both_discard_stale_previews(
    operator: TestClient,
) -> None:
    owner, org = organization(operator)
    doc = receipt(owner, org)
    version = doc + "/versions/1"

    def change(*args: object) -> bytes:
        owner.post(version + "/review", json=CHANGE).raise_for_status()
        return b"stale"

    def replace(*args: object) -> bytes:
        owner.post(doc + "/versions", json=file(b"New publication")).raise_for_status()
        drain()
        return b"stale"

    with patch.object(review, "render", side_effect=change):
        assert owner.get(version + "/regions/1").status_code == 404
    owner.post(
        version + "/review", json={"action": "approve", "revision": 2}
    ).raise_for_status()
    drain()
    with patch.object(review, "render", side_effect=replace):
        assert owner.get(version + "/regions/1").status_code == 404
    assert owner.get(doc).json()["published"] == 2


def test_approval_without_correction_never_fabricates_history(
    operator: TestClient,
) -> None:
    owner, org = organization(operator)
    doc = receipt(owner, org)
    version = doc + "/versions/1"
    owner.post(
        version + "/review", json={"action": "approve", "revision": 1}
    ).raise_for_status()
    drain()
    assert not owner.get(version + "/diagnostic").json()["has_corrections"]
    assert owner.get(version + "/corrections").json() == {"total": 0, "items": []}
