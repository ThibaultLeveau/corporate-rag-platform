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
from tests.test_import_preview import key
from tests.test_imports import encoded, entry, request
from tests.test_knowledge import assign, drain, publish
from tests.test_maintenance import elapse
from tests.test_zip_binary import packed, prepare_archive, stage

REPORTS = ("/items", "/report.json", "/report.csv")


@pytest.fixture(autouse=True)
def deterministic(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(embeddings, "remote", fixtures.vectors)


def test_receipt_limits_survive_changes_and_replay(operator: TestClient) -> None:
    owner, org = organization(operator)
    policy = org + "/import-limits"
    first = {"file_mib": 1, "batch_mib": 17, "batch_files": 11}
    second = {"file_mib": 16, "batch_mib": 35, "batch_files": 23}
    final = {"file_mib": 4, "batch_mib": 18, "batch_files": 15}
    owner.put(policy, json={**first, "storage_mib": 9017}).raise_for_status()
    request_data = request({"A.txt": b"private", "B.pdf": b"x" * (1024**2 + 1)})
    manifest = owner.post(org + "/imports", json=request_data).raise_for_status().json()
    path = org + "/imports/" + manifest["id"]
    owner.put(policy, json=second).raise_for_status()
    addition = {"files": [entry("C.pdf", b"pdf")]}
    header = key()
    owner.post(path + "/items", json=addition, headers=header).raise_for_status()
    owner.put(policy, json=final).raise_for_status()
    upload = {"content": encoded(b"private")}
    owner.put(path + "/items/1", json=upload).raise_for_status()
    drain()
    owner.put(policy, json={"file_mib": 2}).raise_for_status()
    owner.post(org + "/imports", json=request_data).raise_for_status()
    owner.post(path + "/items", json=addition, headers=header).raise_for_status()
    owner.put(path + "/items/1", json=upload).raise_for_status()
    exported = owner.get(path + "/report.json").raise_for_status()
    assert "storage_mib" not in exported.text and "9017" not in exported.text
    a, b, c = exported.json()["items"]
    assert a["admission"] == {**first, "reader_mib": 8}
    assert a["submission"] == {**final, "reader_mib": 8}
    assert a["state"] == "ready" and a["version"] == 1
    assert b["admission"] == {**first, "reader_mib": 64}
    assert b["error"] == "file_limit" and b["state"] == "rejected"
    assert c["admission"] == {**second, "reader_mib": 64}
    assert b.get("submission") is c.get("submission") is None
    assert owner.get(path + "/items?offset=1&limit=1").json()["items"] == [b]
    data = owner.get(path + "/report.csv").raise_for_status()
    rows = list(csv.DictReader(StringIO(data.content.decode("utf-8-sig"))))
    assert "storage_mib" not in data.text and "9017" not in data.text
    for row, item in zip(rows, (a, b, c), strict=True):
        for when in ("admission", "submission"):
            for name in (*first, "reader_mib"):
                value = (item.get(when) or {}).get(name)
                assert row[when + "_" + name] == (str(value) if value else "")


def test_archive_receipts_use_the_expansion_and_submission_limits(
    operator: TestClient,
) -> None:
    owner, org = organization(operator)
    raw = packed({"Team/guide.txt": b"Atlas", "unreadable.xyz": b"unknown"})
    batch = prepare_archive(owner, org, raw)
    stage(owner, org, batch, raw)
    policy = org + "/import-limits"
    owner.put(policy, json={"file_mib": 14}).raise_for_status()
    owner.put(batch + "/expand").raise_for_status()
    owner.put(policy, json={"file_mib": 5}).raise_for_status()
    plan = {"decisions": [{"position": 1, "action": "publish"}]}
    proof = owner.post(batch + "/preview", json=plan).raise_for_status().json()
    body = {**plan, "confirmation": proof["confirmation"]}
    headers = key()
    owner.post(batch + "/commit", headers=headers, json=body).raise_for_status()
    owner.put(policy, json={"file_mib": 3}).raise_for_status()
    owner.post(batch + "/commit", headers=headers, json=body).raise_for_status()
    a, b = owner.get(batch + "/items").raise_for_status().json()["items"]
    assert (a["admission"]["file_mib"], a["submission"]["file_mib"]) == (14, 5)
    assert a["submission"]["reader_mib"] == 8
    assert b["admission"]["file_mib"] == 14 and b["admission"]["reader_mib"] is None
    assert b["error"] == "unsupported_format" and b.get("submission") is None


def test_direct_receipt_and_historic_missing_limits(operator: TestClient) -> None:
    owner, org = organization(operator)
    owner.put(
        org + "/import-limits", json={"file_mib": 32, "batch_mib": 1}
    ).raise_for_status()
    publish(owner, org, "Guide", b"Atlas")
    batch = owner.get(org + "/imports").raise_for_status().json()["items"][0]["id"]
    path = org + "/imports/" + batch + "/report.json"
    item = owner.get(path).raise_for_status().json()["items"][0]
    assert (
        item["admission"]
        == item["submission"]
        == {"file_mib": 32, "reader_mib": 8, "batch_mib": None, "batch_files": None}
    )
    # A previous release did not retain any of these values.
    with engine.begin() as conn:
        conn.execute(
            text(
                "UPDATE import_items SET admission=NULL,submission=NULL WHERE batch_id=:batch"
            ),
            {"batch": batch},
        )
    old = owner.get(path).raise_for_status().json()["items"][0]
    assert "admission" not in old and "submission" not in old
    assert old["path"] == item["path"]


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
