"""An OCR cell is a single editable value until its table is approved."""

from pathlib import Path
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from service import embeddings, page_jobs, parsers, pdf_regions, scans
from service.blocks import CaptureSettings, ExtractedPage
from tests import fixtures
from tests.test_access import organization
from tests.test_article_attachments import BINARY, key, reserve
from tests.test_articles import start
from tests.test_attachment_citations import publish
from tests.test_corrections import CHANGE
from tests.test_knowledge import drain, file

SOURCE = Path(__file__).with_name("data") / "scan-tables.pdf"


def transcribe(
    raw: bytes, policy: CaptureSettings, number: int, used: int, *, weak: bool = False
) -> ExtractedPage:
    # Deterministic OCR at the engine boundary. The worker suite also
    # verifies both pages against Tesseract without this substitution.
    def engine(
        image: Image.Image, settings: CaptureSettings
    ) -> tuple[list[scans.Line], float, tuple[int, int]]:
        lines = []
        year = 2024 + number
        for top, country, price, term in [
            (537, "Belgique", 139 + number * 20, 18),
            (1059, "France", 89 + number * 30, 12),
        ]:
            for i, row in enumerate(
                [
                    ("Offre", f"Tarif / Price {year}", "Engagement"),
                    (f"Pro {country}", f"{price} € HT", f"{term} mois"),
                    (f"Essentiel {country}", "85 € HT", "6 mois"),
                ]
            ):
                for left, val in zip((160, 710, 1300), row, strict=True):
                    y = top + 108 * i + 35 - (1650 - image.height)
                    score = 55 if weak and val == "149 € HT" else 99
                    line = scans.recognized_line(
                        ((val, (left, y, left + 250, y + 36), score),), "fr+en"
                    )
                    assert line
                    lines.append(line)
        return lines, 0.0, image.size

    with patch.object(scans, "orient", side_effect=engine):
        return pdf_regions.pdf_page(raw, policy, number, used)


@pytest.fixture(autouse=True)
def deterministic(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(embeddings, "remote", fixtures.vectors)


def test_review_corrects_the_proof_and_rebuilds_every_dependent_label(
    operator: TestClient,
) -> None:
    owner, org = organization(operator)
    owner.put(org + "/capture", json={"validation": "scans"}).raise_for_status()
    doc = (
        org
        + "/documents/"
        + owner.post(
            org + "/documents",
            json={"title": "Scans", **file(SOURCE.read_bytes(), "pdf")},
        )
        .raise_for_status()
        .json()["id"]
    )
    with (
        patch.object(
            page_jobs,
            "parse_page",
            side_effect=lambda *args: transcribe(*args, weak=True),
        ),
        patch.object(embeddings, "embed") as indexed,
    ):
        drain()
        indexed.assert_not_called()

    def edit(number: int, updates: dict[str, str]) -> None:
        uri = doc + "/versions/" + str(number) + "/review"
        page = (
            owner.get(uri, params={"offset": 20, "limit": 20}).raise_for_status().json()
        )
        positions = {}
        for item in page["items"]:
            cell = item["chunk"]["location"].get("grid")
            if cell and cell["table"] == 2:
                positions[cell["address"]] = item
        assert len(positions) == 9
        target = positions["B2"]["chunk"]
        assert target["body"] == ("149 € HT" if number == 1 else "157 € HT")
        if number == 1:
            assert target["uncertain_values"][0]["confidence"] == 55
        else:
            assert target["location"]["corrected"]
        rev = page["revision"]
        for address, body in updates.items():
            owner.post(
                uri,
                json={
                    **CHANGE,
                    "body": body,
                    "position": positions[address]["position"],
                    "revision": rev,
                },
            ).raise_for_status()
            rev += 1
        owner.post(uri, json={"revision": rev, "action": "approve"}).raise_for_status()
        drain()

    def verify(year: str, amount: str) -> None:
        items = [
            p
            for off in (0, 20)
            for p in owner.get(doc + "/passages", params={"offset": off, "limit": 20})
            .raise_for_status()
            .json()
        ]
        row = {
            p["location"]["address"]: p
            for p in items
            if p["page"] == 2 and p["location"].get("table") == "2"
        }
        assert len(row) == 9
        assert row["B2"]["body"] == "2 · Pro Lyon · " + year + "\n" + amount
        assert row["B2"]["origin"]["method"] == "corrected"
        assert row["B3"]["body"] == "2 · Essentiel France · " + year + "\n85 € HT"
        assert row["C2"]["body"] == "2 · Pro Lyon · Engagement\n12 mois"
        assert row["C2"]["origin"]["method"] == "ocr"
        assert all(
            "Pro France" not in p["body"] and "2026" not in p["body"]
            for p in row.values()
        )

    edit(1, {"A2": "Pro Lyon", "B1": "Tarif / Price 2027", "B2": "157 € HT"})
    verify("Tarif / Price 2027", "157 € HT")
    original = doc + "/versions/1"
    assert owner.get(original + "/corrections").json()["total"] == 3
    assert (
        owner.post(
            original + "/review-copy", headers=key(), json={"expected_latest": 1}
        ).status_code
        == 202
    )
    with patch.object(page_jobs, "parse_page") as parse:
        drain()
        parse.assert_not_called()
    verify("Tarif / Price 2027", "157 € HT")
    edit(2, {"B1": "Tarif / Price 2028", "B2": "160 € HT"})
    verify("Tarif / Price 2028", "160 € HT")
    owner.post(original + "/restore", json={"expected_latest": 2}).raise_for_status()
    drain()
    assert owner.get(doc).json()["latest"]["details"]["state"] == "review"
    edit(3, {})
    verify("Tarif / Price 2027", "157 € HT")


def test_two_scans_require_approval_and_never_share_headers(
    operator: TestClient,
) -> None:
    owner, org = organization(operator)
    draft = start(owner, org, markdown="Prices")
    raw = SOURCE.read_bytes()
    identifiers = []
    for revision in (1, 2):
        slot = reserve(owner, draft, raw, f"Scan{revision}.pdf", revision)
        identifiers.append(slot.rsplit("/", 1)[1])
        owner.put(
            slot + f"/file?revision={revision + 1}", content=raw, headers=BINARY
        ).raise_for_status()
        chunks = transcribe(raw, CaptureSettings(), 2, 0).chunks
        for i, c in enumerate(chunks):
            if c.body == "Tarif / Price 2026":
                chunks[i] = c.model_copy(
                    update={"body": "Tarif " + str(2024 + revision)}
                )
        with patch.object(parsers, "run", return_value=chunks):
            drain()
        assert owner.get(slot).json()["state"] == "review"
        owner.post(
            slot + "/approve", json={"revision": revision + 1}, headers=key()
        ).raise_for_status()
    doc = publish(owner, draft, revision=3)
    drain()
    path = org + "/documents/" + doc
    page = [
        p
        for off in (0, 20)
        for p in owner.get(path + "/passages", params={"offset": off, "limit": 20})
        .raise_for_status()
        .json()
        if p["body"].endswith("149 € HT")
    ]
    assert len(page) == 2
    for p in page:
        year = 2025 + identifiers.index(p["origin"]["attachment"]["id"])
        assert p["body"] == f"2 · Pro France · Tarif {year}\n149 € HT"
        row = (
            owner.get(org + "/citations/" + p["id"] + "/row").raise_for_status().json()
        )
        assert row["total"] == 3 and row["items"][1]["passage_id"] == p["id"]


def test_rule_removal_requires_a_clear_margin_and_full_coverage() -> None:
    from service import pdf_grids

    image = pdf_regions.preview(SOURCE.read_bytes(), 1)
    first, second = pdf_grids.detect(image)
    original = image.tobytes()
    assert not pdf_grids.clear_rules(image, first, (125, 0, image.width, image.height))
    assert image.tobytes() == original
    image.putpixel((round(image.width * first.xs[1]) + 3, 570), 0)
    ink = image.tobytes()
    whole = 0, 0, image.width, image.height
    assert not pdf_grids.clear_rules(image, first, whole)
    assert image.tobytes() == ink
    assert pdf_grids.clear_rules(image, second, whole)
    assert image.getpixel((672, 1090)) == 255
    assert pdf_regions.preview(SOURCE.read_bytes(), 1).tobytes() == original


@pytest.mark.parametrize(
    "reason", ["rotation", "overlap", "missing", "split", "native"]
)
def test_uncertain_transcription_keeps_free_text(reason: str) -> None:
    from service import pdf_grids, pdf_tables
    from service.blocks import Region

    raw = SOURCE.read_bytes()
    first = pdf_grids.detect(pdf_regions.preview(raw, 1))[0]
    items = transcribe(raw, CaptureSettings(), 1, 0).chunks[:9]
    for i, c in enumerate(items):
        assert isinstance(c.location, Region)
        items[i] = c.model_copy(
            update={"location": c.location.model_copy(update={"grid": None})}
        )
    loc = items[4].location
    assert isinstance(loc, Region)
    if reason == "missing":
        del items[4]
    elif reason == "split":
        items.append(items[4])
    else:
        changes: dict[str, dict[str, float | None]] = {
            "rotation": {"rotation": 180.0},
            "overlap": {"right": 0.84},
            "native": {"confidence": None},
        }
        items[4] = items[4].model_copy(
            update={"location": loc.model_copy(update=changes[reason])}
        )
    assert pdf_tables.read(first, 1, items, "T-04", True) is None


def test_context_must_fit_the_same_evidence_position() -> None:
    from service import scanned_tables
    from service.blocks import Cell
    from service.errors import Problem

    items = transcribe(SOURCE.read_bytes(), CaptureSettings(), 1, 0).chunks
    items[1] = items[1].model_copy(update={"body": "a" * 100})
    result = scanned_tables.contextualize(items)
    assert len(result) == len(items)
    assert not any(isinstance(c.location, Cell) for c in result[:9])
    assert all(c.region and c.region.grid is None for c in result[:9])
    assert all(isinstance(c.location, Cell) for c in result[9:])
    with pytest.raises(Problem, match="integrity_failed"):
        scanned_tables.contextualize(items + [items[4]])
    with pytest.raises(Problem, match="integrity_failed"):
        scanned_tables.contextualize(items[1:])


def test_invalid_address_and_missing_page_never_parse() -> None:
    from service.blocks import Chunk

    sample = transcribe(SOURCE.read_bytes(), CaptureSettings(), 1, 0).chunks[0]
    for field in ("page", "address", "rotation", "column"):
        data = sample.model_dump()
        if field == "page":
            del data["page"]
        elif field == "address":
            data["location"]["grid"]["address"] = "B2"
        else:
            data["location"][field] = 1
        with pytest.raises(ValueError):
            Chunk.model_validate(data)
