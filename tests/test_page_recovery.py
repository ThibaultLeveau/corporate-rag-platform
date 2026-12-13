"""Check PDF interruption, isolation, partial documents and the reader boundary."""

from io import BytesIO
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from pypdf import PdfReader, PdfWriter
from sqlalchemy import text

from service import embeddings, ingestion, originals, page_jobs
from service.blocks import CaptureSettings, ExtractedPage
from service.db import engine
from service.errors import Problem
from tests import fixtures
from tests.corpus import pdf
from tests.ocr_checks import mixed_pdf
from tests.test_access import add, create, organization
from tests.test_checkpoints import expire
from tests.test_knowledge import assign, drain, file, publish


@pytest.fixture(autouse=True)
def deterministic(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(embeddings, "remote", fixtures.vectors)


def document() -> bytes:
    reader = PdfReader(BytesIO(pdf()))
    writer = PdfWriter()
    writer.add_page(reader.pages[0])
    writer.add_blank_page(595, 842)
    writer.add_page(reader.pages[1])
    buffer = BytesIO()
    writer.write(buffer)
    return buffer.getvalue()


def retained(doc: str) -> int:
    with engine.connect() as conn:
        return int(
            conn.scalar(
                text(
                    "SELECT count(*) FROM extraction_pages WHERE document_id=:doc AND payload IS NOT NULL"
                ),
                {"doc": doc},
            )
            or 0
        )


def test_pdf_resumes_only_incomplete_pages_and_preserves_old_publication(
    operator: TestClient,
) -> None:
    owner, org = organization(operator)
    reader = add(owner, org)
    doc = publish(owner, org, "Atlas", b"Old policy")
    url = org + "/documents/" + doc
    drain()
    owner.post(url + "/versions", json=file(document(), "pdf")).raise_for_status()
    path = url + "/versions/2/pages"
    assert owner.get(url + "/versions/1/pages").status_code == 404
    assert owner.get(path).json()["total"] is None
    assert reader.get(path).status_code == 404
    parse = page_jobs.parse_page
    visited = []

    def interrupt(
        raw: originals.Original, policy: CaptureSettings, number: int, used: int
    ) -> ExtractedPage:
        visited.append(number)
        with engine.connect() as conn:
            assert not conn.scalar(
                text(
                    "SELECT 1 FROM pg_stat_activity WHERE datname=current_database() AND state='idle in transaction'"
                )
            )
        if len(visited) == 3:
            raise TimeoutError
        return parse(raw, policy, number, used)

    with patch.object(page_jobs, "parse_page", side_effect=interrupt):
        assert ingestion.process()
    assert visited == [1, 2, 3]
    assert retained(doc) == 2
    assert reader.get(url + "/passages").json()[0]["body"] == "Old policy"
    partial = owner.get(path).json()
    assert partial["total"] == 3 and partial["processed"] == 2
    assert [item["status"] for item in partial["items"]] == ["native", "blank"]
    assert owner.get(path + "?limit=1&offset=1").json()["items"][0]["number"] == 2
    expire(doc)
    with patch.object(page_jobs, "parse_page", wraps=parse) as fresh:
        drain()
        assert fresh.call_count == 1 and fresh.call_args.args[2] == 3
    page = owner.get(path).json()
    assert page["processed"] == page["total"] == 3
    assert [item["reused"] for item in page["items"]] == [True, True, False]
    assert all(
        item["elapsed_ms"] >= 0 and item["confidence_min"] is None
        for item in page["items"]
    )
    assert retained(doc) == 0
    assert "15 minutes" not in owner.get(path).text
    assert reader.get(path).status_code == 404
    assert reader.get(url).json()["published"] == 2
    assert [r["page"] for r in reader.get(url + "/passages").json()] == [1, 3]
    owner.delete(url).raise_for_status()
    assert owner.get(path).status_code == 404


def test_disabled_ocr_never_mistakes_a_required_scan_for_a_blank_page(
    operator: TestClient,
) -> None:
    owner, org = organization(operator)
    owner.put(org + "/capture", json={"enabled": False}).raise_for_status()
    doc = publish(owner, org, "Handbook", mixed_pdf(), "pdf")
    url = org + "/documents/" + doc
    with patch.object(embeddings, "encode") as outbound:
        drain()
        outbound.assert_not_called()
    report = owner.get(url + "/versions/1/pages").json()
    assert report["attention"] == 2 and all(
        r["status"] == "disabled" for r in report["items"]
    )
    assert owner.get(url).json()["latest"]["error"] == "ocr_disabled"
    assert not owner.get(url).json()["published"]


@pytest.mark.parametrize("event", ["delete", "revoke", "lease", "reindex"])
def test_access_and_claim_rechecked_between_pages(
    operator: TestClient, event: str
) -> None:
    owner, org = organization(operator)
    team = create(
        owner, org, "teams", "API", create(owner, org, "branches", "Platform")
    )
    writer = add(owner, org)
    assign(owner, org, writer, [team])
    doc = publish(writer, org, "Atlas", document(), "pdf", team_id=team)
    path = org + "/documents/" + doc
    real = page_jobs.parse_page
    changes = []

    def on_page(
        raw: originals.Original, policy: CaptureSettings, number: int, used: int
    ) -> ExtractedPage:
        result = real(raw, policy, number, used)
        changes.append(number)
        if number == 2:
            if event == "delete":
                writer.delete(path).raise_for_status()
            elif event == "revoke":
                assign(owner, org, writer, [])
            elif event == "lease":
                expire(doc)
            else:
                response = owner.put(
                    org + "/embeddings",
                    json={"provider": None, "model": None, "reindex": True},
                )
                assert (
                    response.status_code == 409
                    and response.json()["code"] == "index_busy"
                )
        return result

    with patch.object(page_jobs, "parse_page", side_effect=on_page):
        assert ingestion.process()
    if event == "reindex":
        assert changes == [1, 2, 3] and writer.get(path).json()["published"] == 1
    else:
        assert changes == [1, 2]
        with engine.connect() as conn:
            assert not conn.scalar(
                text("SELECT 1 FROM passages WHERE document_id=:doc"), {"doc": doc}
            )
        if event == "lease":
            assert retained(doc) == 1
            drain()
            assert writer.get(path).json()["published"] == 1
        else:
            assert writer.get(path + "/versions/1/pages").status_code == 404
            assert not retained(doc)


def test_corrupt_page_stops_before_embedding(operator: TestClient) -> None:
    owner, org = organization(operator)
    doc = publish(owner, org, "Atlas", document(), "pdf")
    real = page_jobs.parse_page

    def crash(
        raw: originals.Original, policy: CaptureSettings, number: int, used: int
    ) -> ExtractedPage:
        if number == 2:
            raise Problem("embedding_missing", 503)
        return real(raw, policy, number, used)

    with patch.object(page_jobs, "parse_page", side_effect=crash):
        assert ingestion.process()
    with engine.begin() as conn:
        conn.execute(
            text(
                "UPDATE extraction_pages SET payload=set_byte(payload,0,0) WHERE document_id=:doc"
            ),
            {"doc": doc},
        )
    url = org + "/documents/" + doc
    owner.post(url + "/retry").raise_for_status()
    with patch.object(embeddings, "encode") as outbound:
        drain()
        outbound.assert_not_called()
    assert owner.get(url).json()["latest"]["error"] == "integrity_failed"
    assert not retained(doc)


def test_long_job_yields_between_pages_without_burning_a_retry(
    operator: TestClient,
) -> None:
    owner, org = organization(operator)
    doc = publish(owner, org, "Atlas", document(), "pdf")
    path = org + "/documents/" + doc
    real = page_jobs.parse_page
    waiting: list[str] = []

    def queue(
        raw: originals.Original, policy: CaptureSettings, number: int, used: int
    ) -> ExtractedPage:
        waiting.append(publish(owner, org, "Small", b"Minutes"))
        return real(raw, policy, number, used)

    with patch.object(page_jobs, "PAGES_PER_TURN", 1):
        with patch.object(page_jobs, "parse_page", side_effect=queue):
            assert ingestion.process()
        assert len(waiting) == retained(doc) == 1
        assert owner.get(path).json()["latest"]["state"] == "pending"
        assert ingestion.process()
        assert owner.get(org + "/documents/" + waiting[0]).json()["published"] == 1
        assert ingestion.process()
        assert retained(doc) == 2
        drain()
    assert owner.get(path).json()["published"] == 1
    assert owner.get(path + "/versions/1/diagnostic").json()["runs"] == 3
    with engine.connect() as conn:
        assert (
            conn.scalar(
                text("SELECT attempts FROM versions WHERE document_id=:doc"),
                {"doc": doc},
            )
            == 1
        )


@pytest.mark.parametrize("event", ["expiry", "policy"])
def test_expired_or_changed_profile_requires_fresh_read(
    operator: TestClient, event: str
) -> None:
    owner, org = organization(operator)
    doc = publish(owner, org, "Atlas", document(), "pdf")
    path = org + "/documents/" + doc
    real = page_jobs.parse_page

    def fail(
        raw: originals.Original, policy: CaptureSettings, number: int, used: int
    ) -> ExtractedPage:
        if number == 2:
            raise Problem("embedding_missing", 503)
        return real(raw, policy, number, used)

    with patch.object(page_jobs, "parse_page", side_effect=fail):
        assert ingestion.process()
    assert retained(doc) == 1
    if event == "expiry":
        with engine.begin() as conn:
            conn.execute(
                text(
                    "UPDATE extraction_pages SET created=now()-interval '25 hours' WHERE document_id=:doc"
                ),
                {"doc": doc},
            )
        ingestion.purge()
        assert retained(doc) == 0
    else:
        owner.put(org + "/capture", json={"languages": "fr"}).raise_for_status()
    owner.post(path + "/retry").raise_for_status()
    with patch.object(page_jobs, "parse_page", wraps=real) as fresh:
        drain()
        assert fresh.call_count == 3
    assert owner.get(path).json()["published"] == 1
    assert not any(
        row["reused"] for row in owner.get(path + "/versions/1/pages").json()["items"]
    )


def test_report_rechecks_expiry_before_returning_totals(operator: TestClient) -> None:
    from uuid import UUID

    from sqlalchemy.orm import Session

    from service import diagnostics
    from service.visibility import Visibility

    owner, org = organization(operator)
    doc = publish(owner, org, "Atlas", document(), "pdf")
    drain()
    url = org + "/documents/" + doc + "/versions/1/pages"
    assert owner.get(url).json()["processed"] == 3
    examine = diagnostics.diagnose

    def expires(
        db: Session, rights: Visibility, identifier: UUID, version: int
    ) -> diagnostics.Diagnostic:
        result = examine(db, rights, identifier, version)
        db.execute(
            text(
                "UPDATE documents SET expires_at=clock_timestamp(),review_at=NULL WHERE id=:doc"
            ),
            {"doc": doc},
        )
        return result

    with patch.object(diagnostics, "diagnose", side_effect=expires):
        denied = owner.get(url)
        assert denied.status_code == 404 and "processed" not in denied.text


def test_blank_pdf_is_unpublishable(operator: TestClient) -> None:
    owner, org = organization(operator)
    doc = publish(owner, org, "Empty", pdf(None), "pdf")
    path = org + "/documents/" + doc
    drain()
    assert owner.get(path).json()["latest"]["error"] == "no_text"
    assert [
        r["status"] for r in owner.get(path + "/versions/1/pages").json()["items"]
    ] == ["blank", "blank"]
    assert retained(doc) == 0
    other, workplace = organization(operator)
    assert (
        other.get(path.replace(org, workplace) + "/versions/1/pages").status_code == 404
    )
