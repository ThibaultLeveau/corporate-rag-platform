import asyncio
from time import monotonic
from unittest.mock import patch

import httpx2
import pytest

from service import generation
from service.errors import Problem
from service.generation import Destination, list_models, probe

dest = Destination.model_validate(
    {
        "endpoint": "https://provider.example.com/v1/chat/completions",
        "models": ["alpha"],
    }
)


@pytest.mark.parametrize(
    ("status", "code", "expected"),
    [
        (401, "invalid_api_key", "key_refused"),
        (401, "insufficient_permissions", "generation_denied"),
        (403, "", "generation_denied"),
        (403, "unsupported_country_region_territory", "provider_region"),
        (429, "credit_balance_exhausted", "provider_quota"),
        (429, "project_spend_limit_exceeded", "provider_quota"),
        (404, "model_not_found", "model_unavailable"),
        (429, "insufficient_quota", "provider_quota"),
        (429, "rate_limit_exceeded", "provider_limit"),
        (503, "", "provider_failed"),
    ],
)
def test_probe_errors(status: int, code: str, expected: str) -> None:
    def respond(request: httpx2.Request) -> httpx2.Response:
        return httpx2.Response(
            status, json={"error": {"code": code, "message": "private"}}
        )

    original = httpx2.AsyncClient
    with (
        patch(
            "service.generation.httpx2.AsyncClient",
            lambda **kw: original(transport=httpx2.MockTransport(respond), **kw),
        ),
        pytest.raises(Problem) as failure,
    ):
        asyncio.run(probe(dest, "alpha", "private"))
    assert failure.value.code == expected


@pytest.mark.parametrize(
    ("status", "content", "expected"),
    [
        (200, b'{"data":[]}', ""),
        (200, b'{"data":[{"id":"other"}]}', ""),
        (200, b'{"data":[{}]}', "provider_failed"),
        (200, b"x" * 1048577, "provider_failed"),
        (200, b"{}", "provider_failed"),
        (401, b"private", "key_refused"),
        (403, b"private", "listing_denied"),
        (404, b"private", "provider_failed"),
    ],
    ids=[
        "empty",
        "unapproved",
        "malformed",
        "oversize",
        "missing",
        "authentication",
        "permission",
        "unsupported",
    ],
)
def test_listing(status: int, content: bytes, expected: str) -> None:
    def respond(request: httpx2.Request) -> httpx2.Response:
        return httpx2.Response(status, content=content)

    original = httpx2.AsyncClient
    with patch(
        "service.generation.httpx2.AsyncClient",
        lambda **kw: original(transport=httpx2.MockTransport(respond), **kw),
    ):
        if expected:
            with pytest.raises(Problem) as failure:
                asyncio.run(list_models(dest, "private"))
            assert failure.value.code == expected
        else:
            assert asyncio.run(list_models(dest, "private")) == []


def test_slow_research_generation() -> None:
    # Model the transport's read timeout without sleeping for 14s in CI.
    def respond(request: httpx2.Request) -> httpx2.Response:
        timeout = request.extensions["timeout"]
        assert timeout["connect"] == timeout["write"] == 8
        if timeout["read"] < 14:
            raise httpx2.ReadTimeout("slow model")
        assert timeout["read"] <= 25
        return httpx2.Response(200, json={"ok": True})

    original = httpx2.AsyncClient
    with patch(
        "service.generation.httpx2.AsyncClient",
        lambda **kw: original(transport=httpx2.MockTransport(respond), **kw),
    ):
        with pytest.raises(Problem):
            asyncio.run(generation.request_provider(dest, "fake", {"messages": []}))
        token = generation.deadline.set(monotonic() + 90)
        try:
            with pytest.raises(Problem):
                asyncio.run(generation.request_provider(dest, "fake", {"input": []}))
            assert asyncio.run(
                generation.request_provider(dest, "fake", {"messages": []})
            ) == {"ok": True}
        finally:
            generation.deadline.reset(token)


def test_research_generation_deadline() -> None:
    sent = []

    async def stalled(request: httpx2.Request) -> httpx2.Response:
        sent.append(request.method)
        await asyncio.sleep(1)
        return httpx2.Response(200, json={"ok": True})

    original = httpx2.AsyncClient
    with patch(
        "service.generation.httpx2.AsyncClient",
        lambda **kw: original(transport=httpx2.MockTransport(stalled), **kw),
    ):
        for seconds in (-1, 0.1):
            token = generation.deadline.set(monotonic() + seconds)
            try:
                with pytest.raises(Problem) as failure:
                    asyncio.run(
                        generation.request_provider(dest, "fake", {"messages": []})
                    )
                assert failure.value.code == "provider_failed"
            finally:
                generation.deadline.reset(token)
    assert sent == ["POST"]
