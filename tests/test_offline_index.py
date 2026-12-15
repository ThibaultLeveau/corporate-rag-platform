"""Offline maintenance must not hold locks while calling an embedding provider."""

import tempfile
from typing import BinaryIO
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.pool import QueuePool

from service import embeddings, generation, reindex
from service.db import engine
from service.errors import Problem
from tests import fixtures
from tests.test_access import organization
from tests.test_knowledge import drain, file, publish
from tests.test_maintenance import elapse
from tests.test_providers import INDEX


@pytest.fixture(autouse=True)
def deterministic(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(embeddings, "remote", fixtures.vectors)
    monkeypatch.setattr(generation, "request_provider", fixtures.reply)


def rebuild() -> int:
    return reindex.rebuild("alternate")


def test_call_holds_no_database_connection(operator: TestClient) -> None:
    owner, org = organization(operator)
    publish(owner, org, "Provider", b"Offline transfer marker")
    drain()
    samples: list[int] = []

    def fail(model: str, values: list[str]) -> embeddings.Vectors:
        assert isinstance(engine.pool, QueuePool)
        samples.append(engine.pool.checkedout())
        raise Problem("embedding_failed", 502)

    with (
        patch.object(embeddings, "embed", side_effect=fail),
        pytest.raises(Problem, match="^embedding_failed$"),
    ):
        rebuild()
    assert samples == [0]


@pytest.mark.parametrize("event", ["withdraw", "expire", "replaced", "choice"])
def test_cutover_requires_the_original_sources(
    operator: TestClient, event: str
) -> None:
    owner, org = organization(operator)
    doc = publish(owner, org, "Runbook", b"Maintenance source ZT8429. " * 8)
    drain()
    prior = operator.get("/api/v1/embeddings").json()["model"]
    sent: list[bool] = []

    def change(model: str, values: list[str]) -> embeddings.Vectors:
        assert isinstance(engine.pool, QueuePool)
        assert not engine.pool.checkedout()
        if not sent:
            sent.append(True)
            if event == "withdraw":
                owner.delete(org + "/documents/" + doc).raise_for_status()
            elif event == "expire":
                elapse(doc)
            elif event == "replaced":
                owner.put(
                    org + "/documents/" + doc, json={"title": "Changed title"}
                ).raise_for_status()
            else:
                with engine.begin() as conn:
                    conn.execute(text("UPDATE embedding_choice SET model=model"))
        return [[1.0, 2.0] for _ in values]

    with (
        patch.object(embeddings, "embed", side_effect=change),
        pytest.raises(Problem, match="^(index_busy|content_expired)$"),
    ):
        rebuild()
    assert sent
    assert operator.get("/api/v1/embeddings").json()["model"] == prior
    with engine.connect() as conn:
        assert not conn.scalar(
            text("SELECT 1 FROM versions WHERE profile=:profile"),
            {"profile": embeddings.profile("alternate")},
        )


@pytest.mark.parametrize(
    ("damage", "code"),
    [
        ("truncated", "integrity_failed"),
        ("checksum", "integrity_failed"),
        ("full", "storage_limit"),
        ("disk", "unavailable"),
    ],
)
def test_unusable_stage_never_changes_the_index(
    operator: TestClient, damage: str, code: str
) -> None:
    owner, org = organization(operator)
    doc = publish(owner, org, "Offline", "Présence locale uniquement ZX49128".encode())
    drain()
    original = operator.get("/api/v1/embeddings").json()["model"]

    def stored() -> str:
        with engine.connect() as conn:
            return str(
                conn.execute(
                    text("SELECT embedding::text FROM passages WHERE document_id=:doc"),
                    {"doc": doc},
                ).scalar_one()
            )

    prior = stored()
    handles: list[BinaryIO] = []
    prepare = reindex.calculate

    def fail(snap: reindex.Snapshot, plan: BinaryIO, output: BinaryIO) -> bytes:
        handles.extend([plan, output])
        if damage == "disk":
            raise OSError("Temporary storage unavailable")
        with patch.object(
            reindex, "MAX_BYTES", snap.size if damage == "full" else reindex.MAX_BYTES
        ):
            digest = prepare(snap, plan, output)
        if damage == "truncated":
            output.truncate(output.tell() - 1)
        if damage == "checksum":
            return bytes(len(digest))
        return digest

    with (
        patch.object(reindex, "calculate", fail),
        patch.object(
            embeddings, "embed", side_effect=lambda m, xs: [[0.5, 1.0] for _ in xs]
        ),
        pytest.raises(Problem, match=f"^{code}$"),
    ):
        rebuild()
    assert len(handles) == 2 and all(f.closed for f in handles)
    assert stored() == prior
    assert operator.get("/api/v1/embeddings").json()["model"] == original


def test_separated_tenants_and_excluded_versions_never_enter_a_call(
    operator: TestClient,
) -> None:
    owner, a = organization(operator)
    peer, b = organization(operator)
    dedicated, c = organization(operator)
    dedicated.put(
        c + "/providers/embedding", json={"provider": "OpenAI", "key": "dedicated"}
    ).raise_for_status()
    dedicated.put(c + "/embeddings", json=INDEX).raise_for_status()
    publish(dedicated, c, "Private profile", b"EXCLUDED-4525")
    archived = publish(owner, a, "Archived", b"EXCLUDED-4526")
    expired = publish(owner, a, "Expired", b"EXCLUDED-4527")
    active = publish(owner, a, "Current", b"EXCLUDED-4528")
    publish(peer, b, "Other", b"OWNER-B81818")
    drain()
    owner.put(
        a + "/library/archive", json={"document_ids": [archived], "archived": True}
    ).raise_for_status()
    elapse(expired)
    owner.post(
        a + "/documents/" + active + "/versions", json=file(b"OWNER-A81818")
    ).raise_for_status()
    drain()
    sent: list[list[str]] = []

    def observe(model: str, inputs: list[str]) -> embeddings.Vectors:
        sent.append(inputs)
        return [[0.5, 1.0] for _ in inputs]

    # Validate preparation in isolation without committing a platform-wide change.
    with (
        tempfile.TemporaryFile() as plan,
        tempfile.TemporaryFile() as output,
        patch.object(embeddings, "embed", side_effect=observe),
    ):
        snap = reindex.snapshot("alternate", plan)
        assert reindex.calculate(snap, plan, output)
        for temp in (plan, output):
            temp.seek(0)
            assert b"OWNER-A81818" not in temp.read()
    markers = [{v for v in group if v.startswith("OWNER-")} for group in sent]
    assert {"OWNER-A81818"} in markers and {"OWNER-B81818"} in markers
    assert not any("EXCLUDED-452" in item for batch in sent for item in batch)
    assert all(1 <= len(batch) <= 16 for batch in sent)
