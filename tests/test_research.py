"""Exercise real ranking, session checks and asynchronous checkpoints on disposable pgvector."""

import asyncio
import json
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier, Event
from time import perf_counter
from typing import Any
from unittest.mock import patch
from uuid import uuid4

import httpx2
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from service import (
    assistant,
    embeddings,
    generation,
    research,
    research_evidence,
    research_plan,
    research_store,
    research_web,
    retrieval,
)
from service import schemas as s
from service.db import engine
from service.errors import Problem
from tests import fixtures
from tests.test_access import add, create, organization
from tests.test_document_requests import key
from tests.test_knowledge import QUESTION, assign, configured, drain, publish


@pytest.fixture(autouse=True)
def deterministic(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(embeddings, "remote", fixtures.vectors)
    monkeypatch.setattr(generation, "request_provider", fixtures.reply)
    monkeypatch.setenv("RESEARCH_LIMITS", '{"web":false}')


def setup(operator: TestClient) -> tuple[TestClient, str]:
    owner, org = organization(operator)
    configured(owner, org, "fixture")
    return owner, org


def start(owner: TestClient, org: str, question: str = QUESTION, **scope: str) -> str:
    response = owner.post(
        org + "/answers",
        json={"mode": "deep_think", "question": question, **scope},
        headers=key(),
    )
    assert response.status_code == 202, response.text
    assert response.headers["Retry-After"] == "2"
    assert response.json()["mode"] == "deep_think"
    return response.headers["Location"]


def run(owner: TestClient, url: str) -> dict[str, Any]:
    assert research.process()
    data = owner.get(url).raise_for_status().json()
    assert data["journal"]["phase"] in ("partial", "completed", "clarification"), data[
        "journal"
    ]
    assert data["journal"]["active"] == 0
    return dict(data)


def test_modes_and_replay(operator: TestClient) -> None:
    owner, org = setup(operator)
    publish(owner, org, "Policy", b"Support P1 : 15 minutes.")
    publish(owner, org, "Cover", b"Atlas")
    drain()
    url = org + "/answers"
    body = {"question": QUESTION}
    with patch.object(research_plan, "route", wraps=research_plan.route) as route:
        for mode in ({}, {"mode": "fast"}):
            turn = (
                owner.post(url, json={**body, **mode})
                .raise_for_status()
                .json()["turns"][0]
            )
            assert turn["mode"] == "fast" and turn["citations"]
        location = start(owner, org)
        route.assert_not_called()
        assert run(owner, location)["result"]["turns"][0]["mode"] == "deep_think"
        assert (
            owner.post(url, json={**body, "mode": "auto"}).json()["turns"][0]["mode"]
            == "fast"
        )
        assert route.call_count == 1
    assert owner.post(url, json={**body, "mode": "no"}).status_code == 422
    headers = key()
    request = {"question": "Compare P1 and P2", "mode": "auto"}
    with patch.object(generation, "request_provider", wraps=fixtures.reply) as provider:
        first = owner.post(url, json=request, headers=headers)
        assert first.status_code == 202
        assert provider.call_args.args[2]["model"] == "alpha-mini"
        assert owner.post(url, json=request, headers=headers).json() == first.json()
        assert (
            owner.post(
                url, json={**request, "mode": "fast"}, headers=headers
            ).status_code
            == 409
        )
        assert provider.call_count == 1
    completed = run(owner, first.headers["Location"])
    assert completed["journal"]["passes"] == 2
    assert [len(a["attempts"]) for a in completed["journal"]["actions"]] == [1, 2]
    # Neither the P1 passage nor a semantically similar cover establishes P2.
    assert not any(a["sources"] for a in completed["journal"]["actions"][1]["attempts"])
    assert owner.post(url, json=request, headers=headers).json() == completed
    for bad in (Problem("provider_failed", 502), '{"mode":"deep_think","extra":true}'):
        with patch.object(generation, "complete", side_effect=[bad, '{"claims":[]}']):
            assert (
                owner.post(url, json={**body, "mode": "auto"}).json()["turns"][0][
                    "mode"
                ]
                == "fast"
            )


def test_parallel_and_cancel(operator: TestClient) -> None:
    owner, org = setup(operator)
    publish(owner, org, "Policy", b"Support P1 : 15 minutes.")
    drain()
    url = start(owner, org, "Compare P1 and P2")
    other = add(owner, org)
    assert other.get(url).status_code == other.post(url + "/cancel").status_code == 404
    ready = Barrier(3, timeout=10)
    release = Event()
    original = retrieval.interactive

    def pause(*args: Any, **kwargs: Any) -> Any:
        ready.wait()
        assert release.wait(10)
        return original(*args, **kwargs)

    with (
        patch.object(retrieval, "interactive", side_effect=pause),
        ThreadPoolExecutor(1) as pool,
    ):
        future = pool.submit(research.process)
        ready.wait()
        assert owner.get(url).json()["journal"]["active"] == 2
        assert not research.process()
        assert owner.post(url + "/cancel").json()["journal"]["phase"] == "cancelled"
        release.set()
        assert future.result()
    assert owner.get(url).json()["result"] is None
    assert not owner.get(org + "/conversations").json()


def test_recover_dependency_and_redact(operator: TestClient) -> None:
    owner, org = setup(operator)
    doc = publish(owner, org, "Policy", b"Support P1 : 15 minutes.")
    publish(owner, org, "Another", b"P2 : 30 minutes.")
    drain()
    url = start(owner, org, "Compare P1 and P2 dependent")
    original = retrieval.interactive
    queries = []

    def interrupt(*args: Any, **kwargs: Any) -> Any:
        queries.append(args[3].question)
        if len(queries) == 2:
            raise Problem("embedding_failed", 502)
        return original(*args, **kwargs)

    with patch.object(retrieval, "interactive", side_effect=interrupt):
        assert research.process()
        assert owner.get(url).json()["journal"]["phase"] == "retrying"
        assert "15 minutes" in queries[1]
        with engine.begin() as conn:
            conn.execute(
                text("UPDATE research_runs SET available=now() WHERE id=:id"),
                {"id": url.split("/")[-1]},
            )
        data = run(owner, url)
    assert queries.count("P1") == 1 and len(queries) == 3
    assert len(data["result"]["turns"][0]["citations"]) == 2
    assert data["journal"]["actions"][1]["attempts"][0]["error"] == "embedding_failed"
    follow = start(owner, org, "Which one?", conversation_id=data["result"]["id"])
    assert run(owner, follow)["journal"]["phase"] == "clarification"
    owner.delete(org + "/documents/" + doc).raise_for_status()
    assert owner.get(url).status_code == owner.get(follow).status_code == 404


def test_revoke_during_review(operator: TestClient) -> None:
    owner, org = setup(operator)
    team = create(owner, org, "teams", "Blue", create(owner, org, "branches", "Branch"))
    member = add(owner, org)
    assign(owner, org, member, [team])
    publish(member, org, "Support", b"Support P1 : 15 minutes.", team_id=team)
    drain()
    url = start(member, org, team_id=team)
    original = generation.complete

    def revoke(*args: Any, **kwargs: Any) -> str:
        raw = original(*args, **kwargs)
        if args[2] == research_plan.CHECK:
            assign(owner, org, member, [])
        return raw

    with patch.object(generation, "complete", side_effect=revoke):
        assert research.process()
    assert member.get(url).status_code == 404
    assert not member.get(org + "/conversations").json()


def test_contradictions_and_budget(
    operator: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    owner, org = setup(operator)
    for value in (15, 30):
        publish(owner, org, str(value), f"P1 : {value} minutes.".encode())
    drain()
    data = run(owner, start(owner, org))
    assert data["journal"]["conflicts"]
    turn = data["result"]["turns"][0]
    assert "Divergence" in turn["answer"] and len(turn["citations"]) == 2
    monkeypatch.setenv("RESEARCH_LIMITS", '{"calls":6}')
    partial = run(owner, start(owner, org, "Compare P1 and P2"))
    assert "budget" in partial["journal"]["issues"] and partial["journal"]["calls"] == 6
    assert "15 minutes" in partial["result"]["turns"][0]["answer"]
    monkeypatch.setenv("RESEARCH_LIMITS", '{"tokens":10}')
    partial = run(owner, start(owner, org))
    assert (
        not partial["journal"]["calls"] and partial["result"]["turns"][0]["abstained"]
    )


def test_comparison_provenance(operator: TestClient) -> None:
    owner, org = setup(operator)
    docs = {
        publish(owner, org, "Mutable A", b"P1 : 15 minutes."),
        publish(owner, org, "Mutable B", b"P2 : 30 minutes."),
    }
    drain()
    original = generation.complete
    extracts: list[str] = []
    reviews: list[str] = []

    def require_provenance(*args: Any, **kwargs: Any) -> str:
        if args[2] == research_plan.EXTRACT:
            assert json.loads(args[3])["request"] == "Compare P1 and P2"
            extracts.append(args[3])
        if args[2] == research_plan.CHECK:
            reviews.append(args[3])
            findings = json.loads(args[3])["findings"]
            documents = {f.get("internal", {}).get("document") for f in findings}
            if documents != {1, 2}:
                return json.dumps(
                    {"supported": [], "covered": [], "conflicts": [], "refine": []}
                )
        return original(*args, **kwargs)

    with patch.object(generation, "complete", side_effect=require_provenance):
        data = run(owner, start(owner, org, "Compare P1 and P2"))
    assert data["journal"]["phase"] == "completed"
    assert len(extracts) == 2 and len(reviews) == 1
    turn = data["result"]["turns"][0]
    assert len(turn["citations"]) == 2
    for payload in extracts + reviews:
        assert all(v not in payload for v in [*docs, *turn["citations"], "Mutable"])
        message = json.loads(payload)
        for item in message.get("passages", message.get("findings")):
            assert item["internal"]["version"] == 1
            assert isinstance(item["internal"]["position"], int)
            assert item["public"] is None


def test_public_boundary(operator: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    owner, org = setup(operator)
    publish(owner, org, "Policy", b"Support P1 : 15 minutes.")
    drain()
    monkeypatch.setenv("RESEARCH_LIMITS", "{}")
    for topic in (
        "Acme",
        "OpenAI prompt engineering?tenant=Acme",
        "https://developers.openai.com",
        "OpenAI prompt engineering\n",
    ):
        with pytest.raises(Problem):
            asyncio.run(research_web.fetch(topic, 1))
    with patch.object(
        research_web, "fetch", side_effect=Problem("web_unavailable", 503)
    ) as web:
        data = run(owner, start(owner, org, "Best practices OpenAI P1 Acme"))
        assert web.await_count >= 1
        assert all(
            args.args[0] in research_web.PAGES and "Acme" not in repr(args)
            for args in web.await_args_list
        )
    assert "web_unavailable" in data["journal"]["issues"]
    assert data["result"]["turns"][0]["citations"]


def test_expired_lease(operator: TestClient) -> None:
    owner, org = setup(operator)
    url = start(owner, org)
    stale = research_store.claim()
    assert stale is not None
    with engine.begin() as conn:
        conn.execute(
            text("UPDATE research_runs SET available=now() WHERE id=:id"),
            stale.params(),
        )
    data = run(owner, url)
    assert data["journal"]["retries"] == 1
    with pytest.raises(Problem):
        research.Investigator(stale).execute()


def test_public_evidence_and_untrusted_claims(
    operator: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    owner, org = setup(operator)
    monkeypatch.setenv("RESEARCH_LIMITS", "{}")
    publish(owner, org, "Private ACME", b"Support P1 : 15 minutes.")
    drain()
    client = httpx2.AsyncClient
    target = "OpenAI prompt engineering"
    url = research_web.destination(target)

    def handle(request: httpx2.Request) -> httpx2.Response:
        assert (
            request.method == "GET" and str(request.url) == url and not request.content
        )
        assert (
            "authorization" not in request.headers and "cookie" not in request.headers
        )
        assert "ACME" not in str(request.headers)
        return httpx2.Response(
            200,
            headers={
                "content-type": "text/markdown",
                "last-modified": "Sun, 01 Mar 2026 10:00:00 GMT",
            },
            text="For OpenAI prompts provide clear instructions.",
        )

    original = generation.complete

    def answer(*args: Any, **kwargs: Any) -> str:
        prompt = json.loads(args[3])
        if args[2] == research_plan.PLAN:
            plan = json.loads(original(*args, **kwargs))
            return json.dumps(
                {**plan, "best_practices": True, "public_topics": [target, "ACME"]}
            )
        if args[2] == research_plan.EXTRACT:
            if prompt["question"] == target:
                assert "request" not in prompt
                assert "ACME" not in args[3] and "P1" not in args[3]
                assert "internal" not in prompt["passages"][0]
                return json.dumps(
                    {
                        "claims": [
                            {
                                "text": "Use clear instructions for OpenAI prompts.",
                                "source": 1,
                                "quote": "provide clear instructions",
                            }
                        ]
                    }
                )
            return json.dumps(
                {
                    "claims": [
                        {"text": "invented rule", "source": 1, "quote": "Support"},
                        {
                            "text": "P1 : 20 minutes.",
                            "source": 1,
                            "quote": "15 minutes",
                        },
                        {"text": "No such source", "source": 99, "quote": "Support"},
                        {
                            "text": "P1 : 15 minutes.",
                            "source": 1,
                            "quote": "P1 : 15 minutes",
                        },
                    ]
                }
            )
        if args[2] == research_plan.CHECK:
            assert len(prompt["findings"]) == 3
        return original(*args, **kwargs)

    with (
        patch.object(
            httpx2,
            "AsyncClient",
            lambda **kw: client(transport=httpx2.MockTransport(handle), **kw),
        ),
        patch.object(generation, "complete", side_effect=answer),
    ):
        data = run(owner, start(owner, org, "Best practices ACME P1"))
    turn = data["result"]["turns"][0]
    assert len(turn["citations"]) == len(turn["public_sources"]) == 1
    assert {f["quote"] for f in data["journal"]["findings"]} == {
        "P1 : 15 minutes",
        "provide clear instructions",
    }
    assert turn["public_sources"][0]["url"] == url
    assert turn["public_sources"][0]["modified"] == "2026-03-01"
    assert (
        "15 minutes. [1]" in turn["answer"] and "OpenAI prompts. [2]" in turn["answer"]
    )
    assert all(
        t not in turn["answer"] for t in ("invented", "20 minutes", "No such source")
    )


def test_redirect_refused() -> None:
    client = httpx2.AsyncClient
    seen = []

    def redirect(request: httpx2.Request) -> httpx2.Response:
        seen.append(str(request.url))
        return httpx2.Response(302, headers={"location": "https://other.example.com/"})

    with (
        patch.object(
            httpx2,
            "AsyncClient",
            lambda **kw: client(transport=httpx2.MockTransport(redirect), **kw),
        ),
        pytest.raises(Problem),
    ):
        asyncio.run(research_web.fetch("Claude prompt engineering", 3))
    assert seen == [research_web.destination("Claude prompt engineering")]


def test_compare_modes(operator: TestClient) -> None:
    """Synthetic reference, prices per million tokens, never log prompts or answers."""
    owner, org = setup(operator)
    p1 = publish(owner, org, "One", b"P1 : 15 minutes.")
    p2 = publish(owner, org, "Two", b"P2 : 30 minutes.")
    empty = publish(owner, org, "Directory", b"Directory of sales contacts.")
    drain()
    truth = {p1: ("P1", "15 minutes"), p2: ("P2", "30 minutes")}
    for case, question, selection, expected in [
        ("direct", QUESTION, [p1], {p1}),
        ("comparison", "Compare P1 and P2", [p1, p2], {p1, p2}),
        ("unknown", QUESTION, [empty], set()),
    ]:
        for mode in ("fast", "deep_think"):
            body = {"question": question, "mode": mode, "document_ids": selection}
            usage = [0, 0, 0]

            async def measure(
                *args: Any, usage: list[int] = usage, **kwargs: Any
            ) -> dict[str, Any]:
                payload = args[2]
                usage[0] += len(
                    json.dumps(payload["messages"], ensure_ascii=False).encode()
                )
                reply = await fixtures.reply(*args, **kwargs)
                usage[1] += len(reply["choices"][0]["message"]["content"].encode())
                return reply

            def encode(
                model: str, inputs: list[str], usage: list[int] = usage
            ) -> list[list[float]]:
                usage[2] += sum(len(t.encode()) for t in inputs)
                return fixtures.vectors(model, inputs)

            with (
                patch.object(generation, "request_provider", side_effect=measure),
                patch.object(embeddings, "remote", side_effect=encode),
            ):
                start_time = perf_counter()
                response = owner.post(org + "/answers", json=body).raise_for_status()
                result = (
                    response.json()
                    if mode == "fast"
                    else run(owner, response.headers["Location"])["result"]
                )
                elapsed = perf_counter() - start_time
            turn = result["turns"][0]
            valid = set()
            for i, citation in enumerate(turn["citations"], 1):
                source = (
                    owner.get(org + "/citations/" + citation).raise_for_status().json()
                )
                assert source["document_id"] in expected
                line = next(
                    line for line in turn["answer"].splitlines() if f"[{i}]" in line
                )
                if all(
                    t in line and t in source["body"]
                    for t in truth[source["document_id"]]
                ):
                    valid.add(source["document_id"])
            assert len(valid) == len(turn["citations"])
            if not expected:
                assert turn["abstained"] and not turn["citations"]
            elif mode == "deep_think" or case == "direct":
                assert valid == expected
            cost = sum(
                v / 4 * r / 1_000_000
                for v, r in zip(usage, [0.5, 2, 0.02], strict=True)
            )
            print(
                case,
                mode,
                f"coverage={len(valid)}/{len(expected)} citations={len(valid)}/{len(turn['citations'])} ms={elapsed * 1000:.1f} estimate_usd={cost:.6f}",
            )


def test_time_limit_and_one_search_at_a_time(
    operator: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    owner, org = setup(operator)
    monkeypatch.setenv("RESEARCH_LIMITS", '{"concurrency":1}')
    publish(owner, org, "Policy", b"P1 : 15 minutes.")
    drain()
    url = start(owner, org, "Compare P1 and P2")
    counts = []
    original = retrieval.interactive

    def check(*args: Any, **kwargs: Any) -> Any:
        counts.append(owner.get(url).json()["journal"]["active"])
        return original(*args, **kwargs)

    with patch.object(retrieval, "interactive", side_effect=check):
        assert run(owner, url)["journal"]["passes"] == 2
        assert counts == [1, 1, 1]
    url = start(owner, org)
    with engine.begin() as conn:
        conn.execute(
            text("UPDATE research_runs SET deadline=now() WHERE id=:id"),
            {"id": url.split("/")[-1]},
        )
    with patch.object(generation, "complete") as sent:
        result = run(owner, url)
        sent.assert_not_called()
        assert (
            "budget" in result["journal"]["issues"]
            and "Point ouvert" in result["result"]["turns"][0]["answer"]
        )


@pytest.mark.parametrize(
    ("plan", "batch_size"),
    [("separate", 16), ("collapsed", 16), ("single", 16), ("single", 2), ("long", 16)],
)
def test_decision_search_preserves_constraints_when_the_plan_repeats_a_qualifier(
    operator: TestClient,
    monkeypatch: pytest.MonkeyPatch,
    plan: str,
    batch_size: int,
) -> None:
    from service import windows

    owner, org = setup(operator)
    left = "Is the rent for the greenhouse in Lyon next season higher"
    right = "than the monthly budget of the Nantes warehouse on project Riverside?"
    if plan == "long":
        left = (
            "The greenhouse project includes security, water and heating. "
            "Our managers need to estimate the full cost of operating the building "
            "and compare it with another site in a different part of the country. "
            "We want to assess the rental expense separately, ignoring temporary "
            "rebates, one-time purchases and maintenance contracts for the moment. "
            "Other sites in our network will be considered at the next meeting. " + left
        )
        assert len(left) > 420
    request = f"{left} {right}"
    facts = ["Lyon greenhouse rent is low.", "Nantes warehouse budget is high."]
    selected = [
        publish(owner, org, f"Record {i}", fact.encode())
        for i, fact in enumerate(facts)
    ]
    publish(owner, org, "Unselected", (request + " Private memo").encode())
    drain()
    common = "monthly budget project Riverside"
    queries = {
        "separate": [f"{common} warehouse Nantes", f"{common} greenhouse Lyon"],
        "collapsed": [f"{common} warehouse", f"{common} Nantes"],
        "single": [common],
        "long": ["greenhouse rent Lyon"],
    }[plan]
    monkeypatch.setattr(windows, "BATCH_SIZE", batch_size)

    def respond(*args: Any, **kwargs: Any) -> str:
        instruction = args[2]
        payload = json.loads(args[3])
        assert "Private memo" not in args[3]
        if instruction == research_plan.PLAN:
            assert payload["search_hints"] == [left, right]
            return json.dumps(
                {
                    "intent": "decision",
                    "missions": [
                        {
                            "question": query,
                            "query": query,
                            "expected": "Cost",
                            "sources": "Records",
                            "priority": "essential",
                            "depends_on": [],
                        }
                        for query in queries
                    ],
                }
            )
        if instruction == research_plan.EXTRACT:
            assert payload["request"] == request
            sources = {p["text"]: p["source"] for p in payload["passages"]}
            required = (
                [facts[1 - queries.index(payload["question"])]]
                if len(queries) == 2
                else facts
            )
            return json.dumps(
                {
                    "claims": [
                        {"text": fact, "quote": fact, "source": sources[fact]}
                        for fact in required
                    ]
                }
            )
        if instruction == research_plan.CONCLUDE:
            # The unrelated measurements still do not support a decision.
            return '{"decision":null}'
        assert instruction == research_plan.CHECK
        assert {f["quote"] for f in payload["findings"]} == set(facts)
        return json.dumps(
            {
                "supported": [1, 2],
                "covered": [1, 2] if len(queries) == 2 else [1],
                "conflicts": [],
                "refine": [],
            }
        )

    response = owner.post(
        org + "/answers",
        json={"mode": "deep_think", "question": request, "document_ids": selected},
    ).raise_for_status()
    with (
        patch.object(embeddings, "encode", wraps=embeddings.encode) as encode,
        patch.object(generation, "complete", side_effect=respond),
    ):
        data = run(owner, response.headers["Location"])
    expected = (
        [[queries[0], right], [queries[1], left]]
        if plan == "separate"
        else [[query, request, left, right][:batch_size] for query in queries]
    )
    if plan == "long":
        assert encode.call_count == 1
        inputs = encode.call_args.args[3]
        assert len(inputs) <= 4 and all(len(v) <= 420 for v in inputs)
        assert any(v.startswith("The greenhouse project") for v in inputs)
        assert any(v.endswith(right) for v in inputs)
    else:
        assert sorted(call.args[3] for call in encode.call_args_list) == sorted(
            expected
        )
    turn = data["result"]["turns"][0]
    assert len(turn["citations"]) == 2
    assert data["journal"]["phase"] == "partial"


def test_foreign_scope_before_route_and_revoked_session(operator: TestClient) -> None:
    owner, org = setup(operator)
    outsider, other = setup(operator)
    first = publish(owner, org, "Private", b"Support P1 : 15 minutes.")
    denied = publish(outsider, other, "Private", b"P1 : 999 minutes.")
    drain()
    with patch.object(research_plan, "route") as router:
        response = owner.post(
            org + "/answers",
            json={
                "question": QUESTION,
                "mode": "auto",
                "document_ids": [first, denied],
            },
        )
        assert response.status_code == 404
        router.assert_not_called()
    url = start(owner, org)
    assert outsider.get(url).status_code == 404
    assert outsider.get(url.replace(org, other)).status_code == 404
    owner.delete("/api/v1/session").raise_for_status()
    with patch.object(generation, "complete") as sent:
        assert research.process()
        sent.assert_not_called()


@pytest.mark.parametrize(
    ("approved", "proposal", "expected"),
    [
        (True, "Priority one gets the faster response.", True),
        (False, "Priority two gets the faster response.", False),
        (True, "Both take 999 minutes.", False),
        (True, "See [9] for details.", False),
    ],
)
def test_joint_decision_requires_review_and_both_sources(
    operator: TestClient, approved: bool, proposal: str, expected: bool
) -> None:
    owner, org = setup(operator)
    publish(owner, org, "Critical incidents", b"Support P1 : 15 minutes.")
    publish(owner, org, "Major incidents", b"Support P2 : 30 minutes.")
    drain()
    original = generation.complete

    def reply(*args: Any, **kwargs: Any) -> str:
        instruction = args[2]
        if instruction == research_plan.VERIFY_DECISION:
            data = json.loads(args[3])
            assert data["decision"] == proposal and len(data["findings"]) == 2
            return json.dumps({"valid": approved})
        output = original(*args, **kwargs)
        if instruction == research_plan.CHECK:
            return json.dumps(json.loads(output) | {"decision": proposal})
        return output

    with patch.object(generation, "complete", side_effect=reply):
        result = run(owner, start(owner, org, "Compare P1 and P2"))
    turn = result["result"]["turns"][0]
    assert len(turn["citations"]) == 2
    assert (proposal in turn["answer"]) is expected
    if expected:
        assert proposal + " [1] [2]" in turn["answer"]


@pytest.mark.parametrize(
    ("intent", "approved", "covered", "expected"),
    [
        ("decision", True, True, "completed"),
        ("decision", False, True, "partial"),
        ("decision", True, False, "partial"),
        ("lookup", True, False, "partial"),
    ],
)
def test_one_record_decision_or_missing_detail(
    operator: TestClient, intent: str, approved: bool, covered: bool, expected: str
) -> None:
    owner, org = setup(operator)
    fact = "The inventory import was displayed twice but no duplicate rows were saved."
    record = publish(owner, org, "Inventory", fact.encode())
    publish(owner, org, "Other team", b"Private: remove the duplicate rows.")
    drain()
    request = (
        "Should I remove duplicate rows after the inventory import appeared twice?"
        if intent == "decision"
        else "Who investigated the inventory import that appeared twice?"
    )
    proposal = "No, there are no duplicate rows to remove."
    verdicts = []

    def respond(*args: Any, **kwargs: Any) -> str:
        instruction = args[2]
        payload = json.loads(args[3])
        assert "Private" not in args[3]
        if instruction == research_plan.PLAN:
            return json.dumps(
                {
                    "intent": intent,
                    "missions": [
                        {
                            "question": request,
                            "query": "inventory import",
                            "expected": "Actual changes"
                            if intent == "decision"
                            else "Name",
                            "sources": "Incident",
                            "priority": "essential",
                            "depends_on": [],
                        }
                    ],
                }
            )
        assert payload["intent"] == intent
        if instruction == research_plan.EXTRACT:
            assert payload["passages"][0]["text"] == fact
            return json.dumps({"claims": [{"text": fact, "quote": fact, "source": 1}]})
        assert payload["findings"][0]["quote"] == fact
        if instruction == research_plan.CHECK:
            # The reviewer can support the context while leaving the actual
            # detail open. Do not treat its decision as independently verified.
            return json.dumps(
                {
                    "covered": [1] if covered else [],
                    "supported": [1],
                    "decision": proposal,
                    "refine": [],
                    "conflicts": [],
                }
            )
        assert instruction == research_plan.VERIFY_DECISION
        verdicts.append(payload["decision"])
        return json.dumps({"valid": approved})

    response = owner.post(
        org + "/answers",
        json={"mode": "deep_think", "question": request, "document_ids": [record]},
    )
    with patch.object(generation, "complete", side_effect=respond):
        data = run(owner, response.headers["Location"])
    turn = data["result"]["turns"][0]
    assert data["journal"]["phase"] == expected
    assert verdicts == ([proposal] if covered else [])
    assert (proposal in turn["answer"]) == (expected == "completed")
    if intent == "lookup":
        assert (
            turn["abstained"] and not turn["citations"] and fact not in turn["answer"]
        )
    else:
        assert not turn["abstained"] and len(turn["citations"]) == 1
        assert fact + " [1]" in turn["answer"]
        citation = owner.get(org + "/citations/" + turn["citations"][0]).json()
        assert citation["document_id"] == record
        if expected == "completed":
            assert proposal + " [1]" in turn["answer"]
        else:
            assert "couldn’t confirm" in turn["answer"]


@pytest.mark.parametrize(
    "scenario",
    [
        "complete",
        "tight_budget",
        "rephrase",
        "reject",
        "same_record",
        "same_publication",
    ],
)
def test_joint_review_recovers_a_missed_fact_without_expanding_scope(
    operator: TestClient, monkeypatch: pytest.MonkeyPatch, scenario: str
) -> None:
    owner, org = setup(operator)
    if scenario == "tight_budget":
        monkeypatch.setenv("RESEARCH_LIMITS", '{"calls":7}')
    request = (
        "Given the minimum duration of the afternoon repair at the library, "
        "can we finish during the opening window of the main hall?"
    )
    facts = [
        "The repair requires at least 50 minutes.",
        "The main hall opens for 40 minutes.",
    ]
    if scenario in ("same_record", "same_publication"):
        separator = " " if scenario == "same_record" else "\n\n"
        chosen = [publish(owner, org, "Workshop", separator.join(facts).encode(), "md")]
    else:
        chosen = [
            publish(owner, org, "Workshop", facts[0].encode()),
            publish(owner, org, "Times", facts[1].encode(), "md"),
        ]
    publish(owner, org, "Unused", b"The main hall opens for 90 minutes.")
    drain()
    decision = "No, the opening window is too short."
    draft = (
        "No, the window is 40 minutes."
        if scenario in ("rephrase", "reject")
        else decision
    )
    reviewed: list[str] = []

    def reply(*args: Any, **kwargs: Any) -> str:
        instruction, payload = args[2], json.loads(args[3])
        assert "90 minutes" not in args[3]
        if instruction == research_plan.PLAN:
            return json.dumps(
                {
                    "intent": "decision",
                    "missions": [
                        {
                            "query": q,
                            "question": q,
                            "expected": "Duration",
                            "sources": "Records",
                            "priority": "essential",
                            "depends_on": [],
                        }
                        for q in ["repair minimum duration", "main hall opening window"]
                    ],
                }
            )
        if instruction == research_plan.EXTRACT:
            if "repair" not in payload["question"]:
                return '{"claims":[]}'
            src = next(
                p["source"] for p in payload["passages"] if facts[0] in p["text"]
            )
            return json.dumps(
                {"claims": [{"source": src, "text": facts[0], "quote": facts[0]}]}
            )
        if instruction == research_plan.CHECK:
            ok = {f["quote"] for f in payload["findings"]} == set(facts)
            return json.dumps(
                {
                    "supported": [f["number"] for f in payload["findings"]],
                    "covered": [1, 2] if ok else [1],
                    "conflicts": [],
                    "refine": [],
                    "decision": draft if ok else None,
                }
            )
        if instruction == research_plan.CONCLUDE:
            assert scenario in ("rephrase", "reject")
            assert draft not in args[3]
            assert "missions" not in payload
            assert all(set(f) == {"claim", "quote"} for f in payload["findings"])
            assert {f["quote"] for f in payload["findings"]} == set(facts)
            return json.dumps({"decision": decision})
        if instruction == research_plan.VERIFY_DECISION:
            assert "missions" not in payload
            assert all("context" in f for f in payload["findings"])
            assert {f["quote"] for f in payload["findings"]} == set(facts)
            reviewed.append(payload["decision"])
            return json.dumps({"valid": scenario != "reject"})
        assert scenario != "tight_budget"
        assert payload["question"] == request
        records = payload["passages"]
        if instruction != research_plan.RECONCILE:
            assert {p["text"] for p in records} == (
                {" ".join(facts)} if scenario == "same_record" else set(facts)
            )
            return json.dumps({"sources": [p["source"] for p in records]})
        assert [p["text"] for p in records] == (
            [" ".join(facts)] if scenario == "same_record" else facts[1:]
        )
        assert records[0]["lookup"] == "main hall opening window"
        if scenario != "same_record":
            assert facts[0] not in args[3]
        return json.dumps(
            {"claims": [{"source": 1, "text": facts[1], "quote": facts[1]}]}
        )

    response = owner.post(
        org + "/answers",
        json={"mode": "deep_think", "question": request, "document_ids": chosen},
    ).raise_for_status()
    with patch.object(generation, "complete", side_effect=reply):
        data = run(owner, response.headers["Location"])
    turn = data["result"]["turns"][0]
    if scenario == "tight_budget":
        assert data["journal"]["phase"] == "partial"
        assert data["journal"]["calls"] == 6
        assert facts[0] in turn["answer"] and decision not in turn["answer"]
        return
    assert reviewed == [decision]
    if scenario == "reject":
        assert data["journal"]["phase"] == "partial"
        assert decision not in turn["answer"] and draft not in turn["answer"]
    else:
        assert data["journal"]["phase"] == "completed"
        assert decision in turn["answer"]
    assert {
        owner.get(org + "/citations/" + pid).json()["document_id"]
        for pid in turn["citations"]
    } == set(chosen)
    if scenario == "same_record":
        assert len(turn["citations"]) == 1
    elif scenario == "same_publication":
        assert len(turn["citations"]) == 2


@pytest.mark.parametrize(
    "scenario", ["consequence", "direct", "veto", "budget", "missing"]
)
def test_revisit_only_complete_facts_without_an_outcome(
    operator: TestClient, monkeypatch: pytest.MonkeyPatch, scenario: str
) -> None:
    owner, org = setup(operator)
    if scenario == "budget":
        monkeypatch.setenv("RESEARCH_LIMITS", '{"calls":5}')
    fact = "Dès que la sirène retentit, la ventilation doit être coupée."
    publish(owner, org, "Sécurité", fact.encode())
    drain()
    request = (
        "Que prévoit le protocole lorsque la sirène retentit ?"
        if scenario == "direct"
        else "La sirène retentit, puis-je laisser la ventilation en marche ?"
    )
    decision = "Non, la sirène impose de couper la ventilation."
    checks = []

    def reply(*args: Any, **kwargs: Any) -> str:
        instruction, payload = args[2], json.loads(args[3])
        if instruction == research_plan.PLAN:
            return json.dumps(
                {
                    "intent": "decision",
                    "missions": [
                        {
                            "question": "Quelle consigne de sécurité ?",
                            "query": "sirène ventilation",
                            "expected": "Mesure à prendre",
                            "priority": "essential",
                            "depends_on": [],
                            "sources": "Consignes",
                        }
                    ],
                }
            )
        if instruction == research_plan.EXTRACT:
            assert payload["passages"][0]["text"] == fact
            return json.dumps({"claims": [{"text": fact, "quote": fact, "source": 1}]})
        if instruction == research_plan.CHECK:
            return json.dumps(
                {
                    "supported": [1],
                    "covered": [] if scenario == "missing" else [1],
                    "conflicts": [],
                    "decision": None,
                    "refine": [],
                }
            )
        assert payload["question"] == request and "missions" not in payload
        assert [f["quote"] for f in payload["findings"]] == [fact]
        if instruction == research_plan.CONCLUDE:
            if scenario in ("direct", "veto"):
                return '{"decision":null,"direct":true}'
            return json.dumps({"decision": decision})
        if scenario == "consequence":
            assert instruction == research_plan.VERIFY_DECISION
            assert payload["decision"] == decision
        else:
            assert instruction == research_plan.VERIFY_DIRECT
        checks.append(instruction)
        return json.dumps({"valid": scenario != "veto"})

    with patch.object(generation, "complete", side_effect=reply):
        data = run(owner, start(owner, org, request))
    answer = data["result"]["turns"][0]["answer"]
    assert fact + " [1]" in answer
    assert (decision in answer) == (scenario == "consequence")
    assert len(checks) == (0 if scenario in ("budget", "missing") else 1)
    assert data["journal"]["calls"] == (4 if not checks else 6)
    completed = scenario in ("direct", "consequence")
    assert (data["journal"]["phase"] == "completed") == completed
    assert ("pas pu confirmer" in answer) != completed
    assert ("Point ouvert" in answer) == (scenario == "missing")


def test_reconciliation_keeps_a_distinct_publication_when_the_first_dominates() -> None:
    state = research_plan.Checkpoint(
        journal=s.ResearchJournal(id=uuid4()),
        limits=research_plan.Limits(),
        lang="en",
        history=[],
        used=set(),
        provider="Alpha",
        model="alpha",
    )
    first, other = uuid4(), uuid4()
    hits = [
        research_evidence.Extract(
            s.ResearchSource(
                document_id=doc, version=1, title="Schedule", passage_id=uuid4()
            ),
            "Time",
        )
        for doc in [first] * 8 + [other]
    ]
    pool = research_evidence.complementary(state, {1: hits[:8], 2: hits[4:]})
    assert len(pool) == len({p.source.passage_id for _, p in pool}) == 8
    assert (2, hits[-1]) in pool
    state.findings = [
        research_plan.Finding(
            action=1, source=hits[0].source, text="Time", quote="Time", context="Time"
        )
    ]
    # A shared entry can rank first for an already served mission and lower
    # for the one that still needs a second fact from it.
    pool = research_evidence.complementary(
        state, {1: hits[:2], 2: [hits[2], hits[-1], hits[0]]}
    )
    assert pool[:2] == [(2, hits[2]), (2, hits[0])]
    assert (1, hits[1]) in pool  # never retrieved by the second mission


@pytest.mark.parametrize(
    ("claim", "quote", "body", "accepted"),
    [
        (
            "Le texte ne désigne aucun responsable.",
            "Réserver le quai.",
            "Réserver le quai.",
            False,
        ),
        (
            "The record does not name an operator.",
            "Book the pier.",
            "Book the pier.",
            False,
        ),
        (
            "No extra space was booked.",
            "No extra space was booked.",
            "No extra space was booked.",
            True,
        ),
        (
            "L'usine produit 1 800 unités.",
            "L'usine produit 1 800 unités.",
            "L’usine produit 1\u202f800 unités.",
            True,
        ),
        (
            "L'usine produit 1 801 unités.",
            "L'usine produit 1 801 unités.",
            "L’usine produit 1\u202f800 unités.",
            False,
        ),
        (
            "1 800 unités",
            "1 800 unités",
            "Nord : 1\u202f800 unités. Sud : 1\u00a0800 unités.",
            False,
        ),
    ],
)
def test_resolve_keeps_only_unambiguous_source_text(
    claim: str, quote: str, body: str, accepted: bool
) -> None:
    excerpt = research_evidence.Extract(s.ResearchSource(title="Log"), body)
    response = assistant.Response(
        claims=[assistant.Claim(text=claim, quote=quote, source=1)]
    )
    findings = research_evidence.resolve(1, "Status?", [excerpt], response)
    assert bool(findings) == accepted
    if accepted:
        assert findings[0].quote == body


def test_retain_distinct_facts_bound_to_the_same_quote() -> None:
    quote = "P1 : 15 minutes | P2 : 30 minutes"
    passage = research_evidence.Extract(
        s.ResearchSource(title="Support", passage_id=uuid4()), quote
    )
    state = research_plan.Checkpoint(
        journal=s.ResearchJournal(id=uuid4()),
        limits=research_plan.Limits(),
        lang="fr",
        history=[],
        used=set(),
        provider="Alpha",
        model="alpha",
    )
    facts = ["P1 : 15 minutes", "P2 : 30 minutes"]
    response = assistant.Response(
        claims=[
            assistant.Claim(text=text, quote=quote, source=1)
            for text in [*facts, facts[0], "P1 : 30 minutes"]
        ]
    )
    findings = research_evidence.resolve(1, "Comparer P1 et P2", [passage], response)
    research_evidence.merge(state, findings)
    assert [f.text for f in state.findings] == facts


def test_recover_shared_and_new_passages_for_separate_missions() -> None:
    from service import selection

    shared = research_evidence.Extract(
        s.ResearchSource(
            title="Stage", document_id=uuid4(), passage_id=uuid4(), version=1
        ),
        "The opening lasts 10 minutes. The play lasts 50 minutes.",
    )
    closing = research_evidence.Extract(
        s.ResearchSource(
            title="Hall", document_id=uuid4(), passage_id=uuid4(), version=1
        ),
        "The hall is available for 75 minutes.",
    )
    request = "Can the opening and the play both finish before the hall closes?"
    missions = [
        s.Mission(
            question=topic,
            query=topic,
            sources="Programme",
            expected="Duration",
            depends_on=[],
            priority="essential",
        )
        for topic in ["Opening", "Play", "Hall"]
    ]
    state = research_plan.Checkpoint(
        journal=s.ResearchJournal(id=uuid4()),
        limits=research_plan.Limits(),
        lang="en",
        history=[],
        used=set(),
        provider="Alpha",
        model="alpha",
    )
    state.install(research_plan.Plan(intent="decision", missions=missions), request)
    first, second = shared.body.split(". ", 1)
    state.findings = [
        research_plan.Finding(
            action=1, source=shared.source, text=first, quote=first, context=shared.body
        )
    ]
    agent = research.Investigator(
        research_plan.Job(
            org=uuid4(),
            user=uuid4(),
            id=uuid4(),
            lease=uuid4(),
            session_hash="fixture",
            query=s.Ask(question=request),
            checkpoint=state,
        )
    )
    agent.candidates = {1: [shared], 2: [shared], 3: [closing]}

    def model(instruction: str, data: dict[str, Any], *args: Any) -> Any:
        if instruction == selection.CHOOSE:
            return selection.Selection(sources=[1, 2])
        assert instruction == research_plan.RECONCILE
        assert {p["lookup"] for p in data["passages"]} == {"Play", "Hall"}
        return assistant.Response(
            claims=[
                assistant.Claim(source=record["source"], text=fact, quote=fact)
                for record in data["passages"]
                for fact in [second if record["lookup"] == "Play" else closing.body]
            ]
        )

    with patch.object(agent, "model", side_effect=model):
        agent.reconcile()
    assert {f.action: f.quote for f in state.findings} == {
        1: first,
        2: second,
        3: closing.body,
    }


@pytest.mark.parametrize(
    "scenario",
    [
        "valid",
        "incompatible",
        "invented",
        "incomplete",
        "veto",
        "correct",
        "refuse",
        "budget",
        "revoked",
    ],
)
def test_check_the_computed_result_before_confirming_a_decision(
    operator: TestClient, monkeypatch: pytest.MonkeyPatch, scenario: str
) -> None:
    owner, org = setup(operator)
    if scenario == "budget":
        monkeypatch.setenv("RESEARCH_LIMITS", '{"calls":7}')
    second = "30 kg" if scenario == "incompatible" else "30 minutes"
    documents = [
        publish(owner, org, "First", b"P1 : 15 minutes."),
        publish(owner, org, "Second", f"P2 : {second}.".encode()),
    ]
    publish(owner, org, "Unselected", b"P2 : 99 minutes.")
    drain()
    request = (
        "Quel est le total des durées P1 et P2 et reste-t-il inférieur à une heure ?"
    )
    decision = "Oui, les durées cumulées restent sous la limite."
    wrong = "Non, les durées cumulées dépassent la limite."
    repair = scenario in ("correct", "refuse", "budget", "revoked")
    complete = scenario in ("valid", "correct")
    observed: list[dict[str, Any]] = []
    original = generation.complete

    def reply(*args: Any, **kwargs: Any) -> str:
        instruction, payload = args[2], json.loads(args[3])
        assert "99 minutes" not in args[3]
        if instruction == research_plan.PLAN:
            return json.dumps(
                json.loads(original(*args, **kwargs)) | {"intent": "decision"}
            )
        if instruction == research_plan.EXTRACT:
            passage = payload["passages"][0]
            text = passage["text"]
            return json.dumps(
                {"claims": [{"source": passage["source"], "text": text, "quote": text}]}
            )
        if instruction == research_plan.CHECK:
            return json.dumps(
                {
                    "supported": [1, 2],
                    "covered": [1] if scenario == "incomplete" else [1, 2],
                    "conflicts": [],
                    "refine": [],
                    "calculation": {
                        "left": "15 minutes",
                        "right": "31 minutes" if scenario == "invented" else second,
                        "operation": "add",
                    },
                    "decision": wrong if repair else decision,
                }
            )
        assert instruction == research_plan.VERIFY_DECISION
        observed.append(payload)
        if repair and len(observed) == 1:
            if scenario == "revoked":
                owner.delete(org + "/documents/" + documents[0]).raise_for_status()
            return json.dumps({"valid": False, "correction": decision})
        return json.dumps({"valid": scenario not in ("veto", "refuse")})

    url = (
        owner.post(
            org + "/answers",
            json={"mode": "deep_think", "question": request, "document_ids": documents},
        )
        .raise_for_status()
        .headers["Location"]
    )
    with patch.object(generation, "complete", side_effect=reply):
        if scenario == "revoked":
            assert research.process()
            assert len(observed) == 1 and owner.get(url).status_code == 404
            return
        data = run(owner, url)
    turn = data["result"]["turns"][0]
    assert len(turn["citations"]) == 2 and wrong not in turn["answer"]
    assert (decision in turn["answer"]) == complete
    assert (
        "15 minutes + 30 minutes = 45 minutes [1] [2]" in turn["answer"]
    ) == complete
    assert (data["journal"]["phase"] == "completed") == complete
    assert data["journal"]["calls"] == 6 + len(observed)
    if scenario in ("incompatible", "invented", "incomplete"):
        assert not observed
    else:
        expected = (
            [wrong]
            if scenario == "budget"
            else [wrong, decision]
            if repair
            else [decision]
        )
        assert [p["decision"] for p in observed] == expected
        assert all(p["calculation"]["result"] == "45 minutes" for p in observed)
        if len(observed) == 2:
            assert observed[1] == observed[0] | {"decision": decision}


@pytest.mark.parametrize(
    "scenario",
    [
        "omitted",
        "substituted",
        "missing",
        "other_row",
        "status",
        "wide",
        "bare",
        "cell",
        "overlap",
    ],
)
def test_a_direct_lookup_cannot_change_the_employees_reference(
    operator: TestClient, scenario: str
) -> None:
    owner, org = setup(operator)
    flat = scenario in ("bare", "cell", "overlap")
    status = flat or scenario in ("status", "wide")
    correct = "JOB-641: paused." if status else "JOB-641: 20 minutes."
    other = "JOB-642: finished." if status else "JOB-642: 90 minutes."
    if flat:
        publish(owner, org, "Schedule", b"JOB-641: paused JOB-642: finished")
    elif scenario == "other_row" or status:
        publish(owner, org, "Schedule", f"{correct} {other}".encode())
    else:
        if scenario != "missing":
            publish(owner, org, "Initial run", correct.encode())
        publish(owner, org, "Another run", other.encode())
    drain()
    request = (
        "What is the status of JOB-641?" if status else "How long did JOB-641 run?"
    )
    sent: list[str] = []

    def reply(*args: Any, **kwargs: Any) -> str:
        instruction, payload = args[2], json.loads(args[3])
        if instruction == research_plan.PLAN:
            return json.dumps(
                {
                    "intent": "lookup",
                    "missions": [
                        {
                            "query": "JOB-642"
                            if scenario == "substituted"
                            else "job run",
                            "question": "Run details?",
                            "priority": "essential",
                            "depends_on": [],
                            "sources": "Job history",
                            "expected": "Details",
                        }
                    ],
                }
            )
        if instruction == research_plan.EXTRACT:
            passages = payload["passages"]
            sent.extend(p["text"] for p in passages)
            # Even a permissive reviewer must not be able to substitute a
            # different identifier, including within a single table.
            source = next((p for p in passages if other in p["text"]), passages[0])
            text = other if other in source["text"] else correct
            if flat:
                text = "paused" if scenario == "cell" else "finished"
            quote = source["text"] if scenario == "wide" else text
            if scenario == "overlap":
                quote = "paused JOB-642: finished"
            return json.dumps(
                {"claims": [{"source": source["source"], "text": text, "quote": quote}]}
            )
        assert instruction == research_plan.CHECK
        return '{"supported":[1],"covered":[1],"conflicts":[],"refine":[]}'

    with patch.object(generation, "complete", side_effect=reply):
        data = run(owner, start(owner, org, request))
    turn = data["result"]["turns"][0]
    assert other not in turn["answer"]
    if scenario == "omitted":
        assert sent == [correct]
        assert correct in turn["answer"] and len(turn["citations"]) == 1
    elif scenario == "cell":
        assert turn["answer"] == "paused [1]" and len(turn["citations"]) == 1
    else:
        assert turn["abstained"] and not turn["citations"]
        if scenario in ("substituted", "missing"):
            assert not sent
