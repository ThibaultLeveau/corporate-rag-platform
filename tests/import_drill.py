"""Interrupt a real disposable worker between OCR and the publication commit."""

import csv
import hashlib
import os
import re
import subprocess
import sys
import time
from collections.abc import Callable
from io import BytesIO, StringIO
from uuid import UUID, uuid4

import httpx2
from PIL import Image
from sqlalchemy import text

from service import schemas as s
from service.db import engine
from service.import_preview import ImportPreview
from service.import_reports import ImportReport
from service.manifest import BatchDetails
from service.uploads import UploadStatus
from tests.corpus import scan
from tests.measure_imports import MIB, send
from tests.publications import book
from tests.recovery import sign_in
from tests.test_imports import request


def corpus() -> dict[str, bytes]:
    large = BytesIO()
    with Image.open(BytesIO(scan())) as image:
        image.convert("RGB").save(large, "PNG", compress_level=0)
    assert MIB < large.tell() < 2 * MIB
    return {
        "Support/Équipe/Scan.png": large.getvalue(),
        "Support/Équipe/Rappel.txt": b"Engineering desk 101",
        "Support/Ventes/Rappel.txt": b"Sales desk 202",
        "Support/Équipe/Double.txt": b"Engineering desk 101",
        "Support/Protégé.epub": book(encrypted=True),
        "Support/Abîmé.pdf": b"%PDF-Broken",
        "Support/Reprise.txt": b"Service desk 303",
    }


def upload(client: httpx2.Client, org: str, files: dict[str, bytes]) -> str:
    batch = BatchDetails.model_validate(
        client.post(org + "/imports", json=request(files)).raise_for_status().json()
    )
    path = f"{org}/imports/{batch.id}"
    for item in batch.items:
        data = files[item.path]
        slot = UploadStatus.model_validate(
            client.put(f"{path}/items/{item.position}/upload").raise_for_status().json()
        )
        url = f"{org}/uploads/{slot.id}"
        send(client, url, 1, data[:MIB])
        if item.position == 1:
            client.delete("session").raise_for_status()
            assert client.get(url).status_code == 401
            assert sign_in(client, "camille", group="drill.") == org
            resumed = UploadStatus.model_validate(
                client.get(url).raise_for_status().json()
            )
            assert resumed.received_bytes == MIB and resumed.missing == [2]
            send(client, url, 2, data[MIB:])
        checked = UploadStatus.model_validate(
            client.put(url + "/complete").raise_for_status().json()
        )
        assert checked.verified and checked.received_bytes == len(data)
    return path


def verify_worker(worker: str, project: str) -> None:
    if not re.fullmatch(r"rag-(?:tmp-)?check-\d+", project) or not re.fullmatch(
        "[0-9a-f]{12,64}", worker
    ):
        raise ValueError("Expected a disposable Compose worker")
    labels = subprocess.check_output(
        [
            "docker",
            "inspect",
            "--type",
            "container",
            "--format",
            '{{index .Config.Labels "com.docker.compose.project"}} {{index .Config.Labels "com.docker.compose.service"}} {{.HostConfig.RestartPolicy.Name}}',
            worker,
        ],
        text=True,
        timeout=8,
    )
    if labels.strip() != project + " worker no":
        raise ValueError("Not the disposable test worker")


def submit(
    client: httpx2.Client, path: str, positions: list[int]
) -> tuple[BatchDetails, Callable[[], BatchDetails]]:
    choices = [
        {"position": p, "action": "skip" if p == 4 else "publish"} for p in positions
    ]
    plan = ImportPreview.model_validate(
        client.post(path + "/preview", json={"decisions": choices})
        .raise_for_status()
        .json()
    )
    if 4 in positions:
        assert plan.duplicates == 1 and plan.skipped == 1
    body = {"decisions": choices, "confirmation": str(plan.confirmation)}
    headers = {"Idempotency-Key": str(uuid4())}

    def commit() -> BatchDetails:
        result = client.post(path + "/commit", json=body, headers=headers)
        assert result.status_code == 202
        return BatchDetails.model_validate(result.json())

    return commit(), commit


def interrupt(client: httpx2.Client, path: str, worker: str) -> UUID:
    # Hold the first INSERT, after the real OCR and embedding calls. The
    # barrier avoids guessing when a slow CI runner reaches this point.
    with engine.begin() as conn:
        conn.execute(text("LOCK TABLE passages IN SHARE MODE"))
        batch, replay = submit(client, path, [1])
        doc = batch.items[0].document_id
        assert doc is not None
        deadline = time.monotonic() + 40
        while not conn.scalar(
            text("""SELECT EXISTS(
            SELECT FROM versions WHERE document_id=:doc AND number=1
            AND phase='publication' AND state='indexing' AND runs=1
            AND EXISTS (SELECT FROM pg_locks WHERE relation='passages'::regclass
                AND mode='RowExclusiveLock' AND NOT granted))"""),
            {"doc": doc},
        ):
            if time.monotonic() >= deadline:
                raise TimeoutError("Worker never reached the publication barrier")
            time.sleep(0.05)
        subprocess.run(
            ["docker", "kill", "--signal", "KILL", worker],
            check=True,
            timeout=8,
            stdout=subprocess.DEVNULL,
        )
    with engine.begin() as conn:
        assert (
            conn.scalar(
                text("SELECT count(*) FROM passages WHERE document_id=:doc"),
                {"doc": doc},
            )
            == 0
        )
        # Advance only the lost lease instead of sleeping for three minutes.
        assert (
            conn.scalar(
                text("""UPDATE versions SET available=clock_timestamp()
            WHERE document_id=:doc AND number=1 AND runs=1 AND state='indexing'
            AND lease IS NOT NULL AND available>clock_timestamp() RETURNING number"""),
                {"doc": doc},
            )
            == 1
        )
    client.delete("session").raise_for_status()
    assert sign_in(client, "camille", group="drill.") == path.split("/imports/")[0]
    retry = replay()
    assert retry.processing == 1 and retry.items[0].document_id == doc
    return doc


def finish(client: httpx2.Client, path: str) -> BatchDetails:
    deadline = time.monotonic() + 50
    while time.monotonic() < deadline:
        batch = BatchDetails.model_validate(client.get(path).raise_for_status().json())
        if not batch.processing:
            return batch
        time.sleep(0.25)
    raise TimeoutError("Worker did not resume")


def verify(
    client: httpx2.Client, org: str, path: str, files: dict[str, bytes], scan_id: UUID
) -> None:
    finished = finish(client, path)
    assert [i.path for i in finished.items] == list(files)
    assert (
        finished.ready,
        finished.skipped,
        finished.failed,
        finished.review,
        finished.remaining,
    ) == (3, 1, 2, 0, 1)
    assert [i.error for i in finished.items[4:6]] == ["encrypted", "invalid_file"]
    diagnostic = (
        client.get(f"{org}/documents/{scan_id}/versions/1/diagnostic")
        .raise_for_status()
        .json()
    )
    assert (
        diagnostic["runs"] == 2
        and diagnostic["extraction_reused"]
        and not diagnostic["extraction_saved"]
        and diagnostic["embedding"]["resumed"] > 0
        and not diagnostic["embedding"]["completed"]
        and not diagnostic["embedding"]["saved"]
    )
    for pos in (5, 6):
        assert (
            client.put(f"{path}/items/{pos}", json={"action": "retry"}).status_code
            == 409
        )
    submit(client, path, [7])
    final = finish(client, path)
    assert final.ready == 4 and final.failed == 2 and final.skipped == 1
    report = ImportReport.model_validate(
        client.get(path + "/report.json").raise_for_status().json()
    )
    rows = list(
        csv.DictReader(
            StringIO(
                client.get(path + "/report.csv")
                .raise_for_status()
                .content.decode("utf-8-sig")
            )
        )
    )
    assert report.outcome == "with_errors" and report.total == len(rows) == 7
    for row, item, result in zip(rows, final.items, report.items, strict=True):
        assert row["path"] == "./" + item.path == "./" + result.path
        assert row["state"] == item.state == result.state
        assert row["error"] == (result.error or "") == (item.error or "")
        assert row["retryable"] == str(result.retryable).lower() == "false"
        if item.state == "skipped":
            assert not item.document_id
            continue
        assert item.version == 1 and item.document_id
        doc = f"{org}/documents/{item.document_id}"
        assert len(client.get(doc + "/versions").raise_for_status().json()) == 1
        passages = [
            s.Passage.model_validate(p)
            for p in client.get(doc + "/passages").raise_for_status().json()
        ]
        if item.state == "failed":
            assert not passages
            continue
        assert len({p.position for p in passages}) == len(passages) > 0
        assert len({p.body for p in passages}) == len(passages)
        assert all(
            p.document_id == item.document_id and p.version == 1 for p in passages
        )
        if item.document_id == scan_id:
            assert any(
                "15 minutes" in p.body and p.page == 1 and p.location for p in passages
            )
            assert result.pages_with_text == 1
        else:
            assert [p.body for p in passages] == [files[item.path].decode()]
        content = (
            client.get(doc + "/versions/1/file?original=true")
            .raise_for_status()
            .content
        )
        assert hashlib.sha256(content).hexdigest() == item.sha256
    assert client.get(org + "/documents").raise_for_status().json()["total"] == 6


def drill(worker: str, project: str) -> None:
    port = {"55483": "18417", "55484": "18521"}.get(os.environ["DB_PORT"])
    base = os.environ["BASE_URL"]
    if (
        not port
        or base != "http://127.0.0.1:" + port
        or os.environ["DB_HOST"] != "127.0.0.1"
    ):
        raise ValueError("Expected an isolated stack")
    verify_worker(worker, project)
    files = corpus()
    with httpx2.Client(
        base_url=base + "/api/v1/", timeout=15, trust_env=False
    ) as client:
        org = sign_in(client, "camille", group="drill.")
        client.put(
            org + "/capture", json={"languages": "fr", "threshold": 60}
        ).raise_for_status()
        path = upload(client, org, files)
        scan_id = interrupt(client, path, worker)
        receipt, replay = submit(client, path, [2, 3, 4, 5, 6])
        subprocess.run(
            ["docker", "start", worker],
            check=True,
            timeout=15,
            stdout=subprocess.DEVNULL,
        )
        verify(client, org, path, files, scan_id)
        reopened = replay()
        assert [i.document_id for i in reopened.items[:6]] == [
            i.document_id for i in receipt.items[:6]
        ]
        assert reopened.ready == 4 and reopened.processing == 0
        client.delete("session").raise_for_status()
    print(
        "Interrupted import verified with real worker restart, OCR, partial errors and both reports."
    )


if __name__ == "__main__":
    drill(sys.argv[1], sys.argv[2])
