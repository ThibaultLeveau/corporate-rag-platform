"""Exercise three user actions during a real, leased PDF OCR invocation."""

import os
import subprocess
import sys
import time
from io import BytesIO
from typing import Literal
from uuid import UUID

import httpx2
from pypdf import PdfReader, PdfWriter
from sqlalchemy import text

from service import schemas as s
from service.db import engine
from tests.import_drill import verify_worker
from tests.ocr_checks import encode, page
from tests.recovery import sign_in, wait_for_publication
from tests.test_knowledge import file

Action = Literal["delete", "reindex", "revoke"]
PAGES = 14


def long_scan(count: int = PAGES) -> bytes:
    writer = PdfWriter()
    image = encode(page("Incident P1 : 15 minutes", 90), "PDF")
    reader = PdfReader(BytesIO(image))
    for _ in range(count):
        writer.add_page(reader.pages[0])
    output = BytesIO()
    writer.write(output)
    return output.getvalue()


def wait_for_ocr(worker: str, doc: UUID) -> None:
    # Observe just process IDs and names on the verified throwaway worker. No
    # arguments or environment variables are inspected, logged or retained.
    deadline = time.monotonic() + 35
    while time.monotonic() < deadline:
        with engine.connect() as conn:
            ready = conn.scalar(
                text("""SELECT count(*) FROM extraction_pages p JOIN versions v ON
            (p.org_id,p.document_id,p.version)=(v.org_id,v.document_id,v.number)
            WHERE p.document_id=:doc AND p.version=2 AND p.status='ocr' AND p.payload IS NOT NULL
              AND v.state='indexing' AND v.phase='extraction'
              AND v.lease IS NOT NULL AND v.available>clock_timestamp()"""),
                {"doc": doc},
            )
        if (
            ready
            and "tesseract"
            in subprocess.check_output(
                ["docker", "top", worker, "-eo", "pid,comm"], text=True, timeout=5
            ).split()
        ):
            return
        time.sleep(0.06)
    raise TimeoutError("No active OCR observed after the first page")


def wait_for_all_readers(worker: str) -> None:
    # A short publication now runs independently. Observe the oldest lane's
    # pulse after the mutation, using the worker clock for both timestamps.
    subprocess.run(
        [
            "docker",
            "exec",
            worker,
            "python",
            "-c",
            """import os,time
after=time.time()
deadline=time.monotonic()+65
while os.stat('/tmp/heartbeat').st_mtime<=after:
    if time.monotonic()>deadline:
        raise TimeoutError('No fresh processing heartbeat')
    time.sleep(0.1)
""",
        ],
        check=True,
        timeout=70,
    )


def publish(client: httpx2.Client, org: str, team: UUID, title: str) -> s.Document:
    data = {"title": title, "team_id": str(team), **file(b"Existing support hours")}
    result = s.Document.model_validate(
        client.post(org + "/documents", json=data).raise_for_status().json()
    )
    return result


def assert_absent(author: httpx2.Client, path: str) -> None:
    for suffix in (
        "",
        "/passages",
        "/versions/1/file",
        "/versions/2/pages",
        "/versions/2/diagnostic",
        "/versions/2/review",
        "/versions/2/regions/1",
    ):
        assert author.get(path + suffix).status_code == 404


def verify(
    action: Action,
    owner: httpx2.Client,
    author: httpx2.Client,
    org: str,
    team: UUID,
    worker: str,
    pdf: bytes,
) -> None:
    started = time.monotonic()
    item = publish(author, org, team, "Atlas " + action)
    path = f"{org}/documents/{item.id}"
    wait_for_publication(author, path, 1)
    author.post(path + "/versions", json=file(pdf, "pdf")).raise_for_status()
    wait_for_ocr(worker, item.id)
    snapshot = author.get(path).raise_for_status().json()
    assert snapshot["published"] == 1 and snapshot["latest"]["state"] == "indexing"
    first = author.get(path + "/versions/2/pages").raise_for_status().json()
    assert 0 < first["processed"] < first["total"] == PAGES
    assert owner.get(path).status_code == 404
    if action == "delete":
        author.delete(path).raise_for_status()
        assert_absent(author, path)
    elif action == "revoke":
        uid = s.Profile.model_validate(
            author.get("session").raise_for_status().json()
        ).id
        owner.put(
            f"{org}/members/{uid}",
            json={
                "role": "member",
                "active": True,
                "teams": [],
                "grants": {},
            },
        ).raise_for_status()
        assert_absent(author, path)
        assert (
            author.post(
                org + "/search", json={"team_id": str(team), "question": "P1"}
            ).status_code
            == 404
        )
    else:
        response = owner.put(
            org + "/embeddings", json={"provider": None, "model": None, "reindex": True}
        )
        assert response.status_code == 409 and response.json()["code"] == "index_busy"
        assert (
            author.get(path + "/passages").raise_for_status().json()[0]["body"]
            == "Existing support hours"
        )

    # The reserved slot can complete a text while a page is still running.
    network = next(
        t.id
        for t in s.Access.model_validate(
            owner.get(org + "/access").raise_for_status().json()
        ).teams
        if t.name == "Réseau"
    )
    submitted = time.monotonic()
    small = publish(owner, org, network, "Short " + action)
    wait_for_publication(owner, f"{org}/documents/{small.id}", 1)
    print(
        "Short publication ms",
        action,
        round((time.monotonic() - submitted) * 1000),
        flush=True,
    )
    if action == "reindex":
        assert author.get(path).raise_for_status().json()["published"] == 1
        wait_for_publication(author, path, 2)
        report = author.get(path + "/versions/2/pages").raise_for_status().json()
        assert report["processed"] == PAGES and all(
            row["scanned"] for row in report["items"]
        )
        assert any(row["reused"] for row in report["items"])
        assert all(
            p["version"] == 2 and "15 minutes" in p["body"]
            for p in author.get(path + "/passages").raise_for_status().json()
        )
    else:
        wait_for_all_readers(worker)
        assert_absent(author, path)
    with engine.connect() as conn:
        params = {"doc": item.id, "org": org.split("/")[-1]}
        assert not conn.scalar(
            text("SELECT 1 FROM embedding_jobs WHERE org_id=:org"), params
        )
        assert not conn.scalar(
            text(
                "SELECT 1 FROM extraction_pages WHERE document_id=:doc AND payload IS NOT NULL"
            ),
            params,
        )
        assert not conn.scalar(
            text("SELECT 1 FROM versions WHERE document_id=:doc AND lease IS NOT NULL"),
            params,
        )
        count = conn.scalar(
            text("SELECT count(*) FROM passages WHERE document_id=:doc AND version=2"),
            params,
        )
        assert count == (PAGES if action == "reindex" else 0)
        if action == "delete":
            assert not conn.scalar(
                text("SELECT 1 FROM versions WHERE document_id=:doc"), params
            )
            assert not conn.scalar(
                text("SELECT 1 FROM extraction_pages WHERE document_id=:doc"), params
            )
        elif action == "revoke":
            assert (
                conn.scalar(
                    text("SELECT published FROM documents WHERE id=:doc"), params
                )
                == 1
            )
            assert conn.scalar(
                text("SELECT error FROM versions WHERE document_id=:doc AND number=2"),
                params,
            ) in ("forbidden", "not_found")
        else:
            assert (
                conn.scalar(
                    text(
                        "SELECT count(DISTINCT profile) FROM versions WHERE document_id=:doc AND state='ready'"
                    ),
                    params,
                )
                == 1
            )
    print(
        "OCR race verified",
        action,
        first["processed"],
        round(time.monotonic() - started, 2),
        flush=True,
    )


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
    pdf = long_scan()
    url = base + "/api/v1/"
    with (
        httpx2.Client(base_url=url, timeout=12, trust_env=False) as owner,
        httpx2.Client(base_url=url, timeout=12, trust_env=False) as author,
    ):
        org = sign_in(owner, "camille", group="concurrency.")
        assert sign_in(author, "lea", group="concurrency.") == org
        owner.put(
            org + "/capture", json={"languages": "fr", "threshold": 1}
        ).raise_for_status()
        access = s.Access.model_validate(
            author.get(org + "/access").raise_for_status().json()
        )
        team = next(t.id for t in access.teams if t.name == "API")
        for action in ("delete", "reindex", "revoke"):
            verify(action, owner, author, org, team, worker, pdf)
        for client in (owner, author):
            client.delete("session").raise_for_status()


if __name__ == "__main__":
    drill(sys.argv[1], sys.argv[2])
