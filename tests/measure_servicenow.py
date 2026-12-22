"""Measure the real importer against an isolated, paged HTTP Knowledge simulator."""

import json
from collections.abc import Iterator
from statistics import median, quantiles
from time import monotonic
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session

from service import embeddings, identity, retrieval
from service.db import engine
from service.schemas import Search
from service.servicenow import worker
from service.servicenow.transport import KNOWLEDGE, ROOT, Row
from service.visibility import visibility
from tests import fixtures
from tests.servicenow_simulator import FILE, KB, QUESTION, Simulator, serve
from tests.test_access import organization
from tests.test_knowledge import drain, publish
from tests.test_servicenow import Pilot

SIZE = 10_000


def percentiles(values: list[float]) -> dict[str, float]:
    return {
        "p50_ms": round(median(values) * 1000, 2),
        "p95_ms": round(quantiles(values, n=100, method="inclusive")[94] * 1000, 2),
    }


@pytest.fixture
def sn(monkeypatch: pytest.MonkeyPatch) -> Iterator[Simulator]:
    monkeypatch.setattr(embeddings, "remote", fixtures.vectors)
    with serve(monkeypatch) as simulator:
        yield simulator


def test_inventory(
    operator: TestClient, sn: Simulator, monkeypatch: pytest.MonkeyPatch
) -> None:
    pilot = Pilot(operator, files=True)
    other, route = organization(operator)
    publish(other, route, "VPN 809", b"VPN erreur 809. Other tenant only.")
    drain()
    other_org = UUID(route.split("/")[-1])

    def search(client: TestClient, org: UUID) -> float:
        start = monotonic()
        with Session(engine) as db:
            actor = identity.identify(db, client.cookies["corporate"])
            hits = retrieval.search(
                db, visibility(db, org, actor), Search(question=QUESTION)
            )
            if org == other_org:
                assert len(hits) == 1 and "Other tenant" in hits[0].body
            else:
                assert any(p.servicenow for p in hits) and all(
                    "Other tenant" not in p.body for p in hits
                )
        return monotonic() - start

    baseline = [search(other, other_org) for _ in range(40)]
    original = sn.handle
    count = 0

    def record(number: int) -> Row:
        return {
            **sn.record,
            "number": f"KB{number:07d}",
            "language": "fr" if number % 2 else "en",
            "sys_id": f"{number:032x}",
            "family": f"{number:032x}",
        }

    def handle(path: str, token: str, body: bytes) -> tuple[int, object]:
        nonlocal count
        if path == ROOT + "/inventory":
            start = int(json.loads(body)["cursor"] or "0", 16)
            end = min(start + 8, SIZE)
            _, response = original(path, token, body)
            assert isinstance(response, dict)
            response["result"].update(
                items=[record(i) for i in range(start + 1, end + 1)],
                complete=end == SIZE,
                cursor=None if end == SIZE else f"{end:032x}",
            )
            count += 1
            return 200, response
        if path.startswith(KNOWLEDGE) and not path.startswith(KNOWLEDGE + KB):
            key = path.removeprefix(KNOWLEDGE).split("/")[0]
            number = int(key, 16)
            if path.endswith("/attachments/" + FILE):
                return original(KNOWLEDGE + KB + "/attachments/" + FILE, token, body)
            _, response = original(KNOWLEDGE + KB, token, body)
            assert isinstance(response, dict)
            item = response["result"]
            source = record(number)
            item.update(
                number=source["number"], sys_id=key, language=source["language"]
            )
            if number % 10:
                item["attachments"] = []
            return 200, response
        return original(path, token, body)

    monkeypatch.setattr(sn, "handle", handle)
    tenant_latencies = []
    calls = len(sn.calls)
    start = monotonic()
    for page in range(SIZE // 8):
        with engine.begin() as conn:
            conn.execute(
                text("UPDATE sn_connections SET next_sync=now() WHERE id=:id"),
                {"id": pilot.id},
            )
        assert worker.process("sync") and count == page + 1
        if page % 25 == 0:
            tenant_latencies.append(search(other, other_org))
        if page % 250 == 249:
            print("pages", count, "elapsed", round(monotonic() - start, 1), flush=True)
    elapsed = monotonic() - start
    volume = len(sn.calls) - calls
    with engine.begin() as conn:
        assert (
            conn.scalar(
                text("""SELECT count(*) FROM documents WHERE sn_connection=:id
                        AND sn_generation>0"""),
                {"id": pilot.id},
            )
            == SIZE + SIZE // 10
        )
    # The 10k run measures ingestion through the durable queue, not OCR or inference.
    # Return to a small published selection for online reader-proof latency.
    monkeypatch.setattr(sn, "handle", original)
    pilot.action("purge", confirm=str(pilot.id))
    pilot = Pilot(operator, files=True)
    calls = len(sn.calls)
    live = [search(pilot.owner, pilot.tenant) for _ in range(40)]
    per_query = (len(sn.calls) - calls) / len(live)
    sn.minutes = 5
    start = monotonic()
    assert not pilot.search(pilot.reader)
    hidden = monotonic() - start
    sn.record["revision"] = "2.0"
    pilot.sync()
    assert any("5 minutes" in p["body"] for p in pilot.search(pilot.reader))
    print(
        json.dumps(
            {
                "articles": SIZE,
                "pdfs": SIZE // 10,
                "pages": count,
                "inventory_seconds": round(elapsed, 2),
                "articles_per_second": round(SIZE / elapsed, 2),
                "inventory_calls": volume,
                "other_before": percentiles(baseline),
                "other_during": percentiles(tenant_latencies),
                "live": percentiles(live),
                "calls_per_query": per_query,
                "change_hidden_ms": round(1000 * hidden, 2),
                "manual_change_visible_ms": round(1000 * (monotonic() - start), 2),
            }
        )
    )
    pilot.action("purge", confirm=str(pilot.id))


def test_scanned_attachment(
    operator: TestClient, sn: Simulator, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Parse only the simulated attachment in the actual isolated OCR worker image."""
    import os
    import subprocess
    from io import BytesIO

    from pypdf import PdfReader, PdfWriter

    from service import originals, page_jobs
    from service.blocks import CaptureSettings, ExtractedPage
    from tests.ocr_checks import encode, page

    image = os.environ["SN_OCR_IMAGE"]
    pilot = Pilot(operator, files=True)
    original = page_jobs.parse_page

    def parse(
        raw: originals.Original, policy: CaptureSettings, number: int, used: int
    ) -> ExtractedPage:
        data = (
            raw
            if isinstance(raw, bytes)
            else originals.read(raw.path, raw.size, raw.digest)
        )
        if data != sn.file:
            return original(raw, policy, number, used)
        program = """import sys
from service.page_jobs import parse_page
from service.blocks import CaptureSettings
page=parse_page(sys.stdin.buffer.read(),CaptureSettings.model_validate_json(sys.argv[1]),int(sys.argv[2]),int(sys.argv[3]))
print(page.model_dump_json())"""
        result = subprocess.run(
            [
                "docker",
                "run",
                "--rm",
                "-i",
                "--network",
                "none",
                image,
                "python",
                "-c",
                program,
                policy.model_dump_json(),
                str(number),
                str(used),
            ],
            input=data,
            capture_output=True,
            timeout=60,
            check=True,
        )
        return ExtractedPage.model_validate_json(result.stdout)

    def scanned(value: str) -> bytes:
        writer = PdfWriter()
        for content in ["Documentation Atlas", "VPN 809 " + value]:
            writer.add_page(PdfReader(BytesIO(encode(page(content), "PDF"))).pages[0])
        stream = BytesIO()
        writer.write(stream)
        return stream.getvalue()

    monkeypatch.setattr(page_jobs, "parse_page", parse)
    for code in ("ORANGE", "INDIGO"):
        sn.file = scanned(code)
        pilot.sync()
        visible = [hit for hit in pilot.search(pilot.owner) if code in hit["body"]]
        assert visible and visible[0]["page"] == 2
        assert not any(code in hit["body"] for hit in pilot.search(pilot.reader))
        citation = pilot.org + "/citations/" + visible[0]["id"]
        assert pilot.owner.get(citation).status_code == 200
        assert pilot.reader.get(citation).status_code == 404
        sn.file = b""
        assert pilot.owner.get(citation).status_code == 404
    pilot.action("sync")
    assert worker.process("sync") and pilot.row()["sync_error"] == "sn_incomplete"
    report = pilot.action("simulate")
    assert report["missing"] == 1 and report["confirmation"]
    pilot.action("purge_missing", confirm=report["confirmation"])
    assert pilot.item["documents"] == 1
    assert not any("INDIGO" in hit["body"] for hit in pilot.search(pilot.owner))
    pilot.action("purge", confirm=str(pilot.id))
