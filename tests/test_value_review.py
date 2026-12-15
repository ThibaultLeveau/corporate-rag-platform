"""A reliable-looking OCR line can hide an uncertain number, date or reference."""

import subprocess
from collections.abc import Sequence
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from service import diagnostics, embeddings, page_jobs, review, scans
from service.blocks import CaptureSettings, Chunk, ExtractedPage, Region
from tests import fixtures
from tests.test_access import add, organization
from tests.test_corrections import CHANGE, invoice
from tests.test_knowledge import drain, publish


def read(words: Sequence[tuple[str, float]], threshold: int = 80) -> list[Chunk]:
    bitmap = Image.new("L", (800, 200), 190)
    tsv = "\n".join(
        f"5\t1\t1\t1\t1\t{i}\t{20 + i}\t30\t20\t20\t{score}\t{word}"
        for i, (word, score) in enumerate(words)
    )
    job = subprocess.CompletedProcess(["tesseract"], 0, stdout=tsv.encode(), stderr=b"")
    with patch.object(subprocess, "run", return_value=job):
        return list(scans.scan(bitmap, 1, CaptureSettings(threshold=threshold)))


@pytest.mark.parametrize(
    "word,kind",
    [
        ("149,50", "amount"),
        ("$31.05", "amount"),
        ("14/02/2026", "date"),
        ("2026-03-19", "date"),
        ("INC-0427", "reference"),
        ("VDD_IO", "reference"),
        ("PDK_3.4", "reference"),
        ("15", "number"),
        ("12:30", "number"),
    ],
)
def test_one_low_score_intercepts_even_a_strong_line(word: str, kind: str) -> None:
    words = [
        ("E\u0301quipe", 97.1),
        ("📄", 96),
        ("Atlas", 96),
        ("pour", 94),
        ("le", 94),
        (word, 31.2),
    ]
    if word == "149,50":
        words.append(("EUR", 96))
    chunks = read(words)
    region = chunks[0].location
    assert isinstance(region, Region) and region.confidence and region.confidence >= 80
    assert review.requires_review(CaptureSettings(), chunks)
    assert diagnostics.measure(chunks, 80).confidence_min == 31
    assert diagnostics.measure(chunks, 80).below_threshold == 1
    assert chunks[0].body.startswith("Équipe 📄 Atlas")
    hints = chunks[0].model_dump()["uncertain_values"]
    assert [
        (h["kind"], h["confidence"], chunks[0].body[h["start"] : h["end"]])
        for h in hints
    ] == [(kind, 31, word)]


def test_cut_normalized_repeated_values_and_absent_scores() -> None:
    chunks = read(
        [("Atlas", 96)] * 92
        + [("Échéance", 93), ("15", 95), ("15", 38), ("INC-0427", 53)]
    )
    assert len(chunks) == 2
    assert "uncertain_values" not in chunks[0].model_dump()
    last = chunks[-1]
    values = last.model_dump()["uncertain_values"]
    assert [last.body[v["start"] : v["end"]] for v in values] == ["15", "INC-0427"]
    assert values[0]["start"] == last.body.rindex("15")
    assert diagnostics.measure(chunks, 80).below_threshold == 1
    assert (
        "uncertain_values"
        not in read([("Atlas", 96)] * 9 + [("15", 80), ("groupe", 40), ("32", -1)])[
            0
        ].model_dump()
    )
    assert (
        "uncertain_values"
        not in read([("Atlas", 96), ("15", 60)], threshold=50)[0].model_dump()
    )


def test_alerts_are_private_prioritized_and_disappear_after_correction(
    operator: TestClient, caplog: pytest.LogCaptureFixture
) -> None:
    owner, org = organization(operator)
    reader = add(owner, org)
    other, _ = organization(operator, "Outside")
    initial = read(
        [
            ("Facture", 95),
            ("Atlas", 95),
            ("total", 95),
            ("TTC", 95),
            ("99", 49),
            ("EUR", 95),
        ]
    )
    assert not review.requires_review(
        CaptureSettings(), read([("Atlas", 95), ("99", 90)])
    )
    visible = read([("Atlas", 95)])
    doc = org + "/documents/" + publish(owner, org, "Atlas", invoice(), "png")
    version = doc + "/versions/1"
    path = version + "/review"
    with (
        caplog.at_level("INFO"),
        patch.object(
            page_jobs,
            "parse_image",
            return_value=ExtractedPage(
                number=1, total=1, status="ocr", scanned=True, chunks=visible + initial
            ),
        ),
        patch.object(embeddings, "remote", side_effect=fixtures.vectors),
        patch.object(embeddings, "embed", wraps=embeddings.embed) as encode,
    ):
        drain()
        encode.assert_not_called()
        assert owner.get(doc).json()["latest"]["details"]["state"] == "review"
        for user in [reader, other]:
            response = user.get(path)
            assert response.status_code == (403 if user is reader else 404)
            assert response.json() == {
                "code": "forbidden" if user is reader else "not_found"
            }
            assert user.get(version + "/pages").status_code == 404
        first = owner.get(path, params={"limit": 1}).raise_for_status().json()
        assert first["value_alerts"] == [{"page": 1, "position": 2, "confidence": 49}]
        assert "99" not in first["items"][0]["chunk"]["body"]
        second = owner.get(path, params={"offset": 1}).json()["items"][0]["chunk"]
        assert second["uncertain_values"][0]["kind"] == "amount"
        page = owner.get(version + "/pages").json()
        assert page["attention"] == 1 and page["items"][0]["confidence_min"] == 49
        change = {**CHANGE, "position": 2}
        owner.post(path, json=change).raise_for_status()
        assert owner.post(path, json=change).status_code == 409
        draft = owner.get(path).json()
        assert not draft.get("value_alerts")
        assert "uncertain_values" not in draft["items"][1]["chunk"]
        assert not owner.get(doc).json()["published"]
        owner.post(path, json={"revision": 2, "action": "approve"}).raise_for_status()
        drain()
        assert encode.called and "99 EUR" not in str(encode.call_args_list)
        assert owner.get(doc).json()["published"] == 1
        assert owner.get(path).status_code == 404
        assert "Facture Atlas" not in caplog.text
