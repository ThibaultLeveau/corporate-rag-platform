"""Round-trip inline illustrations independently of printed pagination."""

from io import BytesIO
from unittest.mock import patch
from zipfile import ZipFile

import pytest
from fastapi.testclient import TestClient
from PIL import Image, ImageChops

from service import embeddings, generation, ingestion, office_images, scans
from service.blocks import CaptureSettings
from service.errors import Problem
from tests import fixtures
from tests.slide_capture import sample, screenshot
from tests.test_access import organization
from tests.test_knowledge import configured, drain, publish
from tests.test_slide_capture import recognized
from tests.xlsb import package


def change(fmt: str, name: str, before: str, after: str) -> bytes:
    with ZipFile(BytesIO(sample(fmt))) as source:
        entries = {item: source.read(item) for item in source.namelist()}
    assert before.encode() in entries[name]
    entries[name] = entries[name].replace(before.encode(), after.encode(), 1)
    return package(entries)


@pytest.mark.parametrize("fmt", ["docx", "odt", "rtf", "doc", "pages"])
def test_inline_illustration(fmt: str) -> None:
    raw = sample(fmt)
    with pytest.raises(Problem, match="ocr_disabled"):
        ingestion.extract(fmt, raw, CaptureSettings(enabled=False))
    page = office_images.preview(fmt, raw, 2)
    assert page.width == 2600
    assert page.height == (975 if fmt == "rtf" else 990)
    # Compare against a separately cropped source. The raw PNG carries
    # one private line above the crop and another to the right of it.
    expected = (
        screenshot()
        .crop((0, 320, 840, 640))
        .resize(page.size, Image.Resampling.LANCZOS)
    )
    assert ImageChops.difference(page, expected).getbbox() is None
    result = [recognized(raw, n, CaptureSettings(), fmt=fmt) for n in (1, 2, 3)]
    assert [r.status for r in result] == ["native", "ocr", "native"]
    assert [c.body for r in result for c in r.chunks] == [
        "Support Atlas",
        "Escalade",
        "P1 sous 15 minutes",
        "Contacter la permanence.",
    ]
    assert "SECRET" not in str(result)
    with pytest.raises(ValueError, match="parser_limit"):
        recognized(raw, 2, CaptureSettings(page_limit=1), used=1, fmt=fmt)


@pytest.mark.parametrize(
    "fmt,name,old,new",
    [
        (
            "docx",
            "word/_rels/document.xml.rels",
            'Target="media/image1.png"',
            'TargetMode="External" Target="https://example.invalid/p.png"',
        ),
        ("docx", "word/document.xml", 'r:embed="rId2"', 'r:link="rId2"'),
        (
            "docx",
            "word/document.xml",
            'mc:Choice Requires="wps"',
            'mc:Choice Requires="private"',
        ),
        (
            "docx",
            "word/document.xml",
            'mc:Choice Requires="wps"',
            'mc:Choice xmlns:wps="urn:unknown" Requires="wps"',
        ),
        ("docx", "word/document.xml", "<a:xfrm>", '<a:xfrm rot="120000">'),
        ("docx", "word/document.xml", "<a:srcRect", '<a:srcRect t="100"/><a:srcRect'),
        ("docx", "word/document.xml", "<wp:inline", "<wp:anchor/><wp:inline"),
        ("odt", "content.xml", 'text:anchor-type="as-char"', 'text:anchor-type="page"'),
        ("odt", "content.xml", 'xlink:href="Pictures/', 'xlink:href="../Pictures/'),
        ("odt", "content.xml", 'fo:clip="rect(', 'fo:clip="rect(1cm,'),
        (
            "odt",
            "content.xml",
            'draw:name="Atlas"',
            'draw:transform="rotate (3)" draw:name="Atlas"',
        ),
    ],
)
def test_unverifiable_image_is_rejected(
    fmt: str, name: str, old: str, new: str
) -> None:
    with pytest.raises(Problem, match="invalid_file"):
        ingestion.extract(fmt, change(fmt, name, old, new))


@pytest.mark.parametrize(
    "fmt,name,old,new",
    [
        ("docx", "word/document.xml", "<wp:docPr ", '<wp:docPr hidden="1" '),
        ("odt", "content.xml", "<draw:frame ", '<draw:frame draw:display="none" '),
    ],
)
def test_private_picture_is_not_read(fmt: str, name: str, old: str, new: str) -> None:
    raw = change(fmt, name, old, new)
    with patch.object(scans, "orient") as detect:
        data = list(office_images.complete(fmt, raw, CaptureSettings()))
    detect.assert_not_called()
    assert [c.body for c in data] == [
        "Support Atlas",
        "Escalade",
        "Contacter la permanence.",
    ]


@pytest.mark.parametrize(
    "fmt,name", [("docx", "word/document.xml"), ("odt", "content.xml")]
)
def test_unread_illustration_remains_a_logical_part(
    fmt: str, name: str, operator: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(embeddings, "remote", fixtures.vectors)
    monkeypatch.setattr(generation, "request_provider", fixtures.reply)
    owner, org = organization(operator)
    configured(owner, org, "atlas")
    owner.put(org + "/capture", json={"enabled": False}).raise_for_status()
    raw = change(fmt, name, "Contacter la permanence.", "Support P1 sous 30 minutes.")
    doc = publish(owner, org, "Atlas", raw, fmt)
    path = org + "/documents/" + doc
    version = path + "/versions/1"
    drain()
    review = owner.get(version + "/review").raise_for_status().json()
    assert review["excluded_pages"] == [2] and review["physical_pages"] == 3
    decision = {"action": "approve", "revision": review["revision"]}
    assert (
        owner.post(
            version + "/review", json={**decision, "excluded_pages": [1]}
        ).status_code
        == 409
    )
    owner.post(
        version + "/review", json={**decision, "excluded_pages": [2]}
    ).raise_for_status()
    drain()
    document = owner.get(path).raise_for_status().json()
    assert document["published_logical_parts"] and document[
        "published_excluded_pages"
    ] == [2]
    for suffix in ("/blocks", "/corrections"):
        report = owner.get(version + suffix).raise_for_status().json()
        assert report["logical_parts"] and report["excluded_pages"] == [2]
    with patch.object(generation, "complete", wraps=generation.complete) as outbound:
        session = (
            owner.post(org + "/answers", json={"question": "P1 response time?"})
            .raise_for_status()
            .json()
        )
        assert "15 minutes" not in str(outbound.call_args)
    turn = session["turns"][0]
    assert "30 minutes" in turn["answer"]
    assert turn["partial_sources"] == [
        {
            "document_id": doc,
            "version": 1,
            "title": "Atlas",
            "excluded_pages": [2],
            "logical_parts": True,
        }
    ]
    source = (
        owner.get(org + "/citations/" + turn["citations"][0]).raise_for_status().json()
    )
    assert (
        source["page"] == 3
        and source["logical_parts"]
        and source["excluded_pages"] == [2]
    )
