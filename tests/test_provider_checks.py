"""A provider response is evidence only for the tested connection and owner."""

import secrets
from concurrent.futures import ThreadPoolExecutor
from threading import Event
from typing import Any
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.pool import QueuePool

from service import generation
from service.db import engine
from service.errors import Problem
from tests import fixtures
from tests.test_access import organization
from tests.test_providers import INDEX, OPENAI


@pytest.mark.parametrize(
    "route", ["generation", "providers/generation", "providers/embedding"]
)
@pytest.mark.parametrize("operation", ["test", "models"])
def test_rotation_during_io_invalidates_only_that_connection(
    operator: TestClient, route: str, operation: str, caplog: pytest.LogCaptureFixture
) -> None:
    owner, org = organization(operator)
    selected = INDEX if route.endswith("embedding") else OPENAI
    target = org + "/" + route
    vault = org + "/providers/" + route.split("/")[-1]
    url = target + "/" + operation
    before, after = secrets.token_urlsafe(27), secrets.token_urlsafe(27)
    owner.put(
        target,
        json={
            **(selected if route == "generation" else {"provider": "OpenAI"}),
            "key": before,
        },
    ).raise_for_status()
    body = (
        None
        if route == "generation"
        else selected
        if operation == "test"
        else {"provider": "OpenAI"}
    )
    started, release = Event(), Event()
    calls: list[bool] = []

    async def hold(
        dest: generation.Destination,
        key: str,
        payload: dict[str, Any] | None = None,
        *,
        limit_bytes: int = 65536,
    ) -> dict[str, Any]:
        calls.append(key == (after if started.is_set() else before))
        started.set()
        assert release.wait(5)
        return await fixtures.reply(dest, key, payload, limit_bytes=limit_bytes)

    with (
        ThreadPoolExecutor(1) as pool,
        patch.object(generation, "request_provider", hold),
    ):
        request = pool.submit(owner.post, url, json=body)
        try:
            assert started.wait(5)
            assert isinstance(engine.pool, QueuePool)
            assert engine.pool.checkedout() == 0
            owner.put(
                vault, json={"provider": "OpenAI", "key": after}
            ).raise_for_status()
        finally:
            release.set()
        result = request.result(timeout=5)
        assert result.status_code == 409 and result.json() == {
            "code": "provider_changed"
        }
        current = owner.post(url, json=body).raise_for_status()
        assert calls == [True, True]
        for secret in before, after:
            assert secret not in caplog.text + result.text + current.text


@pytest.mark.parametrize(
    "action", ["logout", "logout_error", "model", "remove", "other_purpose"]
)
def test_recheck_active_session_and_current_target(
    operator: TestClient, action: str
) -> None:
    owner, org = organization(operator)
    path = org + "/generation"
    owner.put(
        path, json={**OPENAI, "key": secrets.token_urlsafe(28)}
    ).raise_for_status()
    started, release = Event(), Event()

    async def hold(dest: generation.Destination, token: str) -> dict[str, Any]:
        started.set()
        assert release.wait(5)
        if action == "logout_error":
            raise Problem("provider_failed", 502)
        return await fixtures.reply(dest, token)

    with (
        ThreadPoolExecutor(1) as pool,
        patch.object(generation, "request_provider", hold),
    ):
        request = pool.submit(owner.post, path + "/models")
        try:
            assert started.wait(5)
            if action.startswith("logout"):
                owner.delete("/api/v1/session").raise_for_status()
            elif action == "model":
                owner.put(path, json={**OPENAI, "model": "gpt-4.1"}).raise_for_status()
            elif action == "other_purpose":
                owner.put(
                    org + "/providers/embedding",
                    json={"provider": "OpenAI", "key": "unrelated"},
                ).raise_for_status()
            else:
                owner.delete(path + "/key").raise_for_status()
        finally:
            release.set()
        reply = request.result(timeout=5)
        if action.startswith("logout"):
            assert reply.status_code == 404 and reply.json() == {"code": "not_found"}
        elif action == "other_purpose":
            assert reply.status_code == 200 and reply.json()["models"]
        else:
            assert reply.status_code == 409 and reply.json() == {
                "code": "provider_changed"
            }
