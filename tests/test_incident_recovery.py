"""Exercise the two documented queue signals and filesystem recovery boundaries."""

import errno
import os
import re
from pathlib import Path
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from service import embeddings, ingestion, library, originals
from service.db import engine
from service.errors import Problem
from tests import fixtures
from tests.test_access import add, client, organization
from tests.test_checkpoints import expire
from tests.test_knowledge import drain, file, publish


@pytest.fixture(autouse=True)
def deterministic(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(embeddings, "remote", fixtures.vectors)


def procedures(lang: str) -> str:
    source = Path(f"manual/{lang}.md").read_text()
    chapter = source.split("<!-- recovery-steps -->", 1)
    assert len(chapter) == 2
    return chapter[1].split("<!--", 1)[0]


def signals() -> tuple[int, int]:
    snippets = []
    for lang in ("fr", "en"):
        chapter = procedures(lang)
        assert re.findall(r"^### ([1-7])\. ", chapter, flags=re.MULTILINE) == list(
            "1234567"
        )
        (query,) = re.findall(r"```sql\n(.*?)\n```", chapter, flags=re.DOTALL)
        snippets.append(query)
    assert snippets[0] == snippets[1]
    with engine.begin() as conn:
        conn.execute(text("SET TRANSACTION READ ONLY"))
        rows = conn.execute(text(snippets[0]))
        return next(
            ((int(r.waiting), int(r.overdue)) for r in rows if r.source == "versions"),
            (0, 0),
        )


def test_procedures_require_the_platform_role(operator: TestClient) -> None:
    owner, org = organization(operator)
    for lang in ("fr", "en"):
        path = "/docs/technique?lang=" + lang
        for viewer in (client(), add(owner, org), add(owner, org, "admin"), owner):
            assert viewer.get(path).status_code == 404
        reply = operator.get(path).raise_for_status()
        assert "no-store" in reply.headers["cache-control"]
        assert '<h2 id="recovery-steps">' in reply.text
        assert "recovery-steps" not in owner.get("/api/v1/openapi.json").text


def test_documented_query_distinguishes_stalled_work_from_a_lost_lease(
    operator: TestClient,
) -> None:
    baseline = signals()
    owner, org = organization(operator)
    doc = publish(owner, org, "Atlas", b"INC-2641 response in 15 minutes.")
    path = org + "/documents/" + doc
    with engine.begin() as conn:
        conn.execute(
            text(
                "UPDATE versions SET available=now()-interval '4 minutes' WHERE document_id=:doc"
            ),
            {"doc": doc},
        )
    assert signals() == (baseline[0] + 1, baseline[1])
    lost = ingestion.claim()
    assert lost and str(lost.doc) == doc and signals() == baseline
    assert not ingestion.claim()
    expire(doc)
    assert signals() == (baseline[0], baseline[1] + 1)
    assert ingestion.process() and signals() == baseline
    with pytest.raises(Problem):
        ingestion.ingest_version(lost)
    result = owner.get(path + "/versions/1/diagnostic").raise_for_status().json()
    assert (
        result["runs"] == 2
        and result["state"] == "ready"
        and result["processing_id"] != str(lost.processing_id)
    )
    (passage,) = owner.get(path + "/passages").raise_for_status().json()
    assert owner.get(org + "/citations/" + passage["id"]).json() == passage
    assert len(owner.get(path + "/versions").json()) == 1


@pytest.mark.parametrize("after_rename", [False, True])
def test_storage_pressure_at_each_sync_never_exposes_uncommitted_bytes(
    operator: TestClient,
    after_rename: bool,
) -> None:
    owner, org = organization(operator)
    reader = add(owner, org)
    doc = publish(owner, org, "Atlas", b"Earlier rev")
    path = org + "/documents/" + doc
    drain()
    raw = b"INC-2633. Response in 15 minutes."
    owner.post(path + "/versions", json=file(raw)).raise_for_status()
    with engine.connect() as conn:
        key = conn.scalar(
            text("SELECT storage FROM versions WHERE document_id=:doc AND number=2"),
            {"doc": doc},
        )
    assert key
    target = library.FILES / str(key)
    report = path + "/versions/2/diagnostic"
    failure = OSError(errno.ENOSPC, "No space on disposable filesystem")
    with (
        patch.object(originals, "sync_directory", side_effect=failure)
        if after_rename
        else patch.object(os, "fsync", side_effect=failure)
    ):
        for attempt in range(3):
            assert ingestion.process()
            assert target.exists() is after_rename
            assert not target.with_suffix(".part").exists()
            assert reader.get(path + "/versions/2/file").status_code == 404
            assert reader.get(path + "/passages").json()[0]["body"] == "Earlier rev"
            info = owner.get(report).raise_for_status().json()
            assert info["published"] == 1 and info["phase"] == "publication"
            assert info["state"] == ("failed" if attempt == 2 else "pending")
            with engine.connect() as conn:
                assert not conn.scalar(
                    text(
                        "SELECT count(*) FROM passages WHERE document_id=:doc AND version=2"
                    ),
                    {"doc": doc},
                )
            if attempt < 2:
                expire(doc)
    assert info["error"] == "interrupted"
    owner.post(path + "/retry?expected_latest=2").raise_for_status()
    drain()
    (passage,) = reader.get(path + "/passages").raise_for_status().json()
    assert passage["version"] == 2 and passage["body"] == raw.decode()
    assert reader.get(org + "/citations/" + passage["id"]).json() == passage
    assert reader.get(path + "/versions/2/file").content == target.read_bytes() == raw
    assert len(owner.get(path + "/versions").json()) == 2
