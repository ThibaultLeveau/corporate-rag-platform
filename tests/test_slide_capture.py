"""Read the displayed portion of the screenshot only, retain access checks."""

from unittest.mock import patch
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy.orm import Session

from service import (
    embeddings,
    generation,
    identity,
    ingestion,
    office_images,
    page_jobs,
    retrieval,
    scans,
)
from service.blocks import CaptureSettings, ExtractedPage, Region
from service.db import engine
from service.errors import Problem
from service.schemas import Search
from service.visibility import visibility
from tests import fixtures
from tests.slide_capture import LINK, PICTURE, deck, sample
from tests.test_access import add, create, organization
from tests.test_knowledge import assign, configured, drain, file, publish


@pytest.mark.parametrize(
    "raw",
    [
        deck(link=LINK.replace("../media/evidence.png", "https://example.com/content")),
        deck(link=LINK.replace("../media/", "../../ppt/media/")),
        deck(link=LINK + LINK),
        deck(data=b"corrupt"),
        deck(
            "<mc:AlternateContent><mc:Fallback>"
            + PICTURE
            + "</mc:Fallback></mc:AlternateContent>"
        ),
        deck(PICTURE.replace("<a:xfrm>", '<a:xfrm rot="5400000">')),
        deck(
            PICTURE.replace(
                '<a:blip r:embed="rId50"/>',
                '<a:blip r:embed="rId50"><a:alphaModFix amt="0"/></a:blip>',
            )
        ),
        deck(shape=PICTURE.replace("r:embed=", "r:link=")),
        deck(shape=PICTURE.replace('prst="rect"', 'prst="ellipse"')),
    ],
    ids=[
        "external",
        "traversal",
        "duplicate",
        "broken",
        "ambiguous",
        "rotated",
        "transparent",
        "linked",
        "mask",
    ],
)
def test_invalid_picture(raw: bytes) -> None:
    with pytest.raises(Problem, match="invalid_file"):
        ingestion.extract("pptx", raw)


def test_attachment_cannot_publish_the_heading_without_the_image() -> None:
    with pytest.raises(Problem, match="ocr_disabled"):
        ingestion.extract("pptx", deck(), CaptureSettings(enabled=False))


def recognized(
    raw: bytes, number: int, policy: CaptureSettings, used: int = 0, fmt: str = "pptx"
) -> ExtractedPage:
    def detect(
        image: Image.Image, settings: CaptureSettings
    ) -> tuple[list[scans.Line], float, tuple[int, int]]:
        ink = image.point(lambda x: 255 - x).getbbox()
        assert ink is not None
        if fmt in ("docx", "odt", "rtf", "doc", "pages"):
            assert ink[2] < image.width * 0.86
            assert ink[1] > image.height * 0.10
        else:
            assert ink[2] < image.width * 0.56
        assert ink[3] < image.height * 0.50
        return [scans.Line("P1 sous 15 minutes", ink, 96, "fr+en")], 0.0, image.size

    with patch.object(scans, "orient", side_effect=detect):
        return office_images.read(fmt, raw, number, policy, used)


@pytest.mark.parametrize("question", ["Quel délai pour P1 ?", "P1 response time?"])
@pytest.mark.parametrize(
    "kind", ["pptx", "odp", "ppt", "key", "docx", "odt", "rtf", "doc", "pages"]
)
def test_rank_and_revoke(
    kind: str, operator: TestClient, monkeypatch: pytest.MonkeyPatch, question: str
) -> None:
    monkeypatch.setattr(embeddings, "remote", fixtures.vectors)
    monkeypatch.setattr(generation, "request_provider", fixtures.reply)
    owner, org = organization(operator)
    configured(owner, org, "atlas")
    author = add(owner, org)
    reader = add(owner, org)
    branch = create(owner, org, "branches", "Support")
    tech = create(owner, org, "teams", "Atlas", branch)
    sibling = create(owner, org, "teams", "Other", branch)
    assign(owner, org, author, [tech, sibling])
    assign(owner, org, reader, [tech])
    publish(author, org, "Private", b"SECRET P1 P1 P1 90 minutes", team_id=sibling)
    doc = publish(author, org, "Atlas", sample(kind), kind, team_id=tech)

    def parse(
        fmt: str, raw: bytes, policy: CaptureSettings, number: int, used: int
    ) -> ExtractedPage:
        assert fmt == kind
        return recognized(raw, number, policy, used, fmt)

    with patch.object(page_jobs, "parse_office", side_effect=parse):
        drain()
    with Session(engine) as db:
        rights = visibility(
            db,
            UUID(org.split("/")[-1]),
            identity.identify(db, reader.cookies["corporate"]),
        )
        ranks = []
        for hybrid in (False, True):
            hits = retrieval.search(
                db, rights, Search(question=question), hybrid=hybrid
            )
            assert all(
                str(hit.document_id) == doc and "SECRET" not in hit.body for hit in hits
            )
            found = [
                i
                for i, h in enumerate(hits[:5], 1)
                if isinstance(h.location, Region) and "15 minutes" in h.body
            ]
            print("Office capture", kind, question, hybrid, found)
            ranks.append(found)
        assert ranks == [[1], [1]]
    with patch.object(generation, "complete", wraps=generation.complete) as outbound:
        chat = (
            reader.post(org + "/answers", json={"question": question})
            .raise_for_status()
            .json()
        )
        assert "SECRET" not in str(outbound.call_args)
    turn = chat["turns"][0]
    assert "15 minutes" in turn["answer"]
    url = org + "/citations/" + turn["citations"][0]
    citation = reader.get(url).raise_for_status().json()
    assert citation["origin"]["method"] == "ocr"
    if kind in ("docx", "odt", "rtf", "doc", "pages"):
        assert citation["page"] == 2 and citation["location"]["illustration"] == 1
        assert (
            citation["section"] == "Support Atlas"
            and "slide" not in citation["location"]
        )
    else:
        assert citation["location"]["slide"] == 1 and citation["location"]["block"] == 2
    region = (
        org + "/documents/" + doc + "/versions/1/regions/" + str(citation["position"])
    )
    assert reader.get(region).content.startswith(b"\x89PNG")
    assert owner.get(region).status_code == 404
    assign(owner, org, reader, [])
    for route in (url, region, org + "/conversations/" + chat["id"]):
        assert reader.get(route).status_code == 404


@pytest.mark.parametrize(
    "shape",
    [
        PICTURE.replace('id="51"', 'hidden="true" id="51"'),
        PICTURE.replace('x="720000"', 'x="13000000"'),
        PICTURE.replace('cx="8400000"', 'cx="0"'),
    ],
)
def test_hidden_or_off_canvas_file_is_not_read(shape: str) -> None:
    raw = deck(shape, link="", data=b"unreadable")
    page = office_images.read("pptx", raw, 1, CaptureSettings(), 0)
    assert page.status == "native" and [c.body for c in page.chunks] == ["Atlas"]


def test_composition_is_identical_in_ocr_and_preview() -> None:
    from service.packages import office_package

    raw = deck()
    with office_package(raw) as z:
        full = office_images.layout(z, "pptx", 1)
        canvas = full.preview()
        assert canvas.size == (2600, 1463)
        visible = canvas.point(lambda x: 255 - x).getbbox()
        assert (
            visible is not None
            and 228 <= visible[0] <= 260
            and 650 < visible[1] < 720
            and visible[2] < 1100
        )
        assert canvas.crop((1290, 0, 2600, 1463)).getextrema() == (255, 255)
        assert not office_images.layout(z, "pptx", 2).shapes
    page = recognized(raw, 1, CaptureSettings())
    area = page.chunks[1].location
    assert isinstance(area, Region)
    assert area.slide == 1 and area.block == 2 and area.right < 0.48
    with pytest.raises(ValueError, match="parser_limit"):
        recognized(raw, 1, CaptureSettings(page_limit=1), 1)
    with patch.object(scans, "scan", return_value=iter(())):
        unreadable = office_images.read("pptx", raw, 1, CaptureSettings(), 0)
        assert unreadable.status == "unreadable" and not unreadable.chunks
    with pytest.raises(Problem, match="parser_limit"):
        ingestion.extract("pptx", deck(PICTURE * 11))


@pytest.mark.parametrize(
    "kind", ["pptx", "odp", "ppt", "key", "docx", "odt", "rtf", "doc", "pages"]
)
def test_disabled_to_selective_ocr_correction_and_restore(
    kind: str,
    operator: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from tests.test_recognitions import key

    word = kind in ("docx", "odt", "rtf", "doc", "pages")
    page_number = 2 if word else 1
    other = 1 if word else 2
    position = 3 if word else 2

    monkeypatch.setattr(embeddings, "remote", fixtures.vectors)
    author, org = organization(operator)
    author.put(org + "/capture", json={"enabled": False}).raise_for_status()
    doc = publish(author, org, "Atlas", sample(kind), kind)
    base = org + "/documents/" + doc
    v = base + "/versions/1"
    with patch.object(page_jobs, "PAGES_PER_TURN", 1):
        assert ingestion.process()
        assert author.get(v + "/pages").raise_for_status().json()["processed"] == 1
    with patch.object(embeddings, "remote") as sent:
        drain()
        sent.assert_not_called()
    report = author.get(v + "/pages").raise_for_status().json()
    assert report["attention"] == 1
    assert [item["number"] for item in report["items"] if item["reused"]] == [1]
    review = author.get(v + "/review").raise_for_status().json()
    assert review["image_pages"] == review["excluded_pages"] == [page_number]
    assert {p["chunk"]["page"] for p in review["items"]} == ({1, 3} if word else {3})
    assert (
        author.post(
            v + "/review", json={"action": "approve", "revision": review["revision"]}
        ).status_code
        == 409
    )
    ticket = {
        "mode": "force",
        "pages": [page_number],
        "language": "fr",
        "revision": review["revision"],
    }
    for page in [other, 3]:
        assert (
            author.post(
                v + "/recognitions", json={**ticket, "pages": [page]}, headers=key()
            ).status_code
            == 422
        )
    response = author.post(
        v + "/recognitions", json=ticket, headers=key()
    ).raise_for_status()
    status = response.headers["Location"]
    trial = recognized(
        sample(kind), page_number, CaptureSettings(languages="fr"), fmt=kind
    )
    with patch.object(page_jobs, "parse_office", return_value=trial) as parser:
        drain()
        parser.assert_called_once()
        assert (
            parser.call_args.args[3:] == (page_number, 0)
            and parser.call_args.args[2].force
        )
    compared = author.get(status).raise_for_status().json()
    assert not compared["before"]
    if word:
        assert compared["after"][0]["location"]["illustration"] == 1
    else:
        assert compared["after"][1]["location"]["slide"] == 1
    assert (
        author.get(status + f"/pages/{page_number}/original").headers["content-type"]
        == "image/png"
    )
    assert author.get(status + f"/pages/{other}/original").status_code == 404
    revision = author.get(v + "/review").json()["revision"]
    author.put(
        status + "/decision",
        json={"action": "apply", "revision": revision},
        headers=key(),
    ).raise_for_status()
    after = author.get(v + "/review").raise_for_status().json()
    assert (
        after["total"] == (4 if word else 12 if kind == "key" else 16)
        and "excluded_pages" not in after
    )
    assert author.get(status + f"/pages/{page_number}/original").status_code == 404
    author.post(
        v + "/review",
        json={
            "action": "correct",
            "position": position,
            "body": "P1 sous 15 min",
            "reason": "wording",
            "revision": after["revision"],
        },
    ).raise_for_status()
    edited = author.get(v + "/review").json()
    author.post(
        v + "/review", json={"action": "approve", "revision": edited["revision"]}
    ).raise_for_status()
    with patch.object(page_jobs, "parse_office") as parser:
        drain()
        parser.assert_not_called()
    published = author.get(base + "/passages").raise_for_status().json()
    if word:
        assert published[position - 1]["location"]["illustration"] == 1
        assert published[position - 1]["logical_parts"]
    else:
        assert published[1]["location"]["block"] == 2
    assert published[position - 1]["origin"]["method"] == "corrected"
    assert author.get(v + f"/regions/{position}").status_code == 200
    assert author.get(v + "/diagnostic").json()["can_open_review"]
    author.post(base + "/versions", json=file(b"Updated version")).raise_for_status()
    drain()
    author.post(v + "/restore", json={"expected_latest": 2}).raise_for_status()
    with patch.object(page_jobs, "parse_office") as parser:
        drain()
        parser.assert_not_called()
    restored = author.get(base + "/passages").raise_for_status().json()
    assert (
        restored[position - 1]["location"] == published[position - 1]["location"]
        and restored[position - 1]["version"] == 3
    )
    # Reopen the reviewed transcript as a private working copy. A cell
    # stores its literal value in the source span and its headers in body.
    source = base + "/versions/3"
    assert author.get(source + "/diagnostic").json()["can_open_review"]
    author.post(
        source + "/review-copy",
        json={"expected_latest": 3},
        headers=key(),
    ).raise_for_status()
    with patch.object(page_jobs, "parse_office") as parser:
        drain()
        parser.assert_not_called()
    copied = base + "/versions/4"
    report_copy = author.get(copied + "/diagnostic").raise_for_status().json()
    assert report_copy["state"] == "review", report_copy.get("error")
    checked = author.get(copied + "/review?limit=20").raise_for_status().json()
    assert [row["chunk"]["body"] for row in checked["items"]] == [
        row["body"] for row in restored
    ]
    assert author.get(base + "/passages").raise_for_status().json() == restored
