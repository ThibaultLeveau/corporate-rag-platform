"""Reports use live authorization and never include extraction or duplicate hints."""

import csv
import hashlib
from io import StringIO
from urllib.parse import unquote

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from service import embeddings
from service.db import engine
from service.import_reports import ImportReport
from tests import fixtures
from tests.measure_imports import compare_exports
from tests.test_access import add, create, organization
from tests.test_imports import encoded, request
from tests.test_knowledge import assign, drain
from tests.test_maintenance import elapse

REPORTS = ("/items", "/report.json", "/report.csv")


@pytest.fixture(autouse=True)
def deterministic(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(embeddings, "remote", fixtures.vectors)


def test_export_and_filters(operator: TestClient) -> None:
    owner, org = organization(operator)
    raw = b"Confidential P1 : 15 minutes."
    names = [
        "=1+1.txt",
        "+1.txt",
        "-1.txt",
        "@SOMME.txt",
        "＝2+3.txt",
        'Équipe/guide","=1;=2.txt',
    ]
    payload = {name: raw for name in names}
    payload["Erroné.exe"] = b"Rejected"
    batch = (
        owner.post(org + "/imports", json=request(payload)).raise_for_status().json()
    )
    path = org + "/imports/" + batch["id"]
    page = (
        owner.get(path + "/items", params={"offset": 1, "limit": 2})
        .raise_for_status()
        .json()
    )
    assert (
        page["total"] == 7
        and len(page["items"]) == 2
        and page["outcome"] == "receiving"
    )
    assert page["items"][0]["path"] == names[1]
    assert owner.get(path + "/items?offset=90").json()["total"] == 7
    assert owner.get(path + "/items?limit=101").status_code == 422
    assert owner.get(path + "/items?view=wrong").status_code == 422
    item = (
        owner.put(path + "/items/1", json={"content": encoded(raw)})
        .raise_for_status()
        .json()
    )
    assert owner.get(path + "/items?view=processing").json()["total"] == 1
    drain()
    assert owner.post(path + "/cancel").is_success
    exported = owner.get(path + "/report.json").raise_for_status()
    assert exported.headers["Content-Disposition"].endswith(".json")
    report = exported.json()
    assert report == owner.get(path + "/items").json()
    assert report["outcome"] == "with_errors"
    assert report["total"] == 7 and report["size"] == len(raw) * 6 + 8
    first = report["items"][0]
    assert (
        first["elapsed_ms"] >= 0 and first["version"] == 1 and first["state"] == "ready"
    )
    assert owner.get(path + "/items?view=ready").json()["outcome"] == "published"
    assert owner.get(path + "/items?view=skipped").json()["total"] == 5
    assert owner.get(path + "/items?view=review").json()["outcome"] == "empty"
    data = owner.get(path + "/report.csv").raise_for_status()
    assert data.headers["Content-Type"].startswith("text/csv")
    assert data.headers["Content-Disposition"].endswith(".csv")
    for result in (data, exported):
        assert result.headers["Cache-Control"] == "private, no-store"
        for hidden in [
            "Confidential",
            "sha256",
            hashlib.sha256(raw).hexdigest(),
            "related_path",
            item["document_id"],
            "existing_",
            "lease",
            "token",
        ]:
            assert hidden not in result.text
    rows = list(csv.DictReader(StringIO(data.content.decode("utf-8-sig"))))
    assert len(rows) == 7
    for name, row in zip(payload, rows, strict=True):
        assert row["path"].startswith("./") and unquote(row["path"][2:]) == name
        assert not any(
            v.startswith(("=", "+", "-", "@", "＝", "＠", "＋", "－"))
            for v in row.values()
        )
    for suffix in REPORTS:
        errors = owner.get(path + suffix + "?view=attention").raise_for_status()
        assert "Erroné.exe" in errors.text and "unsupported_format" in errors.text
        assert "+1.txt" not in errors.text
    assert owner.delete(path).is_success
    for suffix in REPORTS:
        assert owner.get(path + suffix).status_code == 404


def test_reports_recheck_each_version_and_issuer(operator: TestClient) -> None:
    owner, org = organization(operator)
    other, foreign = organization(operator)
    author = add(owner, org)
    root = create(owner, org, "branches", "Platform")
    api = create(owner, org, "teams", "API", root)
    peer = create(owner, org, "teams", "Reports", root)
    assign(owner, org, owner, [api, peer], role="owner")
    assign(owner, org, author, [api])
    files = {
        "Transferred.txt": b"Transfer",
        "Deleted.txt": b"Delete",
        "Expired.txt": b"Expire",
        "Still here.txt": b"Available",
    }
    ident = (
        author.post(org + "/imports", json=request(files, team_id=api))
        .raise_for_status()
        .json()["id"]
    )
    batch = org + "/imports/" + ident
    ids = [
        author.put(batch + "/items/" + str(i), json={"content": encoded(content)})
        .raise_for_status()
        .json()["document_id"]
        for i, content in enumerate(files.values(), 1)
    ]
    drain()
    for suffix in REPORTS:
        assert owner.get(batch + suffix).status_code == 404
        assert other.get(foreign + "/imports/" + ident + suffix).status_code == 404
        assert author.get(batch + suffix).is_success
    # Compare both exports at rest, then after a change of audience,
    # deletion and expiry. A stale report must fail the same check.
    before = ImportReport.model_validate(
        author.get(batch + "/report.json").raise_for_status().json()
    )
    previous = author.get(batch + "/report.csv").raise_for_status().content
    compare_exports(before, previous)
    move = {
        "source": {"document_ids": [ids[0]]},
        "destination": {"team_id": peer, "folder_id": None},
    }
    url = org + "/library/moves"
    preview = owner.post(url + "/preview", json=move).raise_for_status().json()
    assert owner.post(
        url, json={**move, "confirmation": preview["confirmation"]}
    ).is_success
    assert owner.delete(org + "/documents/" + ids[1]).is_success
    elapse(ids[2])
    for suffix in REPORTS:
        response = author.get(batch + suffix).raise_for_status()
        assert "Still here.txt" in response.text and not any(
            name in response.text for name in list(files)[:3]
        )
    report = author.get(batch + "/report.json").json()
    assert (
        report["total"] == 1
        and report["size"] == 9
        and report["outcome"] == "published"
    )
    current = ImportReport.model_validate(report)
    compare_exports(
        current, author.get(batch + "/report.csv").raise_for_status().content
    )
    with pytest.raises(AssertionError):
        compare_exports(current, previous)
    assign(owner, org, author, [])
    for suffix in REPORTS:
        denied = author.get(batch + suffix)
        assert denied.status_code == 404 and denied.json() == {"code": "not_found"}


def test_export_rate_and_unexpected_failure_are_bounded(operator: TestClient) -> None:
    owner, org = organization(operator)
    batch = (
        owner.post(
            org + "/imports", json=request({"A%20;É.txt": b"Alpha", "B.exe": b"Beta"})
        )
        .raise_for_status()
        .json()
    )
    path = org + "/imports/" + batch["id"]
    with engine.begin() as conn:
        conn.execute(
            text("""UPDATE import_items SET error='=untrusted parser detail'
                   WHERE batch_id=:batch AND position=2"""),
            {"batch": batch["id"]},
        )
    for i in range(30):
        result = owner.get(
            path + ("/report.csv" if i % 2 else "/report.json")
        ).raise_for_status()
        assert "unavailable" in result.text and "untrusted" not in result.text
        if i % 2:
            assert "./A%2520%3BÉ.txt" in result.text
    assert owner.get(path + "/report.json").status_code == 429
    assert owner.get(path + "/report.csv").status_code == 429
    assert owner.get(path + "/items").json()["total"] == 2
    assert owner.delete(path).is_success
