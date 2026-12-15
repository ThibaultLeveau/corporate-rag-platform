"""Changes during archive decoding must win over the pending expansion."""

import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Event
from unittest.mock import DEFAULT, patch
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.pool import QueuePool

from service import archive_transfers, ingestion, originals
from service.db import engine
from tests.test_access import add, create, organization
from tests.test_import_preview import key
from tests.test_imports import zipped
from tests.test_knowledge import assign
from tests.test_upload_parts import location
from tests.test_zip_binary import packed, prepare_archive, stage


@pytest.mark.parametrize(
    "event",
    [
        "old_zip",
        "revoked",
        "invalid",
        "cancelled",
        "logout",
        "expired",
        "quota",
        "replayed",
    ],
)
def test_decoding_holds_no_connection_or_access_lock(
    operator: TestClient, event: str
) -> None:
    owner, org = organization(operator)
    author = add(owner, org)
    branch = create(owner, org, "branches", "Platform")
    team = create(owner, org, "teams", "API", branch)
    assign(owner, org, author, [team])
    data = packed({"Atlas.txt": b"Atlas P1", "List.txt": b"Support P2"})
    if event == "invalid":
        data = data[:12]
    uri = org + "/imports/zip"
    old = event == "old_zip"
    batch = "" if old else prepare_archive(author, org, data, team_id=team)
    if not old:
        original = location(stage(author, org, batch, data))
        assert original.exists()
    enter, release = Event(), Event()
    headers = key()

    def suspend(*args: object, **kwargs: object) -> object:
        enter.set()
        assert release.wait(5)
        return DEFAULT

    with (
        ThreadPoolExecutor(1) as pool,
        patch.object(subprocess, "run", wraps=subprocess.run, side_effect=suspend),
    ):
        if old:
            work = pool.submit(author.post, uri, json=zipped(data, team_id=team))
        else:
            work = pool.submit(author.put, batch + "/expand", headers=headers)
        try:
            assert enter.wait(4)
            assert isinstance(engine.pool, QueuePool)
            assert engine.pool.checkedout() == 0
            if event == "cancelled":
                author.post(batch + "/cancel").raise_for_status()
            elif event == "logout":
                author.delete("/api/v1/session").raise_for_status()
            elif event == "expired":
                with engine.begin() as conn:
                    conn.execute(
                        text(
                            "UPDATE import_batches SET created=now()-interval '25 hours' WHERE id=:id"
                        ),
                        {"id": batch.rsplit("/", 1)[1]},
                    )
            elif event == "quota":
                path = org + "/import-limits"
                owner.put(path, json={"batch_files": 1}).raise_for_status()
            elif event != "replayed":
                assign(owner, org, author, [])
        finally:
            release.set()
        response = work.result(timeout=12)
    if event == "replayed":
        result = response.raise_for_status().json()
        assert result["total"] == 2 and result["expanded"]
        assert author.put(batch + "/expand", headers=headers).json() == result
        return
    if event in {"cancelled", "expired", "quota"}:
        assert response.status_code == 409, response.text
    else:
        assert response.status_code == 404, response.text
    assert "Atlas.txt" not in response.text
    with engine.begin() as conn:
        params = {"org": org.rsplit("/", 1)[1]}
        assert (
            conn.scalar(
                text(
                    "SELECT count(*) FROM import_batches WHERE org_id=:org AND expanded"
                ),
                params,
            )
            == 0
        )
        assert (
            conn.scalar(
                text(
                    "SELECT count(*) FROM import_items WHERE org_id=:org AND state='rejected'"
                ),
                params,
            )
            == 0
        )
        assert (
            conn.scalar(
                text(
                    "SELECT count(*) FROM import_actions WHERE org_id=:org AND operation='expand'"
                ),
                params,
            )
            == 0
        )
        assert conn.scalar(
            text("SELECT count(*) FROM upload_sessions WHERE org_id=:org"), params
        ) <= int(not old)


@pytest.mark.parametrize(
    "event",
    ["before_write", "during_sync", "revoked", "replayed", "damaged", "timed_out"],
)
def test_stale_writer_cannot_recreate_or_claim_released_files(
    operator: TestClient, event: str
) -> None:
    owner, org = organization(operator)
    author = add(owner, org)
    assign(owner, org, author, [], common=True)
    data = packed({"Atlas.txt": b"Atlas P1"})
    batch = prepare_archive(author, org, data)
    original = location(stage(author, org, batch, data))
    pending: list[UUID] = []
    receipt = key()
    url = batch + "/expand"
    reserve = archive_transfers.reserve_paths
    sync = originals.sync_directory

    def reclaim() -> None:
        with engine.begin() as conn:
            conn.execute(
                text("UPDATE file_purges SET available=now() WHERE storage=ANY(:keys)"),
                {"keys": pending},
            )
        while ingestion.purge():
            pass
        assert all(not (original.parent / str(k)).exists() for k in pending)

    def allocate(count: int) -> list[UUID]:
        names = reserve(count)
        assert count == 1
        if not pending:
            pending.extend(names)
            if event == "before_write":
                reclaim()
        return names

    changed = False

    def flushing(path: Path) -> None:
        nonlocal changed
        assert isinstance(engine.pool, QueuePool)
        assert engine.pool.checkedout() == 0
        sync(path)
        if changed:
            return
        changed = True
        if event == "revoked":
            assign(owner, org, author, [])
        if event == "during_sync":
            reclaim()
        if event == "damaged":
            (path / str(pending[0])).write_bytes(b"Atlas P2")
        if event == "timed_out":
            with engine.begin() as conn:
                conn.execute(
                    text(
                        "UPDATE file_purges SET available=clock_timestamp() WHERE storage=ANY(:keys)"
                    ),
                    {"keys": pending},
                )
        if event == "replayed":
            assert (
                author.put(url, headers=receipt).raise_for_status().json()["expanded"]
            )

    with (
        patch.object(archive_transfers, "reserve_paths", side_effect=allocate),
        patch.object(originals, "sync_directory", side_effect=flushing),
    ):
        reply = author.put(url, headers=receipt)
    assert len(pending) == 1
    if event == "revoked":
        assert reply.status_code == 404
        assign(owner, org, author, [], common=True)
    elif event == "replayed":
        assert (
            reply.json() == author.put(url, headers=receipt).raise_for_status().json()
        )
        assert reply.json()["total"] == 1
    else:
        assert reply.status_code == 503
    reclaim()
    if event != "replayed":
        assert original.is_file()
        assert not author.get(batch).raise_for_status().json()["expanded"]
    result = author.put(url, headers=receipt).raise_for_status().json()
    assert result["expanded"] and result["total"] == 1
    real = org + "/uploads/" + result["items"][0]["upload_id"]
    assert location(real).read_bytes() == b"Atlas P1"
