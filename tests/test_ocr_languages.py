"""Check the policy, actual engine choice and integrity of ambiguous readings."""

import subprocess
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from service import embeddings, ingestion, originals, page_jobs, scans
from service.blocks import CaptureSettings, ExtractedPage
from service.errors import Problem
from tests import fixtures
from tests.ocr_checks import encode, page
from tests.test_access import add, organization
from tests.test_image_pages import strips
from tests.test_knowledge import drain, file, publish


def line(value: str, score: int = 95) -> scans.Line:
    return scans.Line(value, (10, 10, 170, 55), score)


@pytest.mark.parametrize(
    ("content", "expected"),
    [
        ("Le contrat est de 15 mois", "fr"),
        ("Send the report within 8 days", "en"),
        ("The total est de 15 euros per day", "fr+en"),
        ("VDD_IO PDK_3.4 INC-0427", "fr+en"),
        ("Le le le 15", "fr+en"),
        ("15", "fr+en"),
    ],
)
def test_one_additional_reading_only_for_clear_language(
    content: str, expected: str
) -> None:
    image = Image.new("L", (200, 80), 0)
    with patch.object(scans, "recognize", return_value=[line(content)]) as engine:
        result = list(scans.scan(image, 1, CaptureSettings(automatic_language=True)))
    # Short numeric labels still require checking four orientations.
    rotations = 1 if len(content) >= 8 else 4
    assert [call.args[1] for call in engine.call_args_list] == (
        ["fr+en"] * rotations + ([] if expected == "fr+en" else [expected])
    )
    assert (
        result[0].location
        and result[0].location.model_dump()["ocr_languages"] == expected
    )


@pytest.mark.parametrize(
    ("alternative", "confidence"),
    [
        ("Le délai est de 51 minutes PDK_3.4", 99),
        ("Le délai est de 15 minutes PDK_3.5", 99),
        ("Le délai est de 15 minutes PDK_3.4", 87),
        ("Le délai est de 15 minutes", 99),
    ],
)
def test_a_second_read_cannot_replace_a_number_or_reduce_confidence(
    alternative: str, confidence: int
) -> None:
    image = Image.new("L", (200, 80), 0)
    source = "Le délai est de 15 minutes PDK_3.4"
    with patch.object(
        scans,
        "recognize",
        side_effect=[[line(source)], [line(alternative, confidence)]],
    ):
        result = list(scans.scan(image, 1, CaptureSettings(automatic_language=True)))
    assert result[0].body == source
    assert (
        result[0].location
        and result[0].location.model_dump()["ocr_languages"] == "fr+en"
    )


@pytest.mark.parametrize(
    ("source", "alternative"),
    [
        ("Le tarif est de 149 €", "Le tarif est de 149 $"),
        ("Le délai est de 15 minutes", "Le délai est de 15 secondes"),
        ("The voltage is - 3.4 V", "The voltage is + 3.4 V"),
        ("The discount is 5 %", "The discount is 5 £"),
    ],
)
def test_language_choice_keeps_signs_currencies_and_units(
    source: str, alternative: str
) -> None:
    assert not scans.compatible(line(source), line(alternative, 99))


@pytest.mark.parametrize("exit_code", [0, 1])
def test_abandoned_language_never_returns_a_partial_reading(exit_code: int) -> None:
    image = Image.new("L", (140, 80), 0)
    message = b"Failed loading language 'fra'\nPrivate diagnostic"
    command = scans.ocr_command("fr+en")
    with (
        patch.object(
            subprocess,
            "run",
            return_value=subprocess.CompletedProcess(
                command,
                exit_code,
                stdout=b"5\t1\t1\t1\t1\t1\t35\t13\t42\t32\t98\tPrivate\n",
                stderr=message,
            ),
        ),
        pytest.raises(ValueError, match="^ocr_missing$"),
    ):
        scans.recognize(image, "fr+en")


def test_language_error_and_timeout_are_distinct() -> None:
    image = Image.new("L", (140, 80), 0)
    command = scans.ocr_command("en")
    with (
        patch.object(
            subprocess,
            "run",
            return_value=subprocess.CompletedProcess(
                command, 1, stdout=b"", stderr=b"internal"
            ),
        ),
        pytest.raises(ValueError, match="^ocr_failed$"),
    ):
        scans.recognize(image, "en")
    with (
        patch.object(
            subprocess, "run", side_effect=subprocess.TimeoutExpired(command, 10)
        ),
        pytest.raises(ValueError, match="^parser_limit$"),
    ):
        scans.recognize(image, "en")


def test_missing_pack_preserves_publication_until_retry(
    operator: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(embeddings, "remote", fixtures.vectors)
    owner, org = organization(operator)
    doc = publish(owner, org, "Atlas", b"Old policy")
    path = org + "/documents/" + doc
    drain()
    owner.post(
        path + "/versions", json=file(encode(page("Incident P1"), "PNG"), "png")
    ).raise_for_status()
    image = Image.new("L", (200, 80), 0)

    def read(
        fmt: str, raw: originals.Original, policy: CaptureSettings, number: int
    ) -> ExtractedPage:
        return scans.read_frame(image, number, 1, policy)

    with patch.object(page_jobs, "parse_image", side_effect=read):
        with patch.object(scans, "recognize", side_effect=ValueError("ocr_missing")):
            drain()
        failed = owner.get(path).json()
        assert failed["latest"]["error"] == "ocr_missing" and failed["published"] == 1
        report = path + "/versions/2/pages"
        assert owner.get(report).json()["items"][0]["status"] == "failed"
        assert owner.get(path + "/passages").json()[0]["body"] == "Old policy"
        owner.post(path + "/retry?expected_latest=2").raise_for_status()
        with patch.object(
            scans, "recognize", return_value=[line("Incident P1 sous 15 minutes")]
        ):
            drain()
    assert owner.get(path).json()["published"] == 2
    (source,) = owner.get(path + "/passages").json()
    assert source["page"] == 1 and source["location"]["kind"] == "region"
    restored = owner.get(report).json()["items"][0]
    assert restored["status"] == "ocr" and restored["recognized_languages"] == ["fr+en"]
    assert owner.get(org + "/citations/" + source["id"]).json() == source


def test_rights_and_resume_after_language_change(
    operator: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(embeddings, "remote", fixtures.vectors)
    owner, org = organization(operator)
    foreign, outside = organization(operator, "Orion")
    admin = add(owner, org, "admin")
    member = add(owner, org)
    config = org + "/capture"
    auto = {"automatic_language": True, "languages": "fr+en"}
    original = owner.get(config).json()
    assert not original.get("automatic_language")
    assert owner.put(config, json={**auto, "languages": "fr"}).status_code == 422
    for client, status in [(admin, 403), (member, 403), (foreign, 404)]:
        assert client.put(config, json=auto).status_code == status
    owner.put(config, json=auto).raise_for_status()
    assert owner.get(config).json()["automatic_language"] is True
    assert foreign.get(outside + "/capture").json() == original
    doc = publish(owner, org, "Atlas", strips(), "tiff")
    path = org + "/documents/" + doc
    report = path + "/versions/1/pages"

    def read(
        fmt: str, raw: originals.Original, policy: CaptureSettings, number: int
    ) -> ExtractedPage:
        if number == 2 and policy.automatic_language:
            raise Problem("ocr_failed", 422)
        image = Image.new("L", (200, 80), 0 if number != 2 else 255)
        with patch.object(
            scans, "recognize", return_value=[line("Le délai est de 15 minutes")]
        ):
            return scans.read_frame(image, number, 3, policy)

    with patch.object(page_jobs, "parse_image", side_effect=read) as jobs:
        assert ingestion.process()
        first = owner.get(report).raise_for_status().json()["items"][0]
        assert first["languages"] == "fr+en" and first["automatic_language"]
        assert first["recognized_languages"] == ["fr"]
        assert member.get(report).status_code == 404
        assert owner.get(path).json()["latest"]["state"] == "failed"
        owner.put(config, json={"languages": "en"}).raise_for_status()
        owner.post(path + "/retry").raise_for_status()
        drain()
        assert [c.args[3] for c in jobs.call_args_list] == [1, 2, 1, 2, 3]
    results = owner.get(report).json()["items"]
    assert (
        results[0]["recognized_languages"] == ["en"]
        and not results[0]["automatic_language"]
    )
    assert results[1]["recognized_languages"] == [] and results[1]["languages"] is None
    assert owner.get(path).json()["published"] == 1
