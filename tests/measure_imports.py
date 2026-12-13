"""Exercise real storage and parsers on a disposable two-organization stack."""

import hashlib
import json
import os
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from math import ceil
from pathlib import Path
from statistics import median
from threading import Event
from uuid import UUID, uuid4

import httpx2

from service import schemas as s
from service.import_preview import ImportPreview
from service.import_reports import ImportReport
from service.manifest import BatchDetails
from service.uploads import UploadStatus
from tests.recovery import sign_in, wait_for_publication
from tests.test_knowledge import file
from tests.test_large_originals import illustrated_pdf

MIB = 1024**2


def corpus(root: Path) -> dict[str, Path]:
    original = root / "large.pdf"
    illustrated_pdf(original)
    assert original.stat().st_size >= 50 * MIB
    files = {"Support/Procédures/Relais.pdf": original}
    for name in (
        "atlas.pdf",
        "notice.png",
        "guidance.pptx",
        "schedule.xlsx",
        "guide.epub",
        "steps.dita",
        "rates.xls",
        "notice.msg",
    ):
        files["Support/Sources/" + name] = root / name
    for i in range(91):
        extension, content = [
            ("md", "# Escalade\nPoste {} à contacter."),
            ("txt", "Contact ID {} — Assistance"),
            ("html", "<h1>Service</h1><p>Poste {}</p>"),
            ("csv", "Équipe;Poste\nAssistance;{}"),
            ("tsv", "Team\tPhone\nSupport\t{}"),
            ("json", '{{"extension":{}}}'),
            ("py", "extension = {}"),
        ][i % 7]
        part = root / f"Contact-{i}.{extension}"
        part.write_text(content.format(700 + i), encoding="utf-8")
        files[f"Support/Équipe {i % 9}/{part.name}"] = part
    assert len(files) == 100
    return files


def fingerprint(file: Path) -> str:
    with file.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def probe(client: httpx2.Client, org: str, document: str, done: Event) -> list[float]:
    times = []
    while not done.is_set():
        start = time.monotonic()
        transcript = s.Transcript.model_validate(
            client.post(
                org + "/answers", json={"question": "Quel délai pour un incident P1 ?"}
            )
            .raise_for_status()
            .json()
        )
        times.append(time.monotonic() - start)
        (turn,) = transcript.turns
        assert (
            turn.answer
            and "27 minutes" in turn.answer
            and "15 minutes" not in turn.answer
        )
        (citation,) = turn.citations
        passage = s.Passage.model_validate(
            client.get(org + "/citations/" + str(citation)).raise_for_status().json()
        )
        assert str(passage.document_id) == document and "27 minutes" in passage.body
        # Stay under the existing 15 answers/minute per account.
        done.wait(4.2)
    return times


def send(client: httpx2.Client, url: str, part: int, content: bytes) -> UploadStatus:
    return UploadStatus.model_validate(
        client.put(
            url + "/parts/" + str(part),
            content=content,
            headers={
                "X-Part-SHA256": hashlib.sha256(content).hexdigest(),
                "Content-Type": "application/octet-stream",
            },
        )
        .raise_for_status()
        .json()
    )


def run(client: httpx2.Client, org: str, files: dict[str, Path]) -> dict[str, object]:
    payload = {
        "request_id": str(uuid4()),
        "files": [
            {"path": name, "size": f.stat().st_size, "sha256": fingerprint(f)}
            for name, f in files.items()
        ],
    }
    start = time.monotonic()
    batch = BatchDetails.model_validate(
        client.post(org + "/imports", json=payload).raise_for_status().json()
    )
    assert batch.remaining == 100
    root = f"{org}/imports/{batch.id}"
    parts_sent = 0
    with ThreadPoolExecutor(max_workers=3) as pool:
        for entry in batch.items:
            status = UploadStatus.model_validate(
                client.put(f"{root}/items/{entry.position}/upload")
                .raise_for_status()
                .json()
            )
            upload = f"{org}/uploads/{status.id}"
            assert status.size == entry.size and status.part_size == MIB
            with files[entry.path].open("rb") as stream:
                missing = status.missing
                while missing:
                    if entry.position == 1 and missing[0] == 19:
                        client.delete("session").raise_for_status()
                        assert client.get(upload).status_code == 401
                        assert sign_in(client, "camille", group="imports.") == org
                        resumed = UploadStatus.model_validate(
                            client.get(upload).raise_for_status().json()
                        )
                        assert (
                            resumed.received_bytes == 18 * MIB
                            and resumed.missing == status.missing[18:]
                        )
                        missing = resumed.missing
                    parts, missing = missing[:3], missing[3:]
                    futures = []
                    for number in parts:
                        stream.seek((number - 1) * MIB)
                        futures.append(
                            pool.submit(send, client, upload, number, stream.read(MIB))
                        )
                    for future in futures:
                        future.result()
                        parts_sent += 1
            checked = UploadStatus.model_validate(
                client.put(upload + "/complete").raise_for_status().json()
            )
            assert checked.verified and checked.received_bytes == entry.size
    staged = time.monotonic()
    assert client.get(org + "/documents").raise_for_status().json()["total"] == 0
    decisions = [
        {
            "position": entry.position,
            "action": "copy" if entry.path.endswith("/notice.msg") else "publish",
        }
        for entry in batch.items
    ]
    assert (
        batch.items[8].collision == "batch"
        and batch.items[8].related_path == "Support/Sources/notice.png"
    )
    preview = ImportPreview.model_validate(
        client.post(root + "/preview", json={"decisions": decisions})
        .raise_for_status()
        .json()
    )
    assert (
        preview.created == 100
        and preview.versions == preview.rejected == preview.waiting == 0
    )
    assert preview.items[8].title == "notice (2)"
    headers = {"Idempotency-Key": str(uuid4())}
    decision = {"decisions": decisions, "confirmation": str(preview.confirmation)}
    confirmed_ids: set[UUID | None] = set()
    for _ in range(2):
        receipt = client.post(root + "/commit", json=decision, headers=headers)
        receipt.raise_for_status()
        assert receipt.status_code == 202 and receipt.headers["Location"].endswith(root)
        accepted = BatchDetails.model_validate(receipt.json())
        published = {i.document_id for i in accepted.items}
        assert len(published) == 100 and None not in published
        assert all(i.version == 1 for i in accepted.items)
        if confirmed_ids:
            assert confirmed_ids == published
        confirmed_ids = published
    confirmed = time.monotonic()
    while time.monotonic() - start < 270:
        summary = BatchDetails.model_validate(
            client.get(root).raise_for_status().json()
        )
        if summary.processing == 0:
            break
        time.sleep(0.5)
    elapsed = time.monotonic() - start
    report = ImportReport.model_validate(
        client.get(root + "/report.json").raise_for_status().json()
    )
    assert report.total == 100
    assert report.outcome == "published", Counter(
        (e.state, e.error) for e in report.items
    )
    assert {e.path for e in report.items} == set(files)
    assert all(e.size == e.received_bytes for e in report.items)
    assert parts_sent == sum(ceil(f.stat().st_size / MIB) for f in files.values())
    original = summary.items[0]
    with client.stream(
        "GET", f"{org}/documents/{original.document_id}/versions/1/file"
    ) as response:
        response.raise_for_status()
        digest = hashlib.sha256()
        for block in response.iter_bytes(MIB):
            digest.update(block)
        assert digest.hexdigest() == original.sha256
    return {
        "files": report.total,
        "extensions": len({f.suffix for f in files.values()}),
        "parts": parts_sent,
        "bytes": report.size,
        "largest_bytes": original.size,
        "transfer_s": round(staged - start, 3),
        "confirm_s": round(confirmed - staged, 3),
        "total_s": round(elapsed, 3),
        "files_min": round(6000 / elapsed, 2),
        "transfer_mib_s": round(report.size / MIB / (staged - start), 2),
    }


def measure() -> None:
    assert (
        os.environ["BASE_URL"] == "http://127.0.0.1:18521"
        and os.environ["DB_PORT"] == "55484"
    )
    files = corpus(Path(os.environ["FILES_DIR"]))
    base_url = os.environ["BASE_URL"] + "/api/v1/"
    with (
        httpx2.Client(base_url=base_url, timeout=30, trust_env=False) as sender,
        httpx2.Client(base_url=base_url, timeout=30, trust_env=False) as peer,
        ThreadPoolExecutor(max_workers=1) as pool,
    ):
        org = sign_in(sender, "camille", group="imports.")
        other = sign_in(peer, "camille", group="library.")
        assert other != org
        sender.put(org + "/import-limits", json={"file_mib": 64}).raise_for_status()
        sender.put(
            org + "/capture", json={"languages": "fr", "threshold": 60}
        ).raise_for_status()

        doc = (
            peer.post(
                other + "/documents",
                json={"title": "On-call", **file(b"Incident P1 : 27 minutes")},
            )
            .raise_for_status()
            .json()["id"]
        )
        wait_for_publication(peer, other + "/documents/" + doc, 1)
        done = Event()
        checks = pool.submit(probe, peer, other, doc, done)
        try:
            result = run(sender, org, files)
        finally:
            done.set()
        times = sorted(checks.result())
        assert len(times) >= 2
        result.update(
            chat_checks=len(times),
            chat_p50_ms=round(median(times) * 1000, 1),
            chat_p95_ms=round(times[ceil(0.95 * len(times)) - 1] * 1000, 1),
        )
        print(json.dumps(result, sort_keys=True))
        for account in (sender, peer):
            account.delete("session").raise_for_status()


if __name__ == "__main__":
    measure()
