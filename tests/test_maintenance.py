"""Deadlines apply at query time and while requests and background work are in flight."""

from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from service import (
    embeddings,
    generation,
    index_changes,
    ingestion,
    originals,
    probes,
    provider_budget,
)
from service.db import engine
from service.errors import Problem
from tests import fixtures
from tests.test_access import add, create, organization, profile
from tests.test_articles import attach, start, submit
from tests.test_folders import folder
from tests.test_knowledge import QUESTION, assign, configured, drain, file, publish


@pytest.fixture(autouse=True)
def deterministic(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(embeddings, "remote", fixtures.vectors)
    monkeypatch.setattr(generation, "request_provider", fixtures.reply)


PLAN = {
    "review_at": "2020-06-01T11:00:00+02:00",
    "expires_at": "2099-12-01T00:00:00Z",
    "steward_id": None,
}


def revision(client: TestClient, path: str) -> int:
    return int(client.get(path + "/maintenance").json()["revision"])


def elapse(doc: str) -> None:
    with engine.begin() as db:
        db.execute(
            text(
                "UPDATE documents SET expires_at=clock_timestamp()-interval '1 second',review_at=NULL WHERE id=:doc"
            ),
            {"doc": doc},
        )


def test_stewardship_uses_current_publication_rights(operator: TestClient) -> None:
    owner, org = organization(operator)
    other, foreign = organization(operator, "Orion")
    author = add(owner, org)
    second = add(owner, org)
    peer = add(owner, org)
    root = create(owner, org, "branches", "Division")
    team = create(owner, org, "teams", "Atlas", root)
    sibling = create(owner, org, "teams", "Orion", root)
    assign(owner, org, author, [team], [root])
    assign(owner, org, second, [team], [root])
    assign(owner, org, peer, [sibling])
    doc = publish(author, org, "Operations", b"Incident P1 : 15 minutes.", team_id=team)
    branch = publish(author, org, "Manual", b"Emergency", branch_id=root)
    drain()
    path = org + "/documents/" + doc
    policy = path + "/maintenance"
    queue = org + "/maintenance"
    author_id = profile(author)["id"]
    candidate = profile(second)["id"]
    assigned = {**PLAN, "steward_id": candidate, "revision": revision(author, path)}
    for user in [owner, peer, other]:
        assert (
            user.get(policy).status_code
            == user.get(policy + "/contributors").status_code
            == 404
        )
        assert user.put(policy, json=assigned).status_code == 404
        assert user.post(policy + "/expire", json={"revision": 1}).status_code == 404
    assert peer.get(queue).json()["total"] == 0
    assert owner.get(queue).json()["total"] == 0
    assert other.get(foreign + "/documents/" + doc + "/maintenance").status_code == 404
    for target in [doc, branch]:
        result = author.get(
            org + "/documents/" + target + "/maintenance/contributors",
            params={"name": "Léa"},
        ).json()
        assert {p["id"] for p in result["items"]} == {author_id, candidate}
        assert all(set(p) == {"id", "name"} for p in result["items"])
    for key in [
        profile(owner)["id"],
        profile(peer)["id"],
        profile(other)["id"],
        str(uuid4()),
    ]:
        assert (
            author.put(policy, json={**assigned, "steward_id": key}).status_code == 404
        )
    assert author.put(policy, json=assigned).is_success
    assert author.put(policy, json=assigned).status_code == 409
    assert author.get(queue, params={"view": "mine"}).json()["total"] == 0
    assert second.get(queue, params={"view": "mine"}).json()["total"] == 1
    assert second.get(queue, params={"view": "unassigned"}).json()["total"] == 1
    (row,) = author.get(queue, params={"view": "due"}).json()["items"]
    assert row["id"] == doc and row["due"] and not row["expired"]
    assert (
        row["review_at"] == "2020-06-01T09:00:00Z" and row["steward"]["id"] == candidate
    )
    confirmation = {
        "revision": row["revision"],
        "expected_version": 1,
        "review_at": "2098-01-01T00:00:00Z",
    }
    assert author.post(policy + "/confirm", json=confirmation).status_code == 403
    assert (
        second.post(
            policy + "/confirm", json={**confirmation, "expected_version": 2}
        ).status_code
        == 409
    )
    for value in [
        "2020-01-01T00:00:00Z",
        "2100-01-01T00:00:00Z",
        "2098-01-01T00:00:00",
    ]:
        assert (
            second.post(
                policy + "/confirm", json={**confirmation, "review_at": value}
            ).status_code
            == 422
        )
    answer = second.post(policy + "/confirm", json=confirmation)
    assert answer.is_success, answer.text
    checked = answer.json()
    assert (
        checked["reviewed_by"]["id"] == candidate and checked["reviewed_version"] == 1
    )
    assert checked["reviewed_at"] and not checked["due"]
    assert second.post(policy + "/confirm", json=confirmation).status_code == 409
    assert author.post(path + "/versions", json=file(b"Changed")).is_success
    drain()
    assert author.get(policy).json()["published"] == 2
    assert (
        second.post(
            policy + "/confirm",
            json={**confirmation, "revision": revision(second, path)},
        ).status_code
        == 409
    )
    assign(owner, org, second, [sibling])
    assert (
        second.get(policy).status_code == 404 and second.get(queue).json()["total"] == 0
    )
    refreshed = author.get(policy)
    assert candidate not in refreshed.text
    assert refreshed.json()["reassignment_needed"] and not refreshed.json()["steward"]
    assert author.put(
        policy,
        json={**assigned, "steward_id": author_id, "revision": revision(author, path)},
    ).is_success
    assert author.get(policy).json()["steward"]["id"] == author_id


def test_schedule_concurrency_and_dates(operator: TestClient) -> None:
    owner, org = organization(operator)
    doc = publish(owner, org, "A", b"Content")
    drain()
    path = org + "/documents/" + doc
    policy = path + "/maintenance"
    plan = {**PLAN, "revision": revision(owner, path)}
    invalid_dates: list[dict[str, object]] = [
        {"expires_at": "2024-01-01T00:00:00Z"},
        {"expires_at": "2099-04-04"},
        {"review_at": PLAN["expires_at"]},
        {"review_at": 123456789},
        {"renew": "false"},
        {"revision": True},
    ]
    for invalid in invalid_dates:
        assert owner.put(policy, json={**plan, **invalid}).status_code == 422
    with ThreadPoolExecutor(2) as pool:
        statuses = list(
            pool.map(
                lambda value: (
                    owner.put(policy, json={**plan, "steward_id": value}).status_code
                ),
                [None, profile(owner)["id"]],
            )
        )
    assert sorted(statuses) == [200, 409]
    for assignment in [
        "review_at=expires_at",
        "reviewed_at=now()",
        "steward=gen_random_uuid()",
    ]:
        with pytest.raises(IntegrityError), engine.begin() as db:
            db.execute(
                text("UPDATE documents SET " + assignment + " WHERE id=:id"),
                {"id": doc},
            )
    assert owner.get(org + "/maintenance?limit=1&offset=2").json() == {
        "total": 1,
        "items": [],
    }
    assert owner.get(org + "/maintenance?title=Unknown").json()["total"] == 0


def test_deadline_before_ranking_totals_and_exact_selection(
    operator: TestClient,
) -> None:
    owner, org = organization(operator)
    configured(owner, org, "fixture")
    root = folder(owner, org, "Archive")
    raw = "\n".join(
        f"# Other {n}\nP1 P1 P1 P1 P1 : 99 minutes. OTHER" for n in range(40)
    )
    hidden = publish(owner, org, "Expired", raw.encode(), "md", folder_id=root)
    chosen = publish(
        owner, org, "Current", b"P1 escalade : 15 minutes.", folder_id=root
    )
    drain()
    path = org + "/documents/" + hidden
    assert owner.put(
        org + "/library/tags", json={"document_ids": [hidden], "add": ["obsolete"]}
    ).is_success
    query = {"question": "P1", "folder_id": root}
    before = owner.post(org + "/search", json=query).json()
    assert len(before) == 8 and all(p["document_id"] == hidden for p in before)
    checks = org + "/search-checks"
    key = owner.post(checks, json={**query, "passage_id": before[0]["id"]}).json()["id"]
    assert owner.get(org + "/imports").json()["total"] == 2
    elapse(hidden)
    after = owner.post(org + "/search", json=query).json()
    assert [p["document_id"] for p in after] == [chosen]
    recall = [
        float(any(p["document_id"] == chosen for p in group[:5]))
        for group in [before, after]
    ]
    print("Expiry Recall@5 before / after", *recall)
    assert recall == [0.0, 1.0]
    assert owner.get(org + "/imports").json()["total"] == 1
    assert owner.get(org + "/documents").json()["total"] == 1
    assert owner.get(org + "/library/tags").json()["total"] == 0
    assert owner.get(checks).json()["total"] == 0
    assert owner.post(checks + "/" + key + "/runs").status_code == 404
    assert owner.get(org + "/citations/" + before[0]["id"]).status_code == 404
    assert (
        owner.post(
            org + "/library/moves/preview",
            json={"source": {"folder_id": root}, "destination": {"folder_id": None}},
        ).status_code
        == 404
    )
    assert (
        owner.put(
            org + "/library/archive", json={"folder_id": root, "archived": True}
        ).status_code
        == 404
    )
    assert (
        owner.put(
            org + "/library/tags",
            json={"document_ids": [hidden, chosen], "add": ["ops"]},
        ).status_code
        == 404
    )
    assert owner.get(org + "/library/tags").json()["total"] == 0
    assert owner.post(path + "/versions", json=file(b"new")).status_code == 404
    with (
        patch.object(embeddings, "encode") as embedded,
        patch.object(generation, "complete") as sent,
    ):
        for route in ["/search", "/answers"]:
            assert (
                owner.post(
                    org + route, json={**query, "document_ids": [chosen, hidden]}
                ).status_code
                == 404
            )
        assert probes.process()
        embedded.assert_not_called()
        sent.assert_not_called()
    with patch.object(generation, "complete", wraps=generation.complete) as sent:
        answer = owner.post(org + "/answers", json=query)
        assert answer.is_success and "15 minutes" in answer.text
        assert "OTHER" not in sent.call_args.args[-1]


def test_expiry_during_answer_and_explicit_renewal(operator: TestClient) -> None:
    owner, org = organization(operator)
    configured(owner, org, "fixture")
    reader = add(owner, org)
    doc = publish(owner, org, "Procedure", b"Incident P1 : 15 minutes.")
    drain()
    path = org + "/documents/" + doc
    policy = path + "/maintenance"
    queue = org + "/maintenance"
    selected = reader.post(
        org + "/answers", json={"question": QUESTION, "document_ids": [doc]}
    ).json()
    first = reader.post(org + "/answers", json={"question": QUESTION}).json()
    second = reader.post(
        org + "/answers", json={"question": "Encore ?", "conversation_id": first["id"]}
    ).json()
    assert len(second["turns"]) == 2
    citation = org + "/citations/" + first["turns"][0]["citations"][0]
    assert reader.get(citation).is_success

    def during(*args: object) -> str:
        elapse(doc)
        return '{"claims":[{"text":"15 minutes","source":1,"quote":"15 minutes"}]}'

    with patch.object(generation, "complete", during):
        answer = reader.post(
            org + "/answers",
            json={"question": QUESTION, "conversation_id": second["id"]},
        )
    assert answer.status_code == 404 and "15 minutes" not in answer.text
    for url in [
        citation,
        path,
        path + "/versions",
        path + "/versions/1/file",
        path + "/passages",
        org + "/conversations/" + first["id"],
        org + "/conversations/" + selected["id"],
    ]:
        assert reader.get(url).status_code == owner.get(url).status_code == 404
    assert reader.get(org + "/conversations").json() == []
    assert (
        reader.get(policy).status_code == 404 and reader.get(queue).json()["total"] == 0
    )
    (expired,) = owner.get(queue, params={"view": "expired"}).json()["items"]
    assert expired["expired"] and expired["id"] == doc
    with patch.object(generation, "complete") as sent:
        assert (
            reader.post(
                org + "/answers",
                json={"question": QUESTION, "conversation_id": first["id"]},
            ).status_code
            == 404
        )
        assert reader.post(org + "/answers", json={"question": QUESTION}).json()[
            "turns"
        ][0]["abstained"]
        sent.assert_not_called()
    renewal = {**PLAN, "revision": expired["revision"]}
    assert owner.put(policy, json=renewal).status_code == 409
    assert reader.put(policy, json={**renewal, "renew": True}).status_code == 404
    assert owner.put(policy, json={**renewal, "renew": True}).is_success
    assert reader.get(citation).is_success
    assert len(reader.get(org + "/conversations/" + first["id"]).json()["turns"]) == 2
    assert (
        owner.post(
            policy + "/expire", json={"revision": expired["revision"]}
        ).status_code
        == 409
    )
    assert owner.post(
        policy + "/expire", json={"revision": revision(owner, path)}
    ).json()["expired"]
    assert owner.delete(path).status_code == 404
    decision = {"expired_revision": revision(owner, path)}
    assert reader.delete(path, params=decision).status_code == 404
    assert owner.delete(path, params=decision).is_success
    assert owner.get(policy).status_code == 404 and ingestion.purge()


def test_expired_article_images_and_editions(operator: TestClient) -> None:
    owner, org = organization(operator)
    draft = start(owner, org)
    digest = attach(owner, draft)
    doc = submit(owner, draft, f"Intervention\n\n![Notice](media/{digest})")
    drain()
    path = org + "/documents/" + doc
    edited = owner.post(path + "/draft", json={"expected_latest": 1}).json()
    edition = org + "/article-drafts/" + edited["id"]
    article = path + "/versions/1/article"
    policy = path + "/maintenance"
    assert owner.put(
        policy, json={**PLAN, "revision": revision(owner, path)}
    ).is_success
    assert owner.post(
        policy + "/expire", json={"revision": revision(owner, path)}
    ).is_success
    assert owner.get(org + "/article-drafts").json()["total"] == 0
    for url in [
        edition,
        article,
        edition + "/images/" + digest,
        article + "/images/" + digest,
    ]:
        assert owner.get(url).status_code == 404
    assert (
        owner.post(
            edition + "/publish", json={"revision": edited["revision"]}
        ).status_code
        == 404
    )
    assert (
        owner.post(
            path + "/versions/1/restore", json={"expected_latest": 1}
        ).status_code
        == 404
    )
    assert owner.get(path + "/versions/1/compare?against=1").status_code == 404
    assert owner.get(org + "/maintenance?view=expired").json()["items"][0]["article"]


def test_inflight_download_and_background_publication(operator: TestClient) -> None:
    owner, org = organization(operator)
    doc = publish(owner, org, "Manual", b"Archive P1")
    drain()
    path = org + "/documents/" + doc
    policy = path + "/maintenance"
    assert owner.post(path + "/versions", json=file(b"Updated P2")).is_success
    job = ingestion.claim()
    assert job and str(job.doc) == doc
    elapse(doc)
    with (
        patch.object(embeddings, "encode") as sent,
        pytest.raises(Problem, match="content_expired"),
    ):
        ingestion.ingest_version(job)
    sent.assert_not_called()
    with engine.begin() as db:
        assert (
            db.scalar(
                text("SELECT published FROM documents WHERE id=:doc"), {"doc": doc}
            )
            == 1
        )
        db.execute(
            text(
                "UPDATE versions SET available=now() WHERE document_id=:doc AND number=2"
            ),
            {"doc": doc},
        )
    drain()
    assert owner.put(
        policy, json={**PLAN, "renew": True, "revision": revision(owner, path)}
    ).is_success
    assert owner.get(path).json()["latest"]["error"] == "content_expired"
    assert owner.post(path + "/retry").is_success
    encode = embeddings.encode

    def during(
        db: Session,
        org_id: UUID,
        model: embeddings.Space,
        values: list[str],
        *,
        finish_read: bool = False,
        lane: provider_budget.Lane = "interactive",
    ) -> embeddings.Vectors:
        result = encode(db, org_id, model, values, finish_read=finish_read, lane=lane)
        elapse(doc)
        return result

    with patch.object(embeddings, "encode", during):
        drain()
    assert owner.get(path).status_code == 404
    assert owner.put(
        policy, json={**PLAN, "renew": True, "revision": revision(owner, path)}
    ).is_success
    assert owner.get(path).json()["published"] == 1
    assert owner.get(path).json()["latest"]["error"] == "content_expired"
    check = originals.Stored.check
    checked = False

    def expire_when_reading(original: originals.Stored) -> list[bytes]:
        nonlocal checked
        checked = True
        # Simulate the clock crossing the scheduled boundary while the
        # organization is locked during I/O.
        hashes = check(original)
        with engine.begin() as db:
            db.execute(
                text(
                    "UPDATE documents SET review_at=NULL,expires_at=clock_timestamp() WHERE id=:doc"
                ),
                {"doc": doc},
            )
        return hashes

    with patch.object(originals.Stored, "check", expire_when_reading):
        response = owner.get(path + "/versions/1/file")
        assert checked and response.status_code == 404
        assert response.json() == {"code": "not_found"}
        assert "Content-Disposition" not in response.headers


def test_reindex_ignores_expired_and_renewal_rebuilds_stale_profile(
    operator: TestClient,
) -> None:
    owner, org = organization(operator)
    expired = publish(owner, org, "Retired", b"PRIVATE RETIRED")
    current = publish(owner, org, "Public", b"CURRENT EDITION")
    drain()
    path = org + "/documents/" + expired
    elapse(expired)
    with engine.begin() as db:
        db.execute(
            text("UPDATE versions SET profile='retired' WHERE document_id=:doc"),
            {"doc": expired},
        )
    change = {"provider": None, "model": None, "reindex": True}
    assert owner.put(org + "/embeddings", json=change).is_success
    # The same exclusion applies to a local encoder and a remote provider.
    with patch.object(embeddings, "embed", wraps=embeddings.embed) as call:
        assert index_changes.process() and index_changes.process()
    assert call.call_count == 1 and call.call_args.args[-1] == ["CURRENT EDITION"]
    with engine.connect() as db:
        assert (
            db.scalar(
                text("SELECT profile FROM versions WHERE document_id=:doc"),
                {"doc": expired},
            )
            == "retired"
        )
    renewal = {**PLAN, "revision": revision(owner, path), "renew": True}
    assert owner.put(path + "/maintenance", json=renewal).is_success
    assert owner.get(path).json()["published"] is None
    assert owner.get(path + "/versions/1/file").status_code == 404
    drain()
    assert owner.get(path).json()["published"] == 2
    assert owner.get(path + "/versions/1/file").status_code == 404
    assert owner.get(path + "/versions/2/file").content == b"PRIVATE RETIRED"
    assert owner.get(org + "/documents/" + current).json()["published"] == 1


def test_transfer_keeps_deadlines_without_contact_disclosure(
    operator: TestClient,
) -> None:
    owner, org = organization(operator)
    author = add(owner, org)
    root = create(owner, org, "branches", "HQ")
    team = create(owner, org, "teams", "Atlas", root)
    assign(owner, org, owner, [team], role="owner")
    assign(owner, org, author, [], common=True)
    doc = publish(owner, org, "Manual", b"Procedure")
    drain()
    path = org + "/documents/" + doc
    policy = path + "/maintenance"
    plan = {
        **PLAN,
        "steward_id": profile(author)["id"],
        "revision": revision(author, path),
    }
    assert author.put(policy, json=plan).is_success
    checked = author.post(
        policy + "/confirm",
        json={
            "review_at": None,
            "revision": revision(author, path),
            "expected_version": 1,
        },
    ).json()
    assert checked["reviewed_by"] == checked["steward"]
    move = {
        "source": {"document_ids": [doc]},
        "destination": {"folder_id": None, "team_id": team},
    }
    preview = owner.post(org + "/library/moves/preview", json=move).json()
    assert owner.post(
        org + "/library/moves", json={**move, "confirmation": preview["confirmation"]}
    ).is_success
    after = owner.get(policy).json()
    assert (
        after["expires_at"] == PLAN["expires_at"]
        and after["steward"] is after["reviewed_by"] is None
    )
    assert after["reviewed_version"] is None and after["reviewed_at"] is None
    assert author.get(policy).status_code == 404
    assert (
        owner.put(policy, json={**PLAN, "revision": checked["revision"]}).status_code
        == 409
    )
    archive = org + "/library/archive"
    assert owner.put(archive, json={"document_ids": [doc], "archived": True}).is_success
    elapse(doc)
    assert owner.get(org + "/documents?archived=true").json()["total"] == 0
    assert (
        owner.put(archive, json={"document_ids": [doc], "archived": False}).status_code
        == 404
    )
    assert owner.put(
        policy, json={**PLAN, "revision": revision(owner, path), "renew": True}
    ).is_success
    assert owner.get(path).status_code == 404
    assert owner.put(
        archive, json={"document_ids": [doc], "archived": False}
    ).is_success
    assert owner.get(path).json()["published"] == 1
