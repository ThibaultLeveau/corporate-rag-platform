"""Spatial separation must survive geometry, recognition, and human corrections."""

import subprocess
from unittest.mock import patch

import pytest

from service import pdf_layout, review
from service.blocks import Chunk, PageSettings, Region
from service.pdf_regions import pdf_page
from tests.test_pdf_columns import SOURCE


def sample(
    body: str, x: float, y: float, width: float = 0.16, confidence: int | None = None
) -> Chunk:
    return Chunk(
        page=2,
        body=body,
        location=Region(
            left=x, top=y, right=x + width, bottom=y + 0.02, confidence=confidence
        ),
    )


def test_the_display_label_never_enters_a_process_argument() -> None:
    raw = SOURCE.read_bytes()
    item = pdf_page(raw, PageSettings(), 2, 0).chunks[3]
    assert isinstance(item.location, Region)
    with patch.object(subprocess, "run", wraps=subprocess.run) as render:
        png = review.render("pdf", raw, 2, item.location)
    assert png.startswith(b"\x89PNG")
    command = render.call_args.args[0]
    assert "A-12" not in str(command) and "page_label" not in str(command)
    assert "INC-0427" not in str(command)


def test_columns_reset_after_a_full_width_heading() -> None:
    lines = [
        sample("Title", 0.07, 0.04, 0.83),
        sample("Left", 0.07, 0.16),
        sample("Center", 0.4, 0.15, confidence=84),
        sample("Right", 0.7, 0.15),
        sample("3", 0.72, 0.23),
        sample("2", 0.4, 0.22, confidence=91),
        sample("1", 0.07, 0.21),
        sample("Heading", 0.07, 0.4, 0.81),
        sample("West", 0.07, 0.48),
        sample("East", 0.58, 0.49),
        sample("4", 0.07, 0.61),
        sample("5", 0.58, 0.62),
        sample("Foot", 0.07, 0.9, 0.85),
    ]
    chunks = pdf_layout.order(list(reversed(lines)), "III")
    assert [c.body for c in chunks] == [
        "Title",
        "Left",
        "1",
        "Center",
        "2",
        "Right",
        "3",
        "Heading",
        "West",
        "4",
        "East",
        "5",
        "Foot",
    ]
    assert [c.model_dump()["location"].get("column") for c in chunks] == [
        None,
        1,
        1,
        2,
        2,
        3,
        3,
        None,
        1,
        1,
        2,
        2,
        None,
    ]
    assert chunks[3].model_dump()["location"]["confidence"] == 84


def test_a_margin_and_an_indented_paragraph_do_not_make_columns() -> None:
    chunks = pdf_layout.order(
        [
            sample("A", 0.13, 0.1),
            sample("B", 0.17, 0.16),
            sample("C", 0.6, 0.44),
            sample("D", 0.6, 0.5),
        ],
        None,
    )
    assert all("column" not in c.model_dump()["location"] for c in chunks)
    assert all("page_label" not in c.model_dump()["location"] for c in chunks)
    with pytest.raises(ValueError, match="parser_limit"):
        pdf_layout.order([chunks[0]] * (pdf_layout.MAX_LINES + 1), None)


def test_force_keeps_reviewable_lines_and_uncertainty_on_the_correct_side() -> None:
    # Mimic a bilingual Tesseract page where each TSV line spans both columns.
    rows = []
    for line, values in enumerate(
        (
            ("Belgique", "France"),
            ("45 minutes", "15 minutes"),
            ("INC-0472", "INC-0427"),
        ),
        1,
    ):
        for x, value in zip((110, 966), values, strict=True):
            for i, word in enumerate(value.split()):
                score = 71 if word == "15" else 99
                rows.append(
                    f"5\t1\t1\t1\t{line}\t{i}\t{x + i * 60}\t{300 + 65 * line}\t52\t31\t{score}\t{word}"
                )
    job = subprocess.CompletedProcess(
        ["tesseract"], 0, stdout="\n".join(rows).encode(), stderr=b""
    )
    with patch.object(subprocess, "run", return_value=job):
        page = pdf_page(
            SOURCE.read_bytes(), PageSettings(force=True, threshold=80), 2, 0
        )
    assert page.status == "ocr"
    assert [c.body for c in page.chunks] == [
        "Belgique",
        "45 minutes",
        "INC-0472",
        "France",
        "15 minutes",
        "INC-0427",
    ]
    assert [c.model_dump()["location"]["column"] for c in page.chunks] == [
        1,
        1,
        1,
        2,
        2,
        2,
    ]
    assert all(c.model_dump()["location"]["page_label"] == "A-12" for c in page.chunks)
    target = page.chunks[4]
    loc = target.location
    assert isinstance(loc, Region) and loc.left > 0.5
    assert target.uncertain_values[0].start == 0 and target.uncertain_values[0].end == 2
    assert [v.confidence for c in page.chunks for v in c.uncertain_values] == [71]
