"""Cross-provider, cross-purpose and cross-organization acceptance cases."""

import json
import secrets
from typing import Any
from unittest.mock import patch

import httpx2
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from service import embeddings, generation, index_changes
from service.db import engine
from service.errors import Problem
from tests import fixtures
from tests.test_access import add, organization
from tests.test_knowledge import drain, file, publish

OPENAI = {"provider": "OpenAI", "model": "gpt-4.1-mini"}
CLAUDE = {"provider": "Claude", "model": "claude-sonnet-4-6"}
MISTRAL = {"provider": "Mistral", "model": "mistral-small-latest"}
INDEX = {"provider": "OpenAI", "model": "text-embedding-3-small"}


def test_provider_isolation(
    operator: TestClient, caplog: pytest.LogCaptureFixture
) -> None:
    owner, org = organization(operator)
    other, _ = organization(operator, "Orion")
    secret = secrets.token_urlsafe(34)
    for client, status in [
        (add(owner, org, "admin"), 403),
        (add(owner, org), 403),
        (operator, 404),
        (other, 404),
    ]:
        path = org + "/providers/embedding"
        for response in [
            client.put(path, json={"provider": "OpenAI", "key": secret}),
            client.post(path + "/models", json={"provider": "OpenAI"}),
            client.post(path + "/test", json=INDEX),
            client.delete(path + "?provider=OpenAI"),
            client.get(org + "/embeddings"),
            client.put(org + "/embeddings", json=INDEX),
            client.delete(org + "/embeddings/job"),
        ]:
            assert response.status_code == status and secret not in response.text
    for bad in [
        {"provider": "Claude", "key": secret},
        {"provider": "OpenAI", "key": secret, "endpoint": "https://other.example.com"},
        {"provider": "Mistral", "key": "bad key"},
    ]:
        assert owner.put(path, json=bad).status_code == 422
    assert "Claude" not in owner.get(org + "/embeddings").json()["providers"]
    assert owner.put(org + "/embeddings", json=OPENAI).status_code == 422
    assert (
        owner.put(org + "/generation", json={**INDEX, "key": secret}).status_code == 422
    )
    assert owner.put(org + "/embeddings", json=INDEX).status_code == 422
    assert secret not in caplog.text


def test_native_protocols_and_return_to_openai(
    operator: TestClient, caplog: pytest.LogCaptureFixture
) -> None:
    owner, org = organization(operator)
    path = org + "/generation"
    vault = org + "/providers/generation"
    keys = {p: secrets.token_urlsafe(32) for p in ("Claude", "Mistral", "OpenAI")}
    assert owner.put(path, json={**OPENAI, "key": keys["OpenAI"]}).is_success
    assert owner.put(path, json=CLAUDE).status_code == 422
    for name in ("Claude", "Mistral"):
        assert owner.put(vault, json={"provider": name, "key": keys[name]}).is_success
    before = owner.get(path)
    assert (
        before.json()["provider"] == "OpenAI"
        and set(before.json()["connected"]) == keys.keys()
    )
    with engine.connect() as conn:
        sealed = conn.scalar(
            text("SELECT sealed_key FROM organizations WHERE id=:id"),
            {"id": org.split("/")[-1]},
        )
    requests = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        requests.append(request.url.host)
        if request.url.host == "api.anthropic.com":
            assert request.headers["x-api-key"] == keys["Claude"]
            assert request.headers["anthropic-version"] == "2023-06-01"
            assert "authorization" not in request.headers
            if request.method == "GET":
                assert request.url.path == "/v1/models"
                return httpx2.Response(
                    200, json={"data": [{"id": CLAUDE["model"]}, {"id": "unapproved"}]}
                )
            assert request.url.path == "/v1/messages"
            payload = json.loads(request.content)
            assert payload["model"] == CLAUDE["model"] and payload["max_tokens"] > 0
            assert (
                len(payload["messages"]) == 1
                and payload["messages"][0]["role"] == "user"
            )
            answer = "OK"
            if "system" in payload:
                assert (
                    "ONLY" in payload["system"]
                    and "15 minutes" in payload["messages"][0]["content"]
                )
                answer = json.dumps(
                    {
                        "claims": [
                            {"source": 1, "text": "15 minutes", "quote": "15 minutes"}
                        ]
                    }
                )
            return httpx2.Response(
                200,
                json={
                    "content": [
                        {"type": "thinking", "thinking": "private"},
                        {"type": "text", "text": answer},
                    ]
                },
            )
        assert request.url.path == "/v1/chat/completions"
        provider = {"api.openai.com": "OpenAI", "api.mistral.ai": "Mistral"}[
            request.url.host
        ]
        assert request.headers["authorization"] == "Bearer " + keys[provider]
        assert "x-api-key" not in request.headers
        return httpx2.Response(200, json={"choices": [{"message": {"content": "OK"}}]})

    client = httpx2.AsyncClient
    with (
        patch.object(
            httpx2,
            "AsyncClient",
            lambda **kw: client(transport=httpx2.MockTransport(handler), **kw),
        ),
        patch.object(embeddings, "remote", fixtures.vectors),
    ):
        assert owner.post(vault + "/models", json={"provider": "Claude"}).json()[
            "models"
        ] == [CLAUDE["model"]]
        assert owner.post(vault + "/test", json=CLAUDE).is_success
        assert owner.put(path, json=CLAUDE).is_success
        publish(owner, org, "Incident", b"P1 : 15 minutes.")
        drain()
        answer = owner.post(org + "/answers", json={"question": "What is P1?"})
        assert answer.json()["turns"][0]["answer"] == "15 minutes [1]"
        assert owner.put(path, json=MISTRAL).is_success
        assert owner.post(path + "/test").is_success
        assert owner.put(path, json=OPENAI).is_success
        assert owner.post(path + "/test").is_success
        assert owner.delete(vault + "?provider=Mistral").is_success
        assert owner.put(path, json=MISTRAL).status_code == 422
        assert owner.get(path).json()["provider"] == "OpenAI"
    assert requests == ["api.anthropic.com"] * 3 + ["api.mistral.ai", "api.openai.com"]
    with engine.connect() as conn:
        assert (
            conn.scalar(
                text("SELECT sealed_key FROM organizations WHERE id=:id"),
                {"id": org.split("/")[-1]},
            )
            == sealed
        )
    for value in keys.values():
        assert value not in caplog.text + before.text + answer.text


def test_embedding_keys_and_scope(operator: TestClient) -> None:
    owner, org = organization(operator)
    other, path = organization(operator, "Orion")
    vault = org + "/providers/embedding"
    key = secrets.token_urlsafe(24)
    assert owner.put(
        org + "/generation", json={**OPENAI, "key": secrets.token_urlsafe(24)}
    ).is_success
    assert owner.put(org + "/embeddings", json=INDEX).json()["code"] == "key_required"

    def handler(request: httpx2.Request) -> httpx2.Response:
        assert request.headers["authorization"] == "Bearer " + key
        if request.method == "GET":
            assert str(request.url) == "https://api.openai.com/v1/models"
            return httpx2.Response(
                200, json={"data": [{"id": INDEX["model"]}, {"id": "gpt-4.1-mini"}]}
            )
        assert str(request.url) == "https://api.openai.com/v1/embeddings"
        payload = json.loads(request.content)
        assert payload["model"] == INDEX["model"]
        return httpx2.Response(
            200, json={"data": [{"index": 0, "embedding": [0.5, 0.2]}]}
        )

    client = httpx2.AsyncClient
    with patch.object(
        httpx2,
        "AsyncClient",
        lambda **kw: client(transport=httpx2.MockTransport(handler), **kw),
    ):
        for _ in range(2):
            key = secrets.token_urlsafe(24)
            assert owner.put(vault, json={"provider": "OpenAI", "key": key}).is_success
            assert key not in owner.get(org + "/embeddings").text
            assert owner.post(vault + "/models", json={"provider": "OpenAI"}).json()[
                "models"
            ] == [INDEX["model"]]
            assert owner.post(vault + "/test", json=INDEX).is_success
        assert owner.put(org + "/embeddings", json=INDEX).is_success
        assert other.get(path + "/embeddings").json()["connected"] == []
        assert other.put(path + "/embeddings", json=INDEX).status_code == 422
        publish(owner, org, "Runbook", b"P1 : 15 minutes")
        drain()
        assert (
            owner.post(org + "/search", json={"question": "P1"}).json()[0]["title"]
            == "Runbook"
        )
        assert owner.delete(vault + "?provider=OpenAI").is_success
        assert owner.post(org + "/search", json={"question": "P1"}).status_code == 503
        assert owner.get(org + "/generation").json()["configured"]


def test_reindex_cutover_cancellation_and_failure(operator: TestClient) -> None:
    owner, org = organization(operator)
    peer, other = organization(operator, "Orion")
    url = org + "/embeddings"
    change = {"provider": "Mistral", "model": "mistral-embed", "reindex": True}
    assert owner.put(
        org + "/providers/embedding", json={"provider": "Mistral", "key": "dedicated"}
    ).is_success
    sent = []

    async def remote(
        dest: generation.Destination,
        key: str,
        payload: dict[str, Any],
        **kwargs: object,
    ) -> dict[str, Any]:
        assert (
            str(dest.endpoint) == "https://api.mistral.ai/v1/embeddings"
            and key == "dedicated"
        )
        sent.extend(payload["input"])
        return {
            "data": [
                {"index": i, "embedding": [0.25, 1.0]}
                for i in range(len(payload["input"]))
            ]
        }

    with (
        patch.object(embeddings, "remote", fixtures.vectors),
        patch.object(generation, "request_provider", remote),
    ):
        publish(owner, org, "A", b"Atlas P1")
        publish(peer, other, "B", b"Orion P1")
        assert owner.put(url, json=change).status_code == 409
        drain()
        assert (
            owner.put(url, json={**change, "reindex": False}).json()["code"]
            == "reindex_required"
        )
        assert owner.put(url, json=change).json()["job"]["state"] == "pending"
        assert (
            owner.post(
                org + "/documents", json={"title": "New", **file(b"new")}
            ).status_code
            == 409
        )
        late = index_changes.claim()
        assert late and not index_changes.claim()
        assert owner.delete(url + "/job").is_success
        with pytest.raises(Problem):
            index_changes.batch(late)
        assert not sent
        assert owner.put(url, json=change).is_success
        with patch.object(
            embeddings, "encode", side_effect=Problem("key_required", 422)
        ):
            assert index_changes.process()
        assert owner.get(url).json()["job"]["state"] == "failed"
        assert owner.get(url).json()["model"] == "fixture"
        assert owner.put(url, json=change).is_success
        assert index_changes.process()
        assert sent == ["Atlas P1"]
        assert owner.get(url).json()["model"] == "fixture"
        assert owner.post(org + "/search", json={"question": "P1"}).is_success
        assert index_changes.process()
        assert owner.get(url).json()["model"] == "mistral-embed"
        assert (
            owner.post(org + "/search", json={"question": "P1"}).json()[0]["title"]
            == "A"
        )
        assert sent == ["Atlas P1", "P1"]
        assert peer.get(other + "/embeddings").json()["model"] == "fixture"
        assert peer.post(other + "/search", json={"question": "P1"}).is_success
        assert owner.put(
            url, json={"provider": None, "model": None, "reindex": True}
        ).is_success
        assert index_changes.process() and index_changes.process()
        assert owner.get(url).json()["model"] == "fixture"
        with engine.connect() as conn:
            assert not conn.scalar(text("SELECT 1 FROM staged_vectors LIMIT 1"))


def test_reindex_lost_lease_and_owner_revocation(operator: TestClient) -> None:
    owner, org = organization(operator)
    url = org + "/embeddings"
    change = {"provider": "OpenAI", "model": "text-embedding-3-small", "reindex": True}
    assert owner.put(
        org + "/providers/embedding", json={"provider": "OpenAI", "key": "dedicated"}
    ).is_success
    with patch.object(embeddings, "remote", fixtures.vectors):
        publish(owner, org, "Atlas", b"Atlas P1")
        drain()
    assert owner.put(url, json=change).is_success
    old = index_changes.claim()
    assert old
    with engine.begin() as conn:
        conn.execute(
            text("UPDATE embedding_jobs SET available=now() WHERE org_id=:org"),
            old.model_dump(),
        )
    current = index_changes.claim()
    assert current and current.lease != old.lease
    with patch.object(embeddings, "encode") as outbound:
        with pytest.raises(Problem):
            index_changes.batch(old)
        with engine.begin() as conn:
            conn.execute(
                text(
                    "UPDATE memberships SET active=false WHERE org_id=:org AND role='owner'"
                ),
                current.model_dump(),
            )
        with pytest.raises(Problem):
            index_changes.batch(current)
        outbound.assert_not_called()
    with engine.begin() as conn:
        conn.execute(
            text(
                "UPDATE memberships SET active=true WHERE org_id=:org AND role='owner'"
            ),
            current.model_dump(),
        )

    def cancel_during_request(*args: object, **kwargs: object) -> embeddings.Vectors:
        assert owner.delete(url + "/job").is_success
        return [[0.1, 0.2]]

    with (
        patch.object(embeddings, "encode", side_effect=cancel_during_request),
        pytest.raises(Problem),
    ):
        index_changes.batch(current)
    state = owner.get(url).json()
    assert state["job"] is None and state["model"] == "fixture"
    with engine.connect() as conn:
        assert not conn.scalar(
            text("SELECT 1 FROM staged_vectors WHERE org_id=:org"), current.model_dump()
        )


@pytest.mark.parametrize(
    "purpose,selection",
    [
        ("generation", MISTRAL),
        ("embedding", {"provider": "Mistral", "model": "mistral-embed"}),
    ],
)
def test_mistral_aliases_and_redirects(
    operator: TestClient, purpose: str, selection: dict[str, str]
) -> None:
    owner, org = organization(operator)
    path = org + "/providers/" + purpose
    assert owner.put(
        path, json={"provider": "Mistral", "key": secrets.token_urlsafe(24)}
    ).is_success
    calls = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        calls.append(request.url.host)
        assert request.url.host == "api.mistral.ai"
        if request.method == "GET":
            return httpx2.Response(
                200,
                json={
                    "data": [
                        {
                            "id": "mistral-small-2025",
                            "aliases": ["mistral-small-latest", "unknown"],
                            "capabilities": {
                                "completion_chat": True,
                                "embedding": False,
                            },
                        },
                        {
                            "id": "mistral-large-latest",
                            "capabilities": {"completion_chat": False},
                        },
                        {
                            "id": "mistral-embed",
                            "capabilities": {
                                "embedding": True,
                                "completion_chat": False,
                            },
                        },
                        {"id": "codestral-embed", "capabilities": {"embedding": False}},
                    ]
                },
            )
        return httpx2.Response(307, headers={"Location": "https://other.example.com/"})

    client = httpx2.AsyncClient
    with patch.object(
        httpx2,
        "AsyncClient",
        lambda **kw: client(transport=httpx2.MockTransport(handler), **kw),
    ):
        assert owner.post(path + "/models", json={"provider": "Mistral"}).json()[
            "models"
        ] == [selection["model"]]
        assert (
            owner.post(path + "/test", json=selection).json()["code"]
            == "provider_failed"
        )
    assert calls == ["api.mistral.ai"] * 2
