"""Publication time belongs to a successful version, independently of edits."""

from datetime import datetime
from typing import Any
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Connection, event, text

from service import embeddings, ingestion
from service.db import engine
from service.errors import Problem
from tests import fixtures
from tests.test_access import add, create, organization, profile
from tests.test_articles import start, submit
from tests.test_corrections import receipt
from tests.test_knowledge import assign, drain, file, publish


@pytest.fixture(autouse=True)
def deterministic(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(embeddings, "remote", fixtures.vectors)


def now() -> datetime:
    with engine.connect() as conn:
        return datetime.fromisoformat(
            str(conn.scalar(text("SELECT clock_timestamp()")))
        )


def test_activation_belongs_to_the_edition_and_survives_later_changes(
    operator: TestClient,
) -> None:
    owner, org = organization(operator)
    author = add(owner, org)
    viewer = add(owner, org)
    foreign, outside = organization(operator)
    assign(owner, org, author, [], common=True)
    doc = publish(author, org, "Atlas", b"First")
    path = org + "/documents/" + doc
    versions = path + "/versions"
    diagnostic = versions + "/1/diagnostic"
    assert owner.get(diagnostic).json().get("activation") is None
    boundary = now()
    drain()
    report = author.get(diagnostic).raise_for_status().json()
    activation = report["activation"]
    assert set(activation) == {"at", "publisher"}
    assert activation["publisher"] == "Léa"
    assert (
        datetime.fromisoformat(report["created"])
        <= boundary
        <= datetime.fromisoformat(activation["at"])
        <= now()
    )
    assert owner.get(diagnostic).json()["activation"] == activation
    assert viewer.get(path).is_success and viewer.get(diagnostic).status_code == 404
    assert (
        foreign.get(diagnostic).status_code
        == foreign.get(diagnostic.replace(org, outside)).status_code
        == 404
    )
    assert "activation" not in owner.get(path).json()["latest"]
    assert "activation" not in owner.get(org + "/ingestion").json()["items"][0]
    owner.put(
        org + "/library/tags", json={"document_ids": [doc], "add": ["billing"]}
    ).raise_for_status()
    owner.post(versions, json=file(b"Second")).raise_for_status()
    drain()
    owner.post(versions + "/1/restore", json={"expected_latest": 2}).raise_for_status()
    drain()
    restored = (
        owner.get(versions + "/3/diagnostic").raise_for_status().json()["activation"]
    )
    assert restored["publisher"] == "Owner"
    assert datetime.fromisoformat(restored["at"]) > datetime.fromisoformat(
        activation["at"]
    )
    assert owner.get(diagnostic).json()["activation"] == activation
    assign(owner, org, author, [])
    assert author.get(diagnostic).status_code == 404
    hidden = owner.get(diagnostic).raise_for_status()
    assert hidden.json()["activation"] == {"at": activation["at"], "publisher": None}
    assert "Léa" not in hidden.text and profile(author)["id"] not in hidden.text
    owner.delete(path).raise_for_status()
    with engine.connect() as conn:
        assert not conn.scalar(
            text("SELECT count(*) FROM publication_records WHERE document_id=:doc"),
            {"doc": doc},
        )


def test_approval_names_the_reviewer_only_in_the_origin_audience(
    operator: TestClient,
) -> None:
    owner, org = organization(operator)
    reviewer = add(owner, org)
    branch = create(owner, org, "branches", "Division")
    team = create(owner, org, "teams", "Team", branch)
    assign(owner, org, owner, [team], common=True, role="owner")
    assign(owner, org, reviewer, [team], common=True)
    path = receipt(owner, org)
    doc = path.rsplit("/", 1)[1]
    diagnostic = path + "/versions/1/diagnostic"
    assert owner.get(diagnostic).json().get("activation") is None
    reviewer.post(
        path + "/versions/1/review", json={"action": "approve", "revision": 1}
    ).raise_for_status()
    assert owner.get(diagnostic).json().get("activation") is None
    drain()
    record = owner.get(diagnostic).raise_for_status().json()["activation"]
    assert record["publisher"] == "Léa"
    with engine.connect() as conn:
        row = conn.execute(
            text("""SELECT v.author,r.publisher,r.audience FROM publication_records r
        JOIN versions v ON (r.org_id,r.document_id,r.version)=(v.org_id,v.document_id,v.number)
        WHERE r.document_id=:doc"""),
            {"doc": doc},
        ).one()
        assert (
            row.author == UUID(profile(owner)["id"])
            and row.publisher == UUID(profile(reviewer)["id"])
            and row.audience == "o"
        )
    moves = org + "/library/moves"
    data = {
        "source": {"document_ids": [doc]},
        "destination": {"team_id": team, "folder_id": None},
    }
    proof = owner.post(moves + "/preview", json=data).raise_for_status().json()
    owner.post(
        moves, json={**data, "confirmation": proof["confirmation"]}
    ).raise_for_status()
    # Both users still have grants in both places. The decision stays private.
    report = owner.get(diagnostic).raise_for_status()
    assert report.json()["activation"] == {"at": record["at"], "publisher": None}
    assert "Léa" not in report.text and str(row.publisher) not in report.text


def test_withdrawn_approval_cannot_be_attributed(operator: TestClient) -> None:
    owner, org = organization(operator)
    reviewer = add(owner, org)
    assign(owner, org, reviewer, [], common=True)
    path = receipt(owner, org) + "/versions/1"
    reviewer.post(
        path + "/review", json={"action": "approve", "revision": 1}
    ).raise_for_status()
    assign(owner, org, reviewer, [])
    drain()
    response = owner.get(path + "/diagnostic").raise_for_status().json()
    assert response["state"] == "failed" and response.get("activation") is None
    with engine.connect() as conn:
        assert not conn.scalar(
            text("SELECT count(*) FROM publication_records WHERE org_id=:org"),
            {"org": org.split("/")[-1]},
        )


def test_commit_failure_rolls_back_record_and_visibility(operator: TestClient) -> None:
    owner, org = organization(operator)
    doc = submit(owner, start(owner, org), "# Service\n\nIncident P1.")
    path = org + "/documents/" + doc
    job = ingestion.claim()
    assert job and str(job.doc) == doc

    def fail(
        conn: Connection,
        cursor: Any,
        statement: str,
        parameters: Any,
        context: Any,
        many: bool,
    ) -> None:
        if "INSERT INTO publication_records" in statement:
            assert (
                conn.scalar(
                    text("SELECT published FROM documents WHERE id=:doc"), {"doc": doc}
                )
                == 1
            )
            raise Problem("interrupted", 409)

    event.listen(engine, "after_cursor_execute", fail)
    try:
        with pytest.raises(Problem, match="interrupted"):
            ingestion.ingest_version(job)
    finally:
        event.remove(engine, "after_cursor_execute", fail)
    check = path + "/versions/1/diagnostic"
    assert not owner.get(check).json().get("activation")
    assert owner.get(path).json()["published"] is None
    with engine.begin() as conn:
        assert not conn.scalar(
            text("SELECT count(*) FROM publication_records WHERE document_id=:doc"),
            {"doc": doc},
        )
        assert not conn.scalar(
            text("SELECT count(*) FROM passages WHERE document_id=:doc"), {"doc": doc}
        )
        conn.execute(
            text(
                "UPDATE versions SET available=clock_timestamp()-interval '1 second' WHERE document_id=:doc"
            ),
            {"doc": doc},
        )
    with pytest.raises(Problem):
        ingestion.ingest_version(job)
    drain()
    assert owner.get(check).json()["activation"]["publisher"] == "Owner"
    assert owner.get(path).json()["published"] == 1
