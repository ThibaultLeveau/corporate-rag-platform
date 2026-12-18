import asyncio
import json
import re
from contextvars import ContextVar
from time import monotonic
from typing import Any
from uuid import UUID

import httpx2
from sqlalchemy import text
from sqlalchemy.orm import Session

from service import provider_budget, providers
from service.errors import Problem
from service.providers import Destination, catalog
from service.schemas import Generation, Settings

__all__ = ["Destination"]
deadline: ContextVar[float | None] = ContextVar("inference_deadline", default=None)


def settings(db: Session, org: UUID) -> Settings:
    row = db.execute(
        text(
            "SELECT provider,model,sealed_key IS NOT NULL AS configured FROM organizations WHERE id=:org"
        ),
        {"org": org},
    ).one()
    return Settings(
        providers={name: dest.models for name, dest in catalog().items()},
        provider=row.provider,
        model=row.model,
        configured=row.configured,
        connected=providers.connected(db, org, "generation"),
    )


def configure(db: Session, org: UUID, data: Generation) -> Settings:
    providers.destination("generation", data.provider, data.model)
    if data.key:
        providers.save(db, org, "generation", data.provider, data.key)
    providers.activate(db, org, data.provider, data.model)
    return settings(db, org)


def remove_key(db: Session, org: UUID) -> Settings:
    db.execute(
        text("UPDATE organizations SET sealed_key=NULL WHERE id=:org"), {"org": org}
    )
    return settings(db, org)


def provider_error(status: int, body: bytearray, listing: bool) -> Problem:
    # Never surface arbitrary provider messages, which can include credentials.
    try:
        error = json.loads(body)["error"]["code"]
    except (ValueError, KeyError, TypeError, RecursionError):
        error = None
    if status in (401, 403):
        if error == "unsupported_country_region_territory":
            return Problem("provider_region", 424)
        if status == 401 and error not in ("insufficient_permissions", "missing_scope"):
            return Problem("key_refused", 424)
        return Problem("listing_denied" if listing else "generation_denied", 424)
    if status == 404 and not listing:
        return Problem("model_unavailable", 424)
    if status == 429:
        if error in (
            "insufficient_quota",
            "billing_hard_limit_reached",
            "credit_balance_exhausted",
            "organization_spend_limit_exceeded",
            "organization_usage_limit_exceeded",
            "project_spend_limit_exceeded",
            "api_key_spend_limit_exceeded",
        ):
            return Problem("provider_quota", 424)
        return Problem("provider_limit", 424)
    return Problem("provider_failed", 502)


async def request_provider(
    dest: Destination,
    key: str,
    payload: dict[str, object] | None = None,
    *,
    limit_bytes: int = 65536,
) -> dict[str, Any]:
    expires = deadline.get()
    listing = payload is None
    # Background generation may take longer than an interactive response.
    # Leave ten seconds of the worker's 35-second lease for checkpointing.
    research = expires is not None and payload is not None and "messages" in payload
    duration = 25.0 if research else 12.0
    if expires is not None:
        duration = min(duration, expires - monotonic())
        if duration <= 0:
            raise Problem("provider_failed", 502)
    timeout = httpx2.Timeout(8, read=duration if research else 8)
    url = str(dest.endpoint)
    if listing:
        suffix = {
            "messages": "/messages",
            "embeddings": "/embeddings",
            "chat": "/chat/completions",
        }[dest.protocol]
        if not url.endswith(suffix):
            raise Problem("provider_failed", 502)
        url = url.removesuffix(suffix) + "/models"
        if dest.protocol == "messages":
            url += "?limit=100"
    headers = {"Accept-Encoding": "identity"}
    if dest.protocol == "messages":
        headers.update({"x-api-key": key, "anthropic-version": "2023-06-01"})
    else:
        headers["Authorization"] = "Bearer " + key
    try:
        async with (
            asyncio.timeout(duration),
            httpx2.AsyncClient(
                timeout=timeout, trust_env=False, follow_redirects=False
            ) as client,
            client.stream(
                "GET" if listing else "POST", url, json=payload, headers=headers
            ) as response,
        ):
            status = response.status_code
            body = bytearray()
            if status not in (200, 401, 403, 429):
                raise provider_error(status, body, listing)
            if response.headers.get("content-encoding", "identity") != "identity":
                raise Problem("provider_failed", 502)
            limit = 1048576 if listing and status == 200 else limit_bytes
            async for part in response.aiter_bytes():
                body.extend(part)
                if len(body) > limit:
                    raise Problem("provider_failed", 502)
            if status != 200:
                raise provider_error(status, body, listing)
            document = json.loads(body)
            if not isinstance(document, dict):
                raise Problem("provider_failed", 502)
            return document
    except (httpx2.HTTPError, TimeoutError, ValueError, RecursionError):
        raise Problem("provider_failed", 502) from None


def answer_text(dest: Destination, document: dict[str, Any]) -> str:
    try:
        if dest.protocol == "messages":
            blocks = document["content"]
            if not isinstance(blocks, list) or document.get("stop_reason") in (
                "max_tokens",
                "refusal",
                "tool_use",
            ):
                raise Problem("provider_failed", 502)
            message = "".join(
                block["text"] for block in blocks if block["type"] == "text"
            )
        else:
            message = document["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError):
        raise Problem("provider_failed", 502) from None
    if not isinstance(message, str) or not message.strip():
        raise Problem("provider_failed", 502)
    return message


async def probe(dest: Destination, model: str, key: str) -> None:
    document = await request_provider(
        dest,
        key,
        {
            "model": model,
            "messages": [{"role": "user", "content": "Reply with OK."}],
            dest.token_field: 256
            if dest.protocol == "messages" or model.startswith("gpt-5")
            else 32,
        },
    )
    answer_text(dest, document)


async def list_models(dest: Destination, key: str) -> list[str]:
    data = (await request_provider(dest, key)).get("data")
    if not isinstance(data, list):
        raise Problem("provider_failed", 502)
    visible: set[str] = set()
    for entry in data:
        if not isinstance(entry, dict) or not isinstance(entry.get("id"), str):
            raise Problem("provider_failed", 502)
        capabilities = entry.get("capabilities")
        flag = "embedding" if dest.protocol == "embeddings" else "completion_chat"
        if isinstance(capabilities, dict) and capabilities.get(flag) is False:
            continue
        if entry.get("status") == "retired":
            continue
        visible.add(entry["id"])
        # Mistral publishes rolling names in aliases on some catalog entries.
        aliases = entry.get("aliases")
        if dest.endpoint.host == "api.mistral.ai" and isinstance(aliases, list):
            visible.update(alias for alias in aliases if isinstance(alias, str))
    return [model for model in dict.fromkeys(dest.models) if model in visible]


def credentials(db: Session, org: UUID) -> tuple[str, str, Destination, str]:
    row = db.execute(
        text(
            "SELECT provider,model FROM organizations WHERE id=:org AND sealed_key IS NOT NULL"
        ),
        {"org": org},
    ).one_or_none()
    if not row:
        raise Problem("key_required", 422)
    dest = providers.destination("generation", row.provider, row.model)
    return (
        row.provider,
        row.model,
        dest,
        providers.open_key(db, org, "generation", row.provider, dest),
    )


def complete(
    db: Session,
    org: UUID,
    system: str,
    prompt: str,
    *,
    light: bool = False,
    max_tokens: int = 1200,
) -> str:
    _, model, dest, key = credentials(db, org)
    db.close()
    if light:
        # Keep the active provider, endpoint and organization's key. Never
        # substitute an unapproved model or silently route via a large one.
        small = next(
            (
                m
                for m in dest.models
                if re.search(r"nano|mini|small|haiku|lite", m, re.IGNORECASE)
            ),
            None,
        )
        if small is None:
            raise Problem("model_unavailable", 424)
        model = small
    messages = [{"role": "user", "content": prompt}]
    payload: dict[str, object] = {
        "model": model,
        "messages": messages,
        dest.token_field: max_tokens,
    }
    if dest.protocol == "messages":
        payload["system"] = system
    else:
        messages.insert(0, {"role": "system", "content": system})
    provider_budget.consume(org, "generation", shared=False)
    return answer_text(dest, asyncio.run(request_provider(dest, key, payload)))
