"""The index can only use verifiable text at its reported coordinates."""

import json
from io import BytesIO
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from pypdf import PdfWriter
from pypdf.generic import ContentStream

from service import embeddings, generation, originals, page_jobs, pdf_regions
from service.blocks import CaptureSettings, Chunk, ExtractedPage, Region
from service.pdf_regions import pdf_page
from tests import fixtures
from tests.ocr_checks import acceptance_pdf, add_heading
from tests.test_access import add, create, organization
from tests.test_knowledge import assign, configured, drain, publish


def one(commands: bytes) -> bytes:
    writer = PdfWriter()
    page = writer.add_blank_page(595, 842)
    add_heading(page, writer, 780)
    data = ContentStream(None, writer)
    data.set_data(commands)
    page.replace_contents(data)
    stream = BytesIO()
    writer.write(stream)
    return stream.getvalue()


@pytest.mark.parametrize(
    "command",
    [
        b"BT /F1 14 Tf 50 780 Td 3 Tr (P1 99 hours) Tj ET",
        b"BT /F1 14 Tf 50 780 Td 1 g (P1 99 hours) Tj ET",
        b"BT /F1 14 Tf 50 780 Td (P1 99 hours) Tj ET 1 g 40 760 160 60 re f",
    ],
)
def test_hidden_text_does_not_make_an_empty_page_searchable(command: bytes) -> None:
    with patch.object(pdf_regions, "scan") as ocr:
        result = pdf_page(one(command), CaptureSettings(), 1, 0)
        ocr.assert_not_called()
    assert result.status == "blank" and result.chunks == []
    assert result.layer_warning == "hidden"


def test_hidden_digits_on_a_visible_line_require_a_new_visual_reading() -> None:
    for commands in (
        b"BT /F1 14 Tf 50 780 Td (Atlas ) Tj 1 g (99 h) Tj ET",
        b"BT /F1 14 Tf 50 780 Td (Atlas ) Tj 3 Tr (99 h) Tj ET",
        b"BT /F1 14 Tf 50 780 Td (Atlas 99 h) Tj ET 1 g 85 770 100 30 re f",
    ):
        result = pdf_page(one(commands), CaptureSettings(enabled=False), 1, 0)
        assert result.status == "disabled"
        assert result.layer_warning == "hidden"
        assert result.chunks == []


def test_layer_fallback_cannot_restore_an_invisible_number() -> None:
    result = pdf_page(acceptance_pdf(), CaptureSettings(enabled=False), 4, 0)
    assert result.status == "disabled"
    assert [c.body for c in result.chunks] == ["Atlas"]
    assert result.layer_warning == "hidden"


def test_visible_heading_is_not_masked_by_transparent_neighbors() -> None:
    commands = b"BT /F1 14 Tf 50 780 Td (Atlas) Tj ET BT /F1 15 Tf 50 680 Td 3 Tr (P1 99) Tj ET"
    result = pdf_page(one(commands), CaptureSettings(), 1, 0)
    assert result.status == "native" and [c.body for c in result.chunks] == ["Atlas"]
    assert result.layer_warning == "hidden"


def test_ocr_and_native_only_merge_duplicates_at_the_same_position() -> None:
    where = Region(left=0.2, top=0.4, right=0.7, bottom=0.6)
    same = where.model_copy(update={"confidence": 91})
    other = Region(left=0.2, top=0.8, right=0.7, bottom=0.9, confidence=96)
    native = Chunk(page=1, body="Atlas 15 min", location=where)
    copy = Chunk(page=1, body="Atlas  15 min", location=same)
    repeated = Chunk(page=1, body="Atlas 15 min", location=other)
    different = Chunk(page=1, body="Atlas 51 min", location=same)
    assert pdf_regions.merge([native], [copy, repeated]) == [native, repeated]
    assert pdf_regions.merge([native], [different]) == [native, different]


def test_invalid_font_placeholders_require_a_new_visual_reading() -> None:
    data = one(b"BT /F1 14 Tf 50 780 Td (Atlas \\(cid:24\\)) Tj ET")
    result = pdf_page(data, CaptureSettings(enabled=False), 1, 0)
    assert result.layer_warning == "incoherent" and result.status == "disabled"
    assert result.chunks == []


def test_short_references_are_valid_native_text() -> None:
    data = one(b"BT /F1 14 Tf 50 780 Td (INC-0427 PDK_3.4 VDD_IO 149 EUR) Tj ET")
    result = pdf_page(data, CaptureSettings(), 1, 0)
    assert result.layer_warning is None
    assert result.status == "native" and result.chunks[0].body.endswith("149 EUR")


def test_layer_warning_requires_review_before_approved_text_can_reach_chat(
    operator: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(embeddings, "remote", fixtures.vectors)
    monkeypatch.setattr(generation, "request_provider", fixtures.reply)
    owner, org = organization(operator)
    configured(owner, org, "atlas")
    editor = add(owner, org)
    reader = add(owner, org)
    branch = create(owner, org, "branches", "Division")
    team = create(owner, org, "teams", "API", branch)
    sibling = create(owner, org, "teams", "Network", branch)
    assign(owner, org, editor, [team])
    assign(owner, org, reader, [sibling])
    owner.put(org + "/capture", json={"threshold": 1}).raise_for_status()
    doc = publish(editor, org, "Atlas", acceptance_pdf(), "pdf", team_id=team)
    path = org + "/documents/" + doc
    version = path + "/versions/1"
    report = version + "/pages"
    query = {"team_id": team, "question": "Quel délai pour P1 ?"}

    def parse(
        raw: originals.Original, policy: CaptureSettings, number: int, used: int
    ) -> ExtractedPage:
        # Keep the real PDF parser and layer checks. The production Tesseract
        # executable and coordinates are verified in the Linux container.
        lines = {2: "P1 sous 15 minutes", 4: "Support 24h"}
        provided = (
            [
                Chunk(
                    page=number,
                    body=lines[number],
                    location=Region(
                        left=0.1, top=0.2, right=0.7, bottom=0.6, confidence=99
                    ),
                )
            ]
            if number in lines
            else []
        )
        with patch.object(pdf_regions, "scan", return_value=provided):
            assert isinstance(raw, bytes)
            return pdf_page(raw, policy, number, used)

    with patch.object(page_jobs, "parse_page", side_effect=parse) as reads:
        drain()
        assert reads.call_count == 4
    assert editor.get(path).json()["latest"]["details"]["state"] == "review"
    assert reader.get(report).status_code == owner.get(report).status_code == 404
    assert editor.post(org + "/search", json=query).json() == []
    coverage = editor.get(report).raise_for_status().json()
    assert coverage["attention"] == 1
    assert [r["number"] for r in coverage["items"]] == [4, 1, 2, 3]
    assert coverage["items"][0]["layer_warning"] == "hidden"
    review = version + "/review"
    pending = editor.get(review).raise_for_status().json()
    assert pending["total"] == 4 and "Support 99" not in str(pending)
    assert pending["priorities"] == [{"page": 4, "position": 4, "reason": "hidden"}]
    correction = {
        "revision": pending["revision"],
        "action": "correct",
        "position": 4,
        "body": "Support 24 h",
    }
    assert reader.post(review, json=correction).status_code == 404
    with patch.object(page_jobs, "parse_page") as reread:
        editor.post(review, json=correction).raise_for_status()
        assert editor.post(review, json=correction).status_code == 409
        editor.post(
            review, json={"action": "approve", "revision": pending["revision"] + 1}
        ).raise_for_status()
        drain()
        reread.assert_not_called()
    assert editor.get(report).json() == coverage
    passages = editor.get(path + "/passages").raise_for_status().json()
    assert [p["page"] for p in passages] == [1, 2, 4, 4]
    assert (
        passages[-1]["body"] == "Support 24 h"
        and passages[-1]["origin"]["method"] == "corrected"
    )
    assert "Support 99" not in str(passages)
    with patch.object(generation, "complete", wraps=generation.complete) as outbound:
        session = editor.post(org + "/answers", json=query).raise_for_status().json()
        sent = json.loads(outbound.call_args.args[-1])
        assert "Support 99" not in str(sent) and "P1 sous 15 minutes" in str(sent)
    turn = session["turns"][0]
    assert "15 minutes" in turn["answer"] and len(turn["citations"]) == 1
    citation = org + "/citations/" + turn["citations"][0]
    assert editor.get(citation).json()["page"] == 2
    assert editor.get(version + "/regions/2").headers["content-type"] == "image/png"
    assign(owner, org, editor, [])
    for url in (path, report, version + "/regions/2", citation):
        assert editor.get(url).status_code == 404
