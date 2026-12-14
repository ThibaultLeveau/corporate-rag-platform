"""Check visual page recovery, refusal and publication independently from Tesseract."""

from io import BytesIO
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import text

from service import embeddings, ingestion, page_jobs
from service.blocks import IMAGE_TYPES, CaptureSettings, Chunk, ExtractedPage, Region
from service.db import engine
from tests import fixtures
from tests.corpus import scan
from tests.ocr_checks import animation
from tests.test_access import add, create, organization
from tests.test_checkpoints import expire
from tests.test_knowledge import assign, drain, file, publish
from tests.test_recognitions import key


@pytest.fixture(autouse=True)
def deterministic(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(embeddings, "remote", fixtures.vectors)


def strips(*, blank: bool = False) -> bytes:
    first = Image.open(BytesIO(scan(blank=blank)))
    middle = Image.new("L", first.size, "white")
    last = first.transpose(Image.Transpose.ROTATE_90)
    stream = BytesIO()
    first.save(
        stream,
        "TIFF",
        save_all=True,
        append_images=[middle, last],
        compression="tiff_deflate",
    )
    return stream.getvalue()


@pytest.mark.parametrize("fmt", list(IMAGE_TYPES))
def test_blank_image_has_a_report_and_cannot_replace_the_previous_version(
    operator: TestClient, fmt: str
) -> None:
    owner, org = organization(operator)
    reader = add(owner, org)
    doc = publish(owner, org, "Atlas", b"Old policy")
    url = org + "/documents/" + doc
    drain()
    data = scan(IMAGE_TYPES[fmt], blank=True)
    owner.post(url + "/versions", json=file(data, fmt)).raise_for_status()
    path = url + "/versions/2/pages"
    with patch.object(embeddings, "remote") as sent:
        drain()
        sent.assert_not_called()
    report = owner.get(path).raise_for_status().json()
    assert report["processed"] == report["total"] == 1 and report["attention"] == 0
    assert report["items"][0]["status"] == "blank"
    assert report["items"][0]["confidence_min"] is None
    assert not report["items"][0]["scanned"]
    assert owner.get(url).json()["latest"]["error"] == "no_text"
    assert reader.get(path).status_code == 404
    assert reader.get(url + "/passages").json()[0]["body"] == "Old policy"


@pytest.mark.parametrize("kind", ["tiff", "gif"])
def test_disabled_and_blank_are_distinct_even_after_revocation(
    operator: TestClient,
    kind: str,
) -> None:
    owner, org = organization(operator)
    other, _ = organization(operator, "Orion")
    member = add(owner, org)
    team = create(
        owner, org, "teams", "API", create(owner, org, "branches", "Platform")
    )
    assign(owner, org, member, [team])
    owner.put(org + "/capture", json={"enabled": False}).raise_for_status()
    doc = publish(
        member,
        org,
        "Atlas",
        strips() if kind == "tiff" else animation(),
        kind,
        team_id=team,
    )
    path = org + "/documents/" + doc
    route = path + "/versions/1/pages"
    with patch.object(embeddings, "remote") as sent:
        drain()
        sent.assert_not_called()
    report = member.get(route).raise_for_status().json()
    assert report["total"] == report["processed"] == 3 and report["attention"] == 2
    assert [(p["number"], p["status"]) for p in report["items"]] == [
        (1, "disabled"),
        (3, "disabled"),
        (2, "blank"),
    ]
    assert member.get(path).json()["latest"]["error"] == "ocr_disabled"
    assert other.get(route).status_code == owner.get(route).status_code == 404
    diagnostic = member.get(path + "/versions/1/diagnostic").raise_for_status().json()
    assert diagnostic["recovery"]["pages"] == [1, 3]
    response = member.post(
        path + "/versions/1/recognitions",
        json={
            "mode": "force",
            "pages": [3],
            "language": "fr",
            "revision": diagnostic["recovery"]["revision"],
        },
        headers=key(),
    )
    assert response.status_code == 202, response.text
    assign(owner, org, member, [])
    drain()
    assert member.get(response.headers["Location"]).status_code == 404
    assert member.get(route).status_code == 404


def test_tiff_exceeds_frame_limit_and_animated_png_is_rejected(
    operator: TestClient,
) -> None:
    owner, org = organization(operator)
    owner.put(org + "/capture", json={"page_limit": 2}).raise_for_status()
    png = BytesIO()
    image = Image.new("L", (200, 200), "white")
    image.save(
        png, "PNG", save_all=True, append_images=[Image.new("L", image.size, "black")]
    )
    for fmt, raw in (("tif", strips(blank=True)), ("png", png.getvalue())):
        doc = publish(owner, org, fmt, raw, fmt)
        drain()
        url = org + "/documents/" + doc
        assert owner.get(url).json()["latest"]["error"] == "parser_limit"
        assert owner.get(url + "/versions/1/pages").json()["processed"] == 0


@pytest.mark.parametrize("kind", ["tiff", "gif"])
def test_restart_retains_exact_page_and_proof(operator: TestClient, kind: str) -> None:
    owner, org = organization(operator)
    reader = add(owner, org)
    doc = publish(
        owner, org, "Atlas", strips() if kind == "tiff" else animation(), kind
    )
    url = org + "/documents/" + doc
    pages = url + "/versions/1/pages"
    calls: list[int] = []

    def process(
        fmt: str, raw: bytes, policy: CaptureSettings, number: int
    ) -> ExtractedPage:
        assert fmt == kind
        calls.append(number)
        with engine.connect() as conn:
            assert not conn.scalar(
                text(
                    "SELECT 1 FROM pg_stat_activity WHERE datname=current_database() AND state='idle in transaction'"
                )
            )
        if number == 2:
            return page_jobs.PAGE.validate_python(
                {"number": 2, "total": 3, "status": "blank", "chunks": []}
            )
        if number == 3 and len(calls) == 3:
            raise TimeoutError
        area = Region(
            left=0.11,
            top=0.04,
            right=0.61,
            bottom=0.84,
            confidence=94,
            rotation=-90 if number == 3 else 0,
        )
        return ExtractedPage(
            number=number,
            total=3,
            status="ocr",
            scanned=True,
            chunks=[
                Chunk(
                    page=number,
                    body="Atlas" if number == 1 else "Incident P1 : 15 minutes",
                    location=area,
                )
            ],
        )

    with patch.object(page_jobs, "parse_image", side_effect=process):
        assert ingestion.process()
        assert owner.get(pages).json()["processed"] == 2
        assert reader.get(url + "/versions/1/regions/1").status_code in (403, 404)
        expire(doc)
        drain()
    assert calls == [1, 2, 3, 3]
    assert owner.get(url).json()["published"] == 1
    assert [p["reused"] for p in owner.get(pages).json()["items"]] == [
        True,
        True,
        False,
    ]
    entry = reader.get(url + "/passages").json()[1]
    assert entry["page"] == 3 and entry["location"]["rotation"] == -90
    assert [p["reading_rotation"] for p in owner.get(pages).json()["items"]] == [
        0,
        None,
        -90,
    ]
    assert reader.get(url + "/versions/1/regions/2").content.startswith(b"\x89PNG")
    with engine.begin() as conn:
        assert not conn.scalar(
            text(
                "SELECT 1 FROM extraction_pages WHERE document_id=:doc AND payload IS NOT NULL"
            ),
            {"doc": doc},
        )
    start = owner.post(
        url + "/versions/1/review-copy", json={"expected_latest": 1}, headers=key()
    )
    assert start.status_code == 202, start.text
    with patch.object(page_jobs, "parse_image") as parser:
        drain()
        parser.assert_not_called()
    copied = owner.get(url + "/versions/2/review").raise_for_status().json()
    assert [row["chunk"]["page"] for row in copied["items"]] == [1, 3]
    assert reader.get(url + "/passages").json()[1] == entry
    owner.delete(url).raise_for_status()
    assert owner.get(pages).status_code == 404


def test_nonempty_frame_without_text_cannot_be_ignored(operator: TestClient) -> None:

    owner, org = organization(operator)
    doc = publish(owner, org, "Atlas", strips(), "tif")
    path = org + "/documents/" + doc
    area = Region(left=0.02, top=0.4, right=0.52, bottom=0.6, confidence=97)
    reads = [
        ExtractedPage(
            number=1,
            total=3,
            status="ocr",
            scanned=True,
            chunks=[Chunk(body="15 minutes", page=1, location=area)],
        ),
        ExtractedPage(number=2, total=3, status="blank", chunks=[]),
        ExtractedPage(number=3, total=3, status="unreadable", scanned=True, chunks=[]),
    ]
    with (
        patch.object(page_jobs, "parse_image", side_effect=reads),
        patch.object(embeddings, "remote") as sent,
    ):
        drain()
        sent.assert_not_called()
    result = owner.get(path).json()
    assert (
        result["latest"]["details"]["state"] == "review" and result["published"] is None
    )
    assert result["latest"]["excluded_pages"] == [3]
    assert owner.get(path + "/versions/1/pages").json()["items"][0]["number"] == 3
