"""Check the exact windows submitted to the encoder and the two retrieval paths."""

import json
from unittest.mock import patch
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session

from service import embeddings, identity, ingestion, retrieval, windows
from service.db import engine
from service.errors import Problem
from service.schemas import Search
from service.visibility import visibility
from tests import fixtures
from tests.test_access import add, create, organization
from tests.test_knowledge import assign, drain, file, publish


@pytest.fixture(autouse=True)
def deterministic(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(embeddings, "remote", fixtures.vectors)


def rows() -> bytes:
    return ("ID,Label\n" + "\n".join(f"KEY-{i},Section {i}" for i in range(9))).encode()


def saved(doc: str) -> int:
    with engine.connect() as conn:
        return int(
            conn.scalar(
                text(
                    "SELECT coalesce(sum(entries),0) FROM embedding_batches WHERE document_id=:doc"
                ),
                {"doc": doc},
            )
            or 0
        )


def interrupt() -> list[list[str]]:
    calls: list[list[str]] = []

    def interrupted(model: str, batch: list[str]) -> embeddings.Vectors:
        calls.append(batch)
        if len(calls) == 2:
            raise Problem("embedding_missing", 503)
        return fixtures.vectors(model, batch)

    with patch.object(embeddings, "remote", side_effect=interrupted):
        assert ingestion.process()
    assert [len(batch) for batch in calls] == [16, 4]
    return calls


def test_checkpoint_avoids_resubmitting_a_successful_batch(
    operator: TestClient,
) -> None:
    owner, org = organization(operator)
    reader = add(owner, org)
    doc = publish(owner, org, "Atlas", b"Old policy")
    url = org + "/documents/" + doc
    report = url + "/versions/2/diagnostic"
    drain()
    owner.post(url + "/versions", json=file(rows(), "csv")).raise_for_status()
    first = interrupt()
    detail = owner.get(report).json()
    assert detail["state"] == "failed" and detail["published"] == 1
    assert reader.get(report).status_code == 404
    assert owner.get(url + "/passages").json()[0]["body"] == "Old policy"
    assert detail["embedding"] == {
        "planned": 20,
        "completed": 16,
        "resumed": 0,
        "saved": 16,
        "input_bytes": sum(len(item.encode()) for item in first[0]),
        "tokens": None,
    }
    assert saved(doc) == 16
    owner.post(url + "/retry?expected_latest=2").raise_for_status()
    with patch.object(embeddings, "remote", wraps=fixtures.vectors) as call:
        assert ingestion.process()
        call.assert_called_once_with("fixture", first[1])
    final = owner.get(report).json()
    assert final["published"] == 2 and final["window_count"] == 20
    assert final["embedding"] == {
        "planned": 20,
        "completed": 4,
        "resumed": 16,
        "saved": 0,
        "input_bytes": sum(len(item.encode()) for item in first[1]),
        "tokens": None,
    }
    assert not saved(doc)
    assert len(owner.get(url + "/passages").json()) == 20


@pytest.mark.parametrize("change", ["tampered", "model", "expired", "removed"])
def test_resume_requires_integrity_live_version_and_current_profile(
    operator: TestClient, change: str
) -> None:
    owner, org = organization(operator)
    doc = publish(owner, org, "Atlas", rows(), "csv")
    url = org + "/documents/" + doc
    report = url + "/versions/1/diagnostic"
    first = interrupt()
    assert saved(doc) == 16
    if change == "removed":
        owner.delete(url).raise_for_status()
        assert not saved(doc)
        assert owner.get(report).status_code == 404
        return
    if change in ("expired", "tampered"):
        with engine.begin() as conn:
            query = (
                "UPDATE embedding_batches SET payload=set_byte(payload,0,get_byte(payload,0)#1) WHERE document_id=:doc"
                if change == "tampered"
                else "UPDATE embedding_batches SET created=now()-interval '25 hours' WHERE document_id=:doc"
            )
            conn.execute(text(query), {"doc": doc})
        if change == "expired":
            ingestion.purge()
            assert not saved(doc)
    owner.post(url + "/retry").raise_for_status()
    old = embeddings.profile("fixture")
    with (
        patch.object(
            embeddings, "profile", return_value="a" * 64 if change == "model" else old
        ),
        patch.object(embeddings, "remote", wraps=fixtures.vectors) as sent,
    ):
        assert ingestion.process()
        final = owner.get(report).json()
        if change == "tampered":
            sent.assert_not_called()
            assert final["error"] == "integrity_failed" and not final["published"]
        else:
            assert final["state"] == "ready" and not final["embedding"]["resumed"]
            assert [call.args[1] for call in sent.call_args_list] == first
        assert not saved(doc)


def test_late_vector_result_cannot_create_a_checkpoint(operator: TestClient) -> None:
    owner, org = organization(operator)
    writer = add(owner, org)
    team = create(
        owner, org, "teams", "API", create(owner, org, "branches", "Platform")
    )
    assign(owner, org, writer, [team])
    doc = publish(writer, org, "Atlas", rows(), "csv", team_id=team)

    def revoke(model: str, batch: list[str]) -> embeddings.Vectors:
        assign(owner, org, writer, [])
        return fixtures.vectors(model, batch)

    with patch.object(embeddings, "remote", side_effect=revoke) as sent:
        assert ingestion.process()
        assert sent.call_count == 1
    assert not saved(doc)
    assert (
        writer.get(org + "/documents/" + doc + "/versions/1/diagnostic").status_code
        == 404
    )
    # The organization owner has no implicit read grant for API either.
    assert owner.get(org + "/documents/" + doc).status_code == 404
    with engine.connect() as conn:
        assert not conn.scalar(
            text("SELECT published FROM documents WHERE id=:doc"), {"doc": doc}
        )
        assert not conn.scalar(
            text("SELECT 1 FROM passages WHERE document_id=:doc"), {"doc": doc}
        )


def test_final_identifier_is_encoded_and_found_by_each_ranking_path(
    operator: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    owner, org = organization(operator)
    monkeypatch.setenv("EMBEDDING_WINDOW_BYTES", '{"fixture":256}')
    body = "REF-DOC-2026-001, " * 29 + "Urgent P1 INC-0427"
    doc = publish(owner, org, "Service", body.encode())
    with patch.object(embeddings, "encode", wraps=embeddings.encode) as encode:
        drain()
        sent = [part for call in encode.call_args_list for part in call.args[3]]
    assert len(sent) > 1 and sent[-1].endswith("INC-0427")
    assert all("INC-0427" not in p for p in sent[:-1])
    for n in range(6):
        publish(owner, org, f"Guide {n}", f"Ventes et contrat {n}".encode())
    drain()
    query = Search(question="Urgent P1 INC-0427")
    with Session(engine) as db:
        actor = identity.identify(db, owner.cookies["corporate"])
        rights = visibility(db, UUID(org.split("/")[-1]), actor)
        model = embeddings.configured(db, rights.org)
        params = rights.filter(db, query)
        parts = windows.split(model, query.question)
        vectors = embeddings.encode(db, rights.org, model, parts)
        semantic = db.execute(
            text(
                retrieval.CANDIDATES
                + """
          SELECT e.document_id,e.id FROM semantic s JOIN eligible e USING(id) ORDER BY s.position LIMIT 5"""
            ),
            {
                **params,
                "question": query.question,
                "compact": retrieval.short_code(query.question),
                "pattern": retrieval.short_pattern(query.question),
                "terms": "urgent",
                "required": "urgent",
                "profile": model.fingerprint(),
                "vectors": json.dumps(vectors),
                "hybrid": True,
            },
        ).all()
        hybrid = retrieval.search(db, rights, query)
        assert str(semantic[0].document_id) == doc == str(hybrid[0].document_id)
        assert semantic[0].id == hybrid[0].id
    assert owner.get(org + "/citations/" + str(hybrid[0].id)).json()["body"] == body
    usage = owner.get(org + "/documents/" + doc + "/versions/1/diagnostic").json()[
        "embedding"
    ]
    assert usage["planned"] == usage["completed"] == len(sent)
    assert usage["input_bytes"] == sum(len(s.encode()) for s in sent)
    if model.model == embeddings.LOCAL:
        assert usage["tokens"] == sum(
            len(embeddings.local_tokenizer().encode(s).ids) for s in sent
        )
        assert usage["tokens"] > 128
    else:
        assert usage["tokens"] is None
    print("Validated encoder inputs", usage)
    print(
        "Tail evidence, windows, vector rank, hybrid rank", model.model, len(sent), 1, 1
    )
