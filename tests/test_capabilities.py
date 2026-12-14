"""A contributor learns what can actually be read without uploading a file."""

import sys
from typing import get_args
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

import service
from service import extract, ingestion
from service.blocks import IMAGE_TYPES, FileType
from service.errors import Problem
from service.main import app
from tests.test_access import add, create, organization
from tests.test_formats import SAMPLES
from tests.test_knowledge import assign, file

PATH = "/ingestion/capabilities"


def test_missing_excel_reader_does_not_disable_other_formats(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delattr(service, "binary_excel", raising=False)
    monkeypatch.delitem(sys.modules, "service.binary_excel", raising=False)
    monkeypatch.setitem(sys.modules, "xlrd", None)
    with pytest.raises(ImportError):
        extract.parse("xls", SAMPLES["xls"])
    assert extract.parse("txt", SAMPLES["txt"])
    assert extract.parse("xlsx", SAMPLES["xlsx"])


def test_one_live_catalogue_for_files_and_parsers(operator: TestClient) -> None:
    owner, org = organization(operator)
    response = owner.get(org + PATH).raise_for_status()
    assert "no-store" in response.headers["cache-control"]
    live = response.json()
    groups = app.openapi()["paths"]["/api/v1/organizations/{org_id}" + PATH]["get"][
        "x-document-formats"
    ]
    assert [entry["rule"] for entry in live["formats"]] == groups
    extensions = [ext for group in groups for ext in group["extensions"]]
    assert len(extensions) == len(set(extensions))
    assert (
        set(extensions)
        == set(get_args(FileType))
        == SAMPLES.keys() | IMAGE_TYPES.keys()
    )
    assert set(extensions) == set(owner.get(org + "/imports").json()["formats"])
    for group in groups:
        for field in ("included", "excluded", "citation"):
            assert set(group[field]) == {"fr", "en"} and all(group[field].values())
        assert group["adapter"] and group["media_type"] and group["preview"]
    assert live["archives"] == ["zip", "tar", "tar.gz", "tgz", "gz", "7z"] and live[
        "native"
    ] == ["article"]
    rules = app.openapi()["paths"]["/api/v1/organizations/{org_id}" + PATH]["get"][
        "x-archive-formats"
    ]
    assert live["archive_rules"] == rules
    assert (
        [ext for rule in rules for ext in rule["extensions"]]
        == live["archives"]
        == owner.get(org + "/imports").json()["archives"]
    )
    for rule in rules:
        assert rule["max_ratio"] == (1 if rule["extensions"] == ["tar"] else 200)
        assert (
            rule["reader"]
            and rule["media_type"]
            and rule["preview"] == "entries"
            and not rule["supports_ocr"]
        )
        for field in ("included", "excluded", "citation"):
            assert set(rule[field]) == {"fr", "en"} and all(rule[field].values())
    assert live["refused"] == ["docm", "xlsm", "pptm"]
    assert live["max_characters"] == 160000 and live["max_passages"] == 1200
    assert "storage_mib" not in response.text and "provider" not in response.text


def test_effective_limits_roles_and_ocr(operator: TestClient) -> None:
    owner, org = organization(operator)
    other, second = organization(operator)
    person = add(owner, org)
    path = org + PATH
    assert person.get(path).status_code == 403
    assert other.get(path).status_code == 404
    team = create(
        owner, org, "teams", "API", create(owner, org, "branches", "Platform")
    )
    assign(owner, org, person, [team])
    owner.put(
        org + "/capture", json={"enabled": False, "languages": "en", "page_limit": 22}
    ).raise_for_status()
    owner.put(
        org + "/import-limits",
        json={"file_mib": 40, "batch_mib": 50, "batch_files": 20},
    ).raise_for_status()

    def select(client: TestClient, url: str, ext: str) -> dict[str, object]:
        value = client.get(url).raise_for_status().json()
        return next(
            dict(row) for row in value["formats"] if ext in row["rule"]["extensions"]
        )

    with patch("service.capabilities.languages", return_value={"fr", "en"}):
        data = person.get(path).json()
        assert data["limits"] == {"file_mib": 40, "batch_mib": 50, "batch_files": 20}
        assert data["archive_mib"] == 40
        assert data["ocr_languages"] == [] and data["ocr_page_limit"] == 22
        assert select(person, path, "png")["reason"] == "ocr_disabled"
        pdf = select(person, path, "pdf")
        assert pdf["available"] and not pdf["ocr"] and pdf["file_mib"] == 40
        assert pdf["direct_mib"] == 8 and select(person, path, "xlsx")["file_mib"] == 8
        for ext in ("pptx", "odp", "ppt", "key"):
            deck = select(person, path, ext)
            assert deck["available"] and not deck["ocr"] and deck["file_mib"] == 8
            assert select(other, second + PATH, ext)["ocr"]
        assert select(other, second + PATH, "png")["ocr"]
        assert other.get(second + PATH).json()["ocr_languages"] == ["fr", "en"]
        owner.put(
            org + "/capture", json={"enabled": True, "languages": "en"}
        ).raise_for_status()
        assert person.get(path).json()["ocr_languages"] == ["en"]
    with patch("service.capabilities.languages", return_value={"fr"}):
        assert select(person, path, "tif")["reason"] == "ocr_missing"
        assert not select(person, path, "tif")["available"]
    with patch(
        "service.capabilities.installed",
        side_effect=lambda name: name != "tree_sitter_typescript",
    ):
        assert select(person, path, "tsx")["reason"] == "dependency_missing"
        assert not select(person, path, "ts")["available"]
        assert select(person, path, "js")["available"]
    with patch("service.capabilities.installed", return_value=False):
        assert select(person, path, "xls")["reason"] == "dependency_missing"
    assign(owner, org, person, [])
    assert person.get(path).status_code == 403


@pytest.mark.parametrize("ext", ["docm", "xlsm", "pptm", "unknown"])
def test_refuse_without_reading_or_creating_versions(
    operator: TestClient, ext: str
) -> None:
    owner, org = organization(operator)
    reply = owner.post(
        org + "/documents", json={"title": "Atlas", **file(SAMPLES["xlsx"], ext)}
    )
    assert reply.status_code == 422
    assert reply.json() == {
        "code": "unsupported_format" if ext == "unknown" else "macros_refused"
    }
    assert owner.get(org + "/documents").json()["total"] == 0
    with pytest.raises(Problem, match="invalid_file"):
        ingestion.extract("txt", SAMPLES["xlsx"])
