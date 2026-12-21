"""Private suites exercise the same pgvector, generation and research paths as chat."""

import json
from collections import Counter
from string import ascii_uppercase
from typing import Any
from unittest.mock import patch
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from service import (
    assistant,
    embeddings,
    generation,
    research,
    research_plan,
    retrieval,
)
from service import evaluation_models as m
from service import evaluation_worker as worker
from service import schemas as s
from service.db import engine
from service.errors import Problem
from tests import fixtures
from tests.test_access import add, client, create, organization, profile
from tests.test_knowledge import assign, configured, drain, publish

PLAN = {
    "title": "Atlas",
    "language": "fr",
    "total": 4,
    "direct": 1,
    "reasoning": 1,
    "abstention": 1,
    "multi": 1,
}


@pytest.fixture(autouse=True)
def deterministic(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(embeddings, "remote", fixtures.vectors)
    monkeypatch.setattr(generation, "request_provider", fixtures.reply)


def permission(user: str, active: bool) -> None:
    with engine.begin() as conn:
        conn.execute(
            text("UPDATE users SET operator=:active WHERE id=:id"),
            {"id": user, "active": active},
        )


def set_owner_role(user: str, org: str, role: str) -> None:
    with engine.begin() as conn:
        conn.execute(
            text(
                "UPDATE memberships SET role=:role WHERE user_id=:user AND org_id=:org"
            ),
            {"role": role, "user": user, "org": org.rsplit("/", 1)[1]},
        )


def setup(operator: TestClient) -> tuple[TestClient, str, str]:
    owner, org = organization(operator)
    assert not profile(owner)["operator"]
    configured(owner, org, "fixture")
    doc = publish(owner, org, "Support", b"Support P1 response time 15 minutes.")
    publish(owner, org, "Escalation", b"Escalation P1 response time 15 minutes.")
    drain()
    return owner, org, doc


def ready() -> None:
    with engine.begin() as conn:
        conn.execute(
            text(
                "UPDATE evaluation_jobs SET available=now() WHERE status='running' AND lease IS NULL"
            )
        )


def complete(c: TestClient, path: str, job: str) -> dict[str, Any]:
    for _ in range(24):
        ready()
        worker.process()
        research.process()
        report = c.get(path + "/jobs/" + job).json()
        if report["job"]["status"] != "running":
            assert report["job"]["status"] == "completed", report["job"]
            return dict(report)
    pytest.fail("No completion")


def test_generate_replay_score_and_revoke(operator: TestClient) -> None:
    owner, org, doc = setup(operator)
    url = org + "/evaluations"
    for invalid in (
        {"total": 200},
        {"multi": 0},
        {"direct": 2},
        {"complex": 0},
        {"reasoning": -1, "multi": 3},
        {"direct": True},
    ):
        assert owner.post(url, json=PLAN | invalid).status_code == 422
    assert owner.get(url).status_code == 200
    response = owner.post(url, json=PLAN)
    assert response.status_code == 201, response.text
    entry = response.json()
    path = url + "/" + entry["id"]
    assert owner.get(path).status_code == 409
    job = path + "/jobs/" + entry["jobs"][0]["id"]
    assert owner.post(job + "/stop").json()["job"]["status"] == "stopped"
    assert owner.post(job + "/resume").json()["status"] == "running"
    complete(owner, path, entry["jobs"][0]["id"])
    payload = owner.get(path).json()
    assert payload["corpus"]["document_count"] == 2
    assert payload["summary"] == {
        "total": 4,
        "direct": 1,
        "multi": 1,
        "reasoning": 1,
        "abstention": 1,
    }
    assert set(payload["documents"][doc]) == {"title", "sha256", "version"}
    assert len(payload["questions"]) == 4
    assert {q["task"] for q in payload["questions"]} == {
        "retrieval",
        "retrieval_reasoning",
        "abstention",
    }
    assert sum(q["difficulty"] == "complex" for q in payload["questions"]) == 2
    assert sum(q["document_scope"] == "multi" for q in payload["questions"]) == 1
    assert all(r["quote"] for q in payload["questions"] for r in q["references"])
    assert owner.post(url + "/import", json=payload).status_code == 201
    assert (
        owner.post(
            url + "/import", json=payload | {"questions": payload["questions"] * 2}
        ).status_code
        == 422
    )
    payload["questions"][0]["references"][0]["quote"] = "invented"
    assert owner.post(url + "/import", json=payload).status_code == 422
    payload["documents"][doc]["sha256"] = "0" * 64
    assert owner.post(url + "/import", json=payload).status_code == 409
    for mode in ("fast", "auto", "deep_think"):
        run = owner.post(path + "/jobs", json={"mode": mode, "label": mode}).json()
        assert (
            owner.post(path + "/jobs", json={"mode": mode, "label": mode}).status_code
            == 409
        )
        report = complete(owner, path, run["id"])
        assert report["job"]["processed"] == 4 and report["job"]["errors"] == 0, report
        if mode == "fast":
            assert report["job"]["correct"] == 4, report
        else:
            assert report["job"]["correct"] >= 2, report
        for result in report["results"]:
            q = next(
                q for q in payload["questions"] if q["id"] == result["question_id"]
            )
            count = len(q["expected_document_ids"])
            assert result["retrieval"] == (
                {
                    "documents_expected": count,
                    "documents_found": count,
                    "passages_expected": count,
                    "passages_found": count,
                }
                if count
                else None
            )
        assert owner.get(org + "/conversations").json() == []
    assert (
        len(next(e for e in owner.get(url).json() if e["id"] == entry["id"])["jobs"])
        == 4
    )
    job = path + "/jobs/" + run["id"]
    q = next(r for r in report["results"] if r["correct"])
    review = {"question_id": q["question_id"], "correct": False}
    assert (
        owner.put(job + "/review", json=review).json()["job"]["correct"]
        == report["job"]["correct"] - 1
    )
    assert (
        owner.put(job + "/review", json=review | {"correct": None}).json()["job"][
            "correct"
        ]
        == report["job"]["correct"]
    )
    other_owner, _ = organization(operator)
    peer = add(owner, org)
    permission(profile(peer)["id"], True)
    assert peer.get(url).json() == []
    for other in (peer, other_owner):
        assert other.get(path).status_code == 404
        assert other.get(job).status_code == 404
        assert other.delete(path).status_code == 404
    assert owner.get("/docs/technique").status_code == 404
    set_owner_role(profile(owner)["id"], org, "admin")
    for endpoint in (url, path, job):
        assert owner.get(endpoint).status_code == 404
    assert owner.put(job + "/review", json=review).status_code == 404
    set_owner_role(profile(owner)["id"], org, "owner")
    assert owner.delete(org + "/documents/" + doc).is_success
    assert owner.get(url).json() == [] and owner.get(job).status_code == 404
    with engine.connect() as conn:
        assert not conn.scalar(
            text("SELECT 1 FROM evaluation_sets WHERE id=:id"), {"id": entry["id"]}
        )


def test_scope_and_cancellation(operator: TestClient) -> None:
    owner, org = organization(operator)
    member = add(owner, org)
    admin = add(owner, org, "admin")
    url = org + "/evaluations"
    assert client().get(url).status_code == 401
    for person in (member, admin, operator):
        assert person.get(url).status_code == 404
        assert person.post(url, json=PLAN).status_code == 404
    permission(profile(member)["id"], True)
    configured(owner, org, "fixture")
    team = create(owner, org, "teams", "QA", create(owner, org, "branches", "Ops"))
    publish(owner, org, "Internal", b"P1 15 minutes.")
    assign(owner, org, admin, [team])
    publish(admin, org, "Restricted", b"P1 90 minutes.", team_id=team)
    drain()
    # Neither the owner nor the operator inherits the team's publications.
    assert owner.post(url, json=PLAN).status_code == 409
    assert member.post(url, json=PLAN).status_code == 409
    assign(owner, org, member, [team])
    entry = member.post(url, json=PLAN).json()
    path = url + "/" + entry["id"]
    job = path + "/jobs/" + entry["jobs"][0]["id"]
    assert member.post(job + "/stop").json()["job"]["status"] == "stopped"
    assert not worker.process()
    assert member.post(job + "/resume").json()["status"] == "running"
    assert worker.process()
    assert member.post(job + "/stop").json()["job"]["processed"] == 1
    assert member.post(job + "/resume").status_code == 200
    complete(member, path, entry["jobs"][0]["id"])
    assert member.delete(path).is_success
    item = member.post(url, json=PLAN).json()
    assign(owner, org, member, [])
    assert worker.process()
    assert member.get(url).json() == []
    assert member.get(url + "/" + item["id"]).status_code == 404


def test_invalid_evidence_never_published(
    operator: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    owner, org, _ = setup(operator)
    url = org + "/evaluations"
    row = owner.post(url, json=PLAN).json()

    def bad(*args: object, **kwargs: object) -> str:
        return json.dumps(
            {
                "question": "Invented?",
                "content": "15",
                "format": "short",
                "evidence": ["fabricated"],
            }
        )

    monkeypatch.setattr(generation, "complete", bad)
    for _ in range(worker.AUTHOR_ATTEMPTS):
        ready()
        assert worker.process()
    job = owner.get(url).json()[0]["jobs"][0]
    assert job["status"] == "failed" and job["error"] == "evaluation_evidence"
    assert job["processed"] == 0 and not worker.process()
    assert owner.get(url + "/" + row["id"]).status_code == 409


def test_generate_exactly_200_and_round_trip(
    operator: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    owner, org, _ = setup(operator)
    url = org + "/evaluations"
    counts = {"direct": 65, "multi": 50, "reasoning": 45, "abstention": 40}
    plan = PLAN | counts | {"total": 200}
    prompts: list[str] = []
    rejected: list[str] = []

    def synthetic(
        db: object, org: object, system: str, prompt: str, *, max_tokens: int
    ) -> str:
        data = json.loads(prompt)
        if system == worker.VALIDATE:
            return json.dumps({"valid": True, "required_for_answer": [True, True]})
        if len(prompts) == 32 and len(rejected) < 3:
            rejected.append(data["task"])
            return json.dumps(
                {
                    "question": "Case 33?",
                    "content": "15 minutes",
                    "format": "short",
                    "evidence": ["invented" for _ in data["sources"]],
                }
            )
        prompts.append(data["task"])
        a, b = divmod(len(prompts), 26)
        return json.dumps(
            {
                "question": f"Case {ascii_uppercase[a]}{ascii_uppercase[b]}?",
                "content": "Unknown" if data["task"] == "abstention" else "15 minutes",
                "detail_query": "director",
                "format": "short",
                "evidence": [next(iter(v["excerpts"])) for v in data["sources"]],
            }
        )

    monkeypatch.setattr(generation, "complete", synthetic)
    entry = owner.post(url, json=plan).json()
    path = url + "/" + entry["id"]
    job = path + "/jobs/" + entry["jobs"][0]["id"]
    for i in range(200):
        if i == 32:
            for _ in range(3):
                assert worker.process()
                ready()
            state = owner.get(job).json()["job"]
            assert state["processed"] == i and state["status"] == "running"
            assert owner.get(path).status_code == 409
        if i == 73:
            assert owner.post(job + "/stop").json()["job"]["processed"] == i
            assert owner.post(job + "/resume").is_success
        assert worker.process()
    assert owner.get(job).json()["job"]["status"] == "completed"
    assert rejected == [prompts[32]] * 3
    assert Counter(prompts) == counts
    payload = owner.get(path).json()
    assert payload["summary"] == {"total": 200, **counts}
    questions = payload["questions"]
    assert len({q["question"] for q in questions}) == 200
    assert Counter(
        (q["task"], q["difficulty"], q["document_scope"]) for q in questions
    ) == {
        ("retrieval", "easy", "single"): 65,
        ("retrieval", "complex", "multi"): 50,
        ("retrieval_reasoning", "complex", "single"): 45,
        ("abstention", "easy", "single"): 40,
    }
    for q, kind in zip(questions, prompts, strict=True):
        assert len({r["document_id"] for r in q["references"]}) == (
            2 if kind == "multi" else 1
        )
        assert q["answerable"] == (kind != "abstention")
    assert owner.post(url + "/import", json=payload).json()["plan"] == plan


def test_overlapping_legacy_set_and_import(operator: TestClient) -> None:
    owner, org, _ = setup(operator)
    url = org + "/evaluations"
    entry = owner.post(url, json=PLAN).json()
    path = url + "/" + entry["id"]
    complete(owner, path, entry["jobs"][0]["id"])
    payload = owner.get(path).json()
    questions = payload["questions"]
    multi = next(q for q in questions if q["document_scope"] == "multi")
    multi["task"] = "retrieval_reasoning"
    negative = next(q for q in questions if not q["answerable"])
    negative.update(document_scope="multi", references=multi["references"])
    legacy = {
        "title": "Atlas",
        "language": "fr",
        "total": 4,
        "retrieval": 1,
        "retrieval_reasoning": 2,
        "multi": 2,
        "complex": 2,
        "abstention": 1,
    }
    with engine.begin() as conn:
        conn.execute(
            text(
                "UPDATE evaluation_sets SET plan=CAST(:plan AS jsonb), questions=CAST(:questions AS jsonb) WHERE id=:id"
            ),
            {
                "plan": json.dumps(legacy),
                "questions": json.dumps(questions),
                "id": entry["id"],
            },
        )
    assert owner.get(url).json()[0]["plan"] == PLAN
    assert owner.get(path).json()["questions"] == questions
    payload["summary"] = {"task": {"retrieval_reasoning": 2}}
    assert owner.post(url + "/import", json=payload).json()["plan"] == PLAN


def test_error_is_never_an_abstention_and_new_publication_blocks_replay(
    operator: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    owner, org, _ = setup(operator)
    url = org + "/evaluations"
    negative = PLAN | {
        "total": 1,
        "direct": 0,
        "reasoning": 0,
        "multi": 0,
    }
    suite = owner.post(url, json=negative).json()
    path = url + "/" + suite["id"]
    complete(owner, path, suite["jobs"][0]["id"])
    run = {"label": "Baseline", "mode": "fast"}
    job = owner.post(path + "/jobs", json=run).json()

    def unavailable(*args: object, **kwargs: object) -> str:
        raise Problem("provider_failed", 502)

    monkeypatch.setattr(worker, "answer", unavailable)
    outcome = complete(owner, path, job["id"])
    assert outcome["job"]["correct"] == 0 and outcome["job"]["errors"] == 1
    assert outcome["results"][0]["abstained"] is False
    assert outcome["results"][0]["error_stage"] == "answer"
    assert outcome["results"][0]["retrieval"] is None
    review = {"question_id": "Q001", "correct": True}
    assert (
        owner.put(path + "/jobs/" + job["id"] + "/review", json=review).status_code
        == 422
    )
    publish(owner, org, "Third publication", b"P1 27 minutes.")
    drain()
    assert owner.get(url).json()[0]["compatible"] is False
    response = owner.post(path + "/jobs", json=run)
    assert (
        response.status_code == 409 and response.json()["code"] == "evaluation_changed"
    )
    assert owner.get(path + "/jobs/" + job["id"]).is_success


@pytest.mark.parametrize("as_owner", [True, False])
def test_revoking_evaluation_access_during_a_model_call_discards_the_result(
    operator: TestClient, monkeypatch: pytest.MonkeyPatch, as_owner: bool
) -> None:
    owner, org, _ = setup(operator)
    creator = owner if as_owner else add(owner, org)
    user = profile(creator)["id"]

    def grant(allowed: bool) -> None:
        if as_owner:
            set_owner_role(user, org, "owner" if allowed else "admin")
        else:
            permission(user, allowed)

    grant(True)
    url = org + "/evaluations"
    entry = creator.post(url, json=PLAN).json()
    send = generation.complete

    def revoke(*args: Any, **kwargs: Any) -> str:
        value = send(*args, **kwargs)
        grant(False)
        return value

    monkeypatch.setattr(generation, "complete", revoke)
    assert worker.process()
    assert creator.get(url).status_code == 404
    grant(True)
    result = creator.get(url).json()[0]
    assert result["id"] == entry["id"] and result["size"] == 0
    assert result["jobs"][0]["status"] == "failed"


def test_retry_preserves_progress_and_resolves_only_supplied_evidence(
    operator: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    owner, org, _ = setup(operator)
    url = org + "/evaluations"
    plan = PLAN | {"total": 2, "multi": 2, "direct": 0, "reasoning": 0, "abstention": 0}
    entry = owner.post(url, json=plan).json()
    path = url + "/" + entry["id"]
    job = path + "/jobs/" + entry["jobs"][0]["id"]
    assert worker.process()
    calls: list[dict[str, Any]] = []

    def interrupted(
        db: object, org: object, system: str, prompt: str, *, max_tokens: int
    ) -> str:
        if system == worker.VALIDATE:
            return json.dumps({"valid": True, "required_for_answer": [True, True]})
        data = json.loads(prompt)
        calls.append(data)
        attempt = data["attempt"]
        if attempt == 1:
            raise Problem("provider_limit", 424)
        if attempt == 2:
            raise Problem("provider_failed", 502)
        if attempt == 3:
            return '{"question":'
        return json.dumps(
            {
                "question": data["avoid"][0].upper()
                if attempt == 4
                else "Which procedures?",
                "content": "Support and escalation",
                "format": "short",
                "evidence": {5: ["A1", "A1"], 6: ["B1"], 7: ["A1", "B99"]}.get(
                    attempt, ["B1", "A1"]
                ),
            }
        )

    monkeypatch.setattr(generation, "complete", interrupted)
    for expected in [61, 4, 8, 2, 2, 2, 2]:
        assert worker.process()
        with engine.connect() as conn:
            delay = conn.scalar(
                text(
                    "SELECT extract(epoch FROM available-clock_timestamp()) FROM evaluation_jobs WHERE id=:job AND lease IS NULL"
                ),
                {"job": entry["jobs"][0]["id"]},
            )
        assert expected - 2 < delay <= expected
        state = owner.get(job).json()["job"]
        assert state["status"] == "running" and state["processed"] == 1
        assert state["error"] is None
        assert owner.get(path).status_code == 409
        ready()
    assert worker.process()
    assert [attempt["attempt"] for attempt in calls] == list(range(1, 9))
    assert calls[0]["sources"][0]["title"] != calls[1]["sources"][0]["title"]
    assert all(attempt["task"] == "multi" for attempt in calls)
    payload = owner.get(path).json()
    assert [q["id"] for q in payload["questions"]] == ["Q001", "Q002"]
    for ref in payload["questions"][1]["references"]:
        title = payload["documents"][ref["document_id"]]["title"]
        assert ref["quote"] == title + " P1 response time 15 minutes."
    assert owner.post(url + "/import", json=payload).status_code == 201


def test_resume_previous_generation_but_never_mix_run_builds(
    operator: TestClient,
) -> None:
    owner, org, _ = setup(operator)
    url = org + "/evaluations"
    entry = owner.post(url, json=PLAN).json()
    path = url + "/" + entry["id"]
    original = entry["jobs"][0]
    job = path + "/jobs/" + original["id"]
    assert worker.process()

    def interrupt(job_id: str, **changes: str) -> None:
        with engine.begin() as conn:
            conn.execute(
                text("""UPDATE evaluation_jobs SET status='failed', error='evaluation_evidence',
                config=CAST(:config AS jsonb) WHERE id=:id"""),
                {"id": job_id, "config": json.dumps(original["config"] | changes)},
            )

    previous = "5fb0188ae108"
    for change in ({"build": "unknown"}, {"build": previous, "model": "other"}):
        interrupt(original["id"], **change)
        assert owner.post(job + "/resume").json()["code"] == "evaluation_changed"
    interrupt(original["id"], build=previous)
    with engine.connect() as conn:
        first = conn.scalar(
            text("SELECT questions->0 FROM evaluation_sets WHERE id=:id"),
            {"id": entry["id"]},
        )
    resumed = owner.post(job + "/resume").json()
    assert resumed["processed"] == 1 and resumed["config"] == original["config"]
    complete(owner, path, original["id"])
    payload = owner.get(path).json()
    assert len(payload["questions"]) == 4 and payload["questions"][0] == first
    run = owner.post(
        path + "/jobs", json={"label": PLAN["title"], "mode": "fast"}
    ).json()
    interrupt(run["id"], build=previous)
    assert (
        owner.post(path + "/jobs/" + run["id"] + "/resume").json()["code"]
        == "evaluation_changed"
    )


@pytest.mark.parametrize(
    "reason", ["key_refused", "provider_quota", "revoked", "stopped"]
)
def test_generation_stops_without_another_call(
    operator: TestClient, monkeypatch: pytest.MonkeyPatch, reason: str
) -> None:
    owner, org, _ = setup(operator)
    url = org + "/evaluations"
    entry = owner.post(url, json=PLAN).json()
    job = url + "/" + entry["id"] + "/jobs/" + entry["jobs"][0]["id"]
    calls = 0

    def fail(*args: object, **kwargs: object) -> str:
        nonlocal calls
        calls += 1
        raise Problem("rate_limit" if reason in ("revoked", "stopped") else reason, 429)

    monkeypatch.setattr(generation, "complete", fail)
    assert worker.process()
    if reason == "revoked":
        user = profile(owner)["id"]
        set_owner_role(user, org, "admin")
        ready()
        assert worker.process()
        set_owner_role(user, org, "owner")
    elif reason == "stopped":
        assert owner.post(job + "/stop").is_success
    ready()
    assert not worker.process() and calls == 1
    state = owner.get(job).json()["job"]
    assert state["status"] == ("stopped" if reason == "stopped" else "failed")
    assert state["processed"] == 0
    if reason in ("key_refused", "provider_quota"):
        assert state["error"] == reason


def test_evidence_keeps_original_characters_and_bounds() -> None:
    first = "Procédure d’astreinte\u00a0: délai de 15\u202fmin. " * 16
    body = first + "\nSuite\n" + "X" * 1700
    choices = worker.excerpts(body, "A")
    assert choices["A1"] == first + "\nSuite"
    assert all(0 < len(value) <= 800 and value in body for value in choices.values())
    assert "".join("".join(choices.values()).split()) == "".join(body.split())
    with pytest.raises(Problem, match="evaluation_evidence"):
        worker.excerpts(" \t", "A")


def test_grade_checks_reference_text_without_hidden_format(
    operator: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    owner, org, _ = setup(operator)
    url = org + "/evaluations"
    entry = owner.post(
        url, json=PLAN | {"total": 1, "reasoning": 0, "abstention": 0, "multi": 0}
    ).json()
    path = url + "/" + entry["id"]
    complete(owner, path, entry["jobs"][0]["id"])
    payload = owner.get(path).json()
    q = payload["questions"][0]
    q["expected_answer"]["format"] = "One bare integer without units or citations"
    q["expected_answer"]["content"] = "The response time in the excerpt"
    path = url + "/" + owner.post(url + "/import", json=payload).json()["id"]
    original = generation.complete
    calls: list[dict[str, Any]] = []

    def spy(*args: Any, **kwargs: Any) -> str:
        data = json.loads(args[3])
        if args[2] == worker.JUDGE:
            calls.append(data)
            return json.dumps(
                {"correct": True, "format_ok": False, "feedback": "Covered"}
            )
        assert "criteria" not in data and "reference_evidence" not in data
        return original(*args, **kwargs)

    monkeypatch.setattr(generation, "complete", spy)
    job = owner.post(path + "/jobs", json={"mode": "fast", "label": "Test"}).json()
    result = complete(owner, path, job["id"])["results"][0]
    assert result["correct"] and not result["format_ok"]
    assert calls and "format" not in calls[0]["criteria"]
    assert q["references"][0]["quote"] in calls[0]["reference_evidence"]
    assert "15 minutes" in str(calls[0]["cited_evidence"])
    assert "section" in calls[0]["cited_evidence"][0]
    assert "ranked" not in calls[0] and "retrieval" not in calls[0]


@pytest.mark.parametrize(
    "prompt",
    [
        "Cherche dans 2 docs les délais d’escalade et de prise en charge.",
        "Selon les deux extraits, quels délais pour un P1 ?",
        "Look in both documents for the two response times.",
        "What do the two sources say about escalation?",
    ],
)
def test_reject_meta_question(
    operator: TestClient, monkeypatch: pytest.MonkeyPatch, prompt: str
) -> None:
    owner, org, _ = setup(operator)
    url = org + "/evaluations"
    entry = owner.post(
        url, json=PLAN | {"total": 1, "direct": 0, "reasoning": 0, "abstention": 0}
    ).json()
    path = url + "/" + entry["id"]
    original = generation.complete

    def forced(*args: Any, **kwargs: Any) -> str:
        raw = original(*args, **kwargs)
        if args[2] == worker.AUTHOR:
            return json.dumps(json.loads(raw) | {"question": prompt})
        return raw

    monkeypatch.setattr(generation, "complete", forced)
    assert worker.process()
    report = owner.get(path + "/jobs/" + entry["jobs"][0]["id"]).json()["job"]
    assert report["processed"] == 0 and report["status"] == "running"
    assert owner.post(path + "/jobs/" + entry["jobs"][0]["id"] + "/stop").is_success


@pytest.mark.parametrize("kind", ["direct", "reasoning", "multi", "abstention"])
def test_failed_editorial_review_cannot_publish(
    operator: TestClient, monkeypatch: pytest.MonkeyPatch, kind: str
) -> None:
    owner, org, _ = setup(operator)
    url = org + "/evaluations"
    counts = {k: int(kind == k) for k in ("direct", "reasoning", "multi", "abstention")}
    entry = owner.post(url, json=PLAN | counts | {"total": 1}).raise_for_status().json()
    path = url + "/" + entry["id"]
    original = generation.complete
    seen = []

    def reject(*args: Any, **kwargs: Any) -> str:
        if args[2] == worker.VALIDATE:
            data = json.loads(args[3])
            assert data["language"] == "fr"
            assert data["task"] == kind and len(data["evidence"]) == (
                2 if kind == "multi" else 1
            )
            assert isinstance(data["search_results"], list)
            if kind != "abstention":
                assert not data["search_results"]
            seen.append(data["task"])
            return '{"valid":false}'
        return original(*args, **kwargs)

    monkeypatch.setattr(generation, "complete", reject)
    assert worker.process()
    assert seen == [kind]
    report = owner.get(path + "/jobs/" + entry["jobs"][0]["id"]).json()["job"]
    assert report["processed"] == 0 and report["status"] == "running"
    assert owner.post(path + "/jobs/" + entry["jobs"][0]["id"] + "/stop").is_success


def test_author_checks_operands_even_after_editorial_approval(
    operator: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    owner, org = organization(operator)
    configured(owner, org, "fixture")
    publish(
        owner,
        org,
        "Expédition",
        b"Le lot TE-26 comprend quatre colis de 25 kg chacun. Le trajet dure sept jours.",
    )
    drain()
    url = org + "/evaluations"
    entry = owner.post(
        url, json=PLAN | {"total": 1, "direct": 0, "multi": 0, "abstention": 0}
    ).json()
    path = url + "/" + entry["id"]
    job = path + "/jobs/" + entry["jobs"][0]["id"]
    question = "Combien pèse au total le lot TE-26 ?"
    cases = [
        ("Combien pèsent les cinq colis du lot TE-26 ?", "125 kg"),
        ("Quel poids pour le lot TE-27 ?", "100 kg"),
        ("Le lot TE-26 dépasse-t-il 7 kg ?", "Oui."),
        (question, "125 kg pour cinq colis."),
        (question, "110 kg."),
        (question, "100 kg."),
    ]
    reviews: list[int] = []

    def propose(*args: Any, **kwargs: Any) -> str:
        if args[2] == worker.AUTHOR:
            prompt, answer = cases[index]
            return json.dumps(
                {
                    "question": prompt,
                    "content": answer,
                    "format": "Court",
                    "evidence": ["A1"],
                }
            )
        assert args[2] == worker.VALIDATE
        reviews.append(index)
        if index < 3:
            return '{"valid":true}'
        return json.dumps(
            {
                "valid": True,
                "calculations": [
                    {
                        "left": "25 kg",
                        "operation": "multiply",
                        "right": "5" if index == 3 else "4",
                    }
                ],
            }
        )

    monkeypatch.setattr(generation, "complete", propose)
    for index in range(len(cases)):
        ready()
        assert worker.process()
        assert owner.get(job).json()["job"]["processed"] == int(index == len(cases) - 1)
    assert reviews == [3, 4, 5]
    saved = owner.get(path).json()["questions"][0]
    assert saved["expected_answer"]["content"] == "100 kg."
    assert "calculations" not in saved


def test_multi_requires_two_indispensable_facts(
    operator: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    owner, org, _ = setup(operator)
    url = org + "/evaluations"
    entry = owner.post(
        url,
        json=PLAN
        | {"language": "en", "total": 1, "direct": 0, "reasoning": 0, "abstention": 0},
    ).json()
    path = url + "/" + entry["id"]
    job = path + "/jobs/" + entry["jobs"][0]["id"]
    original = generation.complete
    decisions: list[dict[str, object]] = [
        {},
        {"required_for_answer": [True]},
        {"required_for_answer": [True, False]},
        {"required_for_answer": [False, True]},
        {"required_for_answer": [False, False]},
        {"required_for_answer": [1, 1]},
        {"required_for_answer": [True, True]},
    ]

    def propose(*args: Any, **kwargs: Any) -> str:
        if args[2] == worker.VALIDATE:
            return json.dumps({"valid": True, **decision})
        return original(*args, **kwargs)

    monkeypatch.setattr(generation, "complete", propose)
    for index, decision in enumerate(decisions):
        ready()
        assert worker.process()
        assert owner.get(job).json()["job"]["processed"] == int(
            index == len(decisions) - 1
        )
    assert owner.get(path).json()["questions"][0]["document_scope"] == "multi"


def test_author_can_pick_one_related_pair_without_adding_context(
    operator: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    owner, org = organization(operator)
    configured(owner, org, "fixture")
    for location, unit in (
        ("Coast", "kg"),
        ("Harbor", "kg"),
        ("Forest", "km"),
        ("Hills", "km"),
    ):
        # Repeated procedures in a single manual must not take all five slots.
        body = (
            f"The {location} service limit is 24 {unit}. "
            "A separate rule applies to express orders.\n\n"
        ) * 7
        publish(owner, org, location, body.encode())
    drain()
    url = org + "/evaluations"
    entry = owner.post(
        url,
        json=PLAN
        | {"language": "en", "total": 1, "direct": 0, "reasoning": 0, "abstention": 0},
    ).json()
    path = url + "/" + entry["id"]
    job = path + "/jobs/" + entry["jobs"][0]["id"]
    options: list[dict[str, Any]] = []
    checked: list[str] = []

    def propose(*args: Any, **kwargs: Any) -> str:
        data = json.loads(args[3])
        if args[2] == worker.AUTHOR:
            options[:] = data["sources"]
            left, right = (source["title"] for source in options[-2:])
            return json.dumps(
                {
                    "question": f"Do {left} and {right} impose the same service limit?",
                    "content": "The limits match.",
                    "format": "Short",
                    "evidence": labels,
                }
            )
        assert args[2] == worker.VALIDATE
        checked.extend(data["evidence"])
        return '{"valid":true,"required_for_answer":[true,true]}'

    monkeypatch.setattr(generation, "complete", propose)
    for labels in (["A1", "A2"], ["B1", "D99"], ["D1", "C1"]):
        ready()
        assert worker.process()
        assert len(options) == 4
        assert (
            sum(
                len(excerpt)
                for source in options
                for excerpt in source["excerpts"].values()
            )
            <= 6800
        )
        assert owner.get(job).json()["job"]["processed"] == int(labels == ["D1", "C1"])
    matching = ({"Coast", "Harbor"}, {"Forest", "Hills"})
    assert {s["title"] for s in options[:2]} in matching
    assert checked == [options[2]["excerpts"]["C1"], options[3]["excerpts"]["D1"]]
    saved = owner.get(path).json()
    question = saved["questions"][0]
    assert {
        saved["documents"][key]["title"] for key in question["expected_document_ids"]
    } == {s["title"] for s in options[2:]}
    assert [r["quote"] for r in question["references"]] == checked
    assert owner.post(url + "/import", json=saved).status_code == 201


@pytest.mark.parametrize("revoke", [False, True])
def test_abstention_searches_for_the_missing_role_in_the_same_publication(
    operator: TestClient, monkeypatch: pytest.MonkeyPatch, revoke: bool
) -> None:
    owner, org = organization(operator)
    configured(owner, org, "fixture")
    introduction = (
        "The Echo submarine will undergo corrosion testing in a salt chamber. "
        "Testing is mandatory before the first departure from the shipyard."
    )
    appointment = "Laboratory manager responsible for the test: Sam Avery."
    sections = [
        introduction,
        *(
            f"Echo submarine corrosion testing, phase {i}: surface preparation."
            for i in range(12)
        ),
        appointment,
    ]
    document = publish(owner, org, "Shipyard", "\n\n".join(sections).encode(), "md")
    other, elsewhere = organization(operator)
    publish(other, elsewhere, "Shipyard", b"Laboratory manager: PRIVATE.")
    drain()
    question = "Who oversees the corrosion testing of the Echo submarine?"
    broad = (
        owner.post(org + "/search", json={"question": question})
        .raise_for_status()
        .json()
    )
    assert len(broad) == 8 and all(appointment not in p["body"] for p in broad)
    url = org + "/evaluations"
    entry = owner.post(
        url,
        json=PLAN
        | {"language": "en", "total": 1, "direct": 0, "reasoning": 0, "multi": 0},
    ).json()
    path = url + "/" + entry["id"]
    job = path + "/jobs/" + entry["jobs"][0]["id"]
    seen: list[str] = []
    encoded: list[str] = []
    focused: list[s.Search] = []
    search = retrieval.search
    user = profile(owner)["id"]

    def observe(*args: Any, **kwargs: Any) -> list[s.Passage]:
        passages = search(*args, **kwargs)
        if kwargs.get("hybrid") is False:
            focused.append(args[2])
            if revoke:
                set_owner_role(user, org, "admin")
        return passages

    def encode(model: str, inputs: list[str]) -> list[list[float]]:
        encoded.extend(inputs)
        return fixtures.vectors(model, inputs)

    def propose(*args: Any, **kwargs: Any) -> str:
        data = json.loads(args[3])
        if args[2] == worker.AUTHOR:
            assert data["sources"][0]["excerpts"]["A1"] == introduction
            return json.dumps(
                {
                    "question": question,
                    "content": "The person in charge is unknown.",
                    "format": "Short",
                    "evidence": ["A1"],
                    "detail_query": "laboratory manager",
                }
            )
        assert args[2] == worker.VALIDATE
        assert data["language"] == "en"
        seen.extend(data["search_results"])
        return json.dumps({"valid": appointment not in seen})

    monkeypatch.setattr(retrieval, "search", observe)
    monkeypatch.setattr(embeddings, "remote", encode)
    monkeypatch.setattr(generation, "complete", propose)
    assert worker.process()
    assert encoded == [question]
    assert len(focused) == 1 and focused[0].document_ids
    assert [str(key) for key in focused[0].document_ids] == [document]
    if revoke:
        assert seen == [] and owner.get(job).status_code == 404
        set_owner_role(user, org, "owner")
        assert owner.get(job).json()["job"]["status"] == "failed"
        return
    assert appointment in seen and any("Echo submarine" in body for body in seen)
    assert len(seen) <= 8 and all(
        len(body) <= 1200 and "PRIVATE" not in body for body in seen
    )
    assert owner.get(job).json()["job"]["processed"] == 0
    assert owner.post(job + "/stop").is_success


@pytest.mark.parametrize(
    ("question", "answer", "accepted"),
    [
        (
            "Pour TMP-42, pouvons-nous livrer au quai avant sa fermeture ?",
            "Oui.",
            False,
        ),
        ("Can the shipment in flo-18 reach the loading bay in time?", "Yes.", False),
        ("La livraison TMP‑42 arrivera-t-elle à temps au quai ?", "Oui.", False),
        ("Will the shipment reach the dock in time?", "Yes, per FLO-18.", False),
        ("Will shipment TRK-42 reach the dock in time?", "Yes, at 17:00.", True),
    ],
)
def test_author_avoids_publication_labels_before_review(
    operator: TestClient,
    monkeypatch: pytest.MonkeyPatch,
    question: str,
    answer: str,
    accepted: bool,
) -> None:
    owner, org = organization(operator)
    configured(owner, org, "fixture")
    publish(
        owner, org, "TMP-42 · Shipping TRK-42", b"Shipment TRK-42 arrives at 17:00."
    )
    publish(owner, org, "FLO-18 · Dock", b"The loading bay closes at 18:00.")
    drain()
    url = org + "/evaluations"
    entry = (
        owner.post(
            url, json=PLAN | {"total": 1, "direct": 0, "reasoning": 0, "abstention": 0}
        )
        .raise_for_status()
        .json()
    )
    path = url + "/" + entry["id"]
    job = path + "/jobs/" + entry["jobs"][0]["id"]
    proposals: list[dict[str, Any]] = []
    reviews: list[dict[str, Any]] = []

    def propose(*args: Any, **kwargs: Any) -> str:
        data = json.loads(args[3])
        if args[2] == worker.AUTHOR:
            proposals.append(data)
            return json.dumps(
                {
                    "question": question,
                    "content": answer,
                    "format": "Short",
                    "evidence": ["A1", "B1"],
                }
            )
        assert args[2] == worker.VALIDATE
        reviews.append(data)
        return '{"valid":true,"required_for_answer":[true,true]}'

    monkeypatch.setattr(generation, "complete", propose)
    assert worker.process()
    report = owner.get(job).raise_for_status().json()["job"]
    assert report["processed"] == int(accepted)
    assert len(reviews) == int(accepted)
    assert len(proposals) == 1
    assert {s["title"] for s in proposals[0]["sources"]} == {"Shipping TRK-42", "Dock"}
    if not accepted:
        assert report["status"] == "running"
        assert owner.post(job + "/stop").is_success
    else:
        exported = owner.get(path).raise_for_status().json()
        assert {d["title"] for d in exported["documents"].values()} == {
            "TMP-42 · Shipping TRK-42",
            "FLO-18 · Dock",
        }
        assert exported["questions"][0]["question"] == question
        assert any(
            "TRK-42" in ref["quote"] for ref in exported["questions"][0]["references"]
        )


@pytest.mark.parametrize("code", ["provider_failed", "provider_limit", "rate_limit"])
@pytest.mark.parametrize("failures", [1, 3])
def test_judge_retries_keep_the_same_answer(
    operator: TestClient, monkeypatch: pytest.MonkeyPatch, failures: int, code: str
) -> None:
    owner, org, _ = setup(operator)
    url = org + "/evaluations"
    entry = owner.post(
        url, json=PLAN | {"total": 1, "reasoning": 0, "abstention": 0, "multi": 0}
    ).json()
    path = url + "/" + entry["id"]
    complete(owner, path, entry["jobs"][0]["id"])
    run = owner.post(path + "/jobs", json={"label": "Test", "mode": "fast"}).json()
    original = generation.complete
    calls: list[dict[str, Any]] = []

    def spy(*args: Any, **kwargs: Any) -> str:
        if args[2] == worker.JUDGE:
            with engine.connect() as conn:
                assert conn.scalar(
                    text(
                        "SELECT pending_grade IS NOT NULL FROM evaluation_jobs WHERE id=:job"
                    ),
                    {"job": run["id"]},
                )
            calls.append(json.loads(args[3]))
            if len(calls) <= failures:
                if code != "provider_failed":
                    raise Problem(code, 429)
                return "bad verdict"
        return original(*args, **kwargs)

    monkeypatch.setattr(generation, "complete", spy)

    with patch.object(worker, "answer", wraps=worker.answer) as answer:
        assert worker.process()
        waiting = owner.get(path + "/jobs/" + run["id"]).json()
        assert waiting["results"] == [] and waiting["job"]["processed"] == 0
        assert "pending_grade" not in waiting["job"]
        with engine.connect() as conn:
            saved, delay = conn.execute(
                text("""SELECT pending_grade IS NOT NULL, extract(epoch FROM available-now())
                        FROM evaluation_jobs WHERE id=:job AND lease IS NULL"""),
                {"job": run["id"]},
            ).one()
        assert saved
        if code == "provider_failed":
            assert delay <= 2
        else:
            assert 50 < delay <= 61
        report = complete(owner, path, run["id"])
    with engine.connect() as conn:
        assert conn.scalar(
            text("SELECT pending_grade IS NULL FROM evaluation_jobs WHERE id=:job"),
            {"job": run["id"]},
        )
    assert answer.call_count == 1
    assert len(calls) == min(failures + 1, 3)
    assert all(c == calls[0] for c in calls)
    result = report["results"][0]
    assert result["answer"] and result["answer"] == calls[0]["answer"]
    assert result["cited_document_ids"] and not result["abstained"]
    assert report["job"]["errors"] == int(failures == 3)
    assert result["error_stage"] == ("judge" if failures == 3 else None)
    assert result["reason"] == ("error" if failures == 3 else "judged")
    assert result["retrieval"] == (
        None
        if failures == 3
        else {
            "documents_expected": 1,
            "documents_found": 1,
            "passages_expected": 1,
            "passages_found": 1,
        }
    )


@pytest.mark.parametrize("reason", ["revoked", "stopped"])
def test_pending_grade_requires_live_access(operator: TestClient, reason: str) -> None:
    owner, org, _ = setup(operator)
    url = org + "/evaluations"
    entry = owner.post(
        url, json=PLAN | {"total": 1, "reasoning": 0, "abstention": 0, "multi": 0}
    ).json()
    path = url + "/" + entry["id"]
    complete(owner, path, entry["jobs"][0]["id"])
    run = owner.post(path + "/jobs", json={"label": "Test", "mode": "fast"}).json()
    job = path + "/jobs/" + run["id"]
    user = profile(owner)["id"]
    # Expiry after answering must not consume another provider call.
    with patch.object(worker, "generate", wraps=worker.generate) as generate:
        with patch.object(worker, "monotonic", side_effect=[0, 96]):
            assert worker.process()
        with engine.connect() as conn:
            assert conn.scalar(
                text(
                    "SELECT pending_grade IS NOT NULL FROM evaluation_jobs WHERE id=:job"
                ),
                {"job": run["id"]},
            )
        if reason == "stopped":
            assert owner.post(job + "/stop").is_success
        else:
            set_owner_role(user, org, "admin")
            ready()
            assert worker.process()
            set_owner_role(user, org, "owner")
        generate.assert_not_called()
    report = owner.get(job).json()
    assert report["results"] == []
    assert report["job"]["status"] == ("stopped" if reason == "stopped" else "failed")
    with engine.connect() as conn:
        assert conn.scalar(
            text("SELECT pending_grade IS NULL FROM evaluation_jobs WHERE id=:job"),
            {"job": run["id"]},
        )


def test_initial_ranking_and_passage_recall_are_not_citation_counts() -> None:
    a, b, c, d, e, f = [uuid4() for _ in range(6)]
    state = research_plan.Checkpoint(
        journal=s.ResearchJournal(id=uuid4()),
        limits=research_plan.Limits(),
        lang="en",
        history=[],
        used=set(),
        provider="Alpha",
        model="alpha",
    )
    assert state.first_pass() is None
    state.evaluation_ranks[2] = []
    assert state.first_pass() == []
    state.evaluation_ranks = {2: [b, a, d, f], 1: [a, c, e]}
    resumed = research_plan.Checkpoint.model_validate_json(state.model_dump_json())
    assert resumed.first_pass() == [a, b, c, e, d]

    question = m.EvaluationQuestion(
        id="multi",
        question="Which service closes first?",
        difficulty="complex",
        document_scope="multi",
        task="retrieval",
        answerable=True,
        expected_answer=m.ExpectedAnswer(content="First", format="Short"),
        expected_document_ids=["A", "B"],
        references=[
            m.EvaluationReference(document_id=doc, position=pos)
            for doc, pos in [("A", 3), ("A", 3), ("A", 4), ("B", 1)]
        ],
    )
    # Repeated documents consume slots, a different position is not a match
    # and the sixth passage must never increase either recall.
    ranked: list[tuple[str, int | None]] = [
        ("A", 1),
        ("A", 2),
        ("A", 3),
        ("A", 5),
        ("A", 6),
        ("B", 1),
    ]
    assert m.EvaluationRetrieval.measure(question, ranked) == m.EvaluationRetrieval(
        documents_found=1, documents_expected=2, passages_found=1, passages_expected=3
    )
    question.references[-1] = m.EvaluationReference(document_id="B", lines=[9])
    assert m.EvaluationRetrieval.measure(question, []) == m.EvaluationRetrieval(
        documents_found=0,
        documents_expected=2,
        passages_found=None,
        passages_expected=None,
    )
    old = m.EvaluationResult.model_validate(
        {
            "question_id": question.id,
            "mode": "fast",
            "correct": True,
            "answer": "First",
            "abstained": False,
            "cited_document_ids": ["A", "B"],
            "reason": "judged",
        }
    )
    assert old.retrieval is None and old.error_stage is None


def test_a_missing_citation_does_not_erase_a_retrieved_passage(
    operator: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    owner, org, _ = setup(operator)
    url = org + "/evaluations"
    entry = owner.post(
        url, json=PLAN | {"total": 1, "reasoning": 0, "direct": 0, "abstention": 0}
    ).json()
    path = url + "/" + entry["id"]
    complete(owner, path, entry["jobs"][0]["id"])
    run = owner.post(path + "/jobs", json={"label": "Test", "mode": "fast"}).json()
    monkeypatch.setattr(assistant, "compose", lambda *args: ("No evidence.", []))
    result = complete(owner, path, run["id"])["results"][0]
    assert result["reason"] == "missing_answer" and result["cited_document_ids"] == []
    assert result["retrieval"] == {
        "documents_found": 2,
        "documents_expected": 2,
        "passages_found": 2,
        "passages_expected": 2,
    }
