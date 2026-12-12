import asyncio
import json
import os
import secrets
from typing import Any
from uuid import UUID

import httpx2
from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from pydantic import BaseModel, Field, HttpUrl, TypeAdapter, field_validator
from sqlalchemy import text
from sqlalchemy.orm import Session

from service.errors import Problem
from service.schemas import AvailableModels, Generation, Name, Settings


class Destination(BaseModel, extra="forbid"):
    endpoint: HttpUrl
    models: list[Name] = Field(min_length=1, max_length=100)
    token_field: str = Field(
        "max_tokens", pattern="^(max_tokens|max_completion_tokens)$"
    )

    @field_validator("endpoint")
    @classmethod
    def validate_endpoint(cls, url: HttpUrl) -> HttpUrl:
        if (
            url.scheme != "https"
            or url.username
            or url.password
            or url.query
            or url.fragment
        ):
            raise ValueError("An approved HTTPS endpoint is required")
        return url


def catalog() -> dict[str, Destination]:
    return TypeAdapter(dict[Name, Destination]).validate_json(
        os.getenv("GENERATION_PROVIDERS") or "{}"
    )


def cipher() -> AESGCM:
    try:
        key = bytes.fromhex(os.getenv("ENCRYPTION_KEY", ""))
        if len(key) != 32:
            raise ValueError
        return AESGCM(key)
    except ValueError:
        raise Problem("encryption", 503) from None


def binding(org: UUID, provider: str, destination: Destination) -> bytes:
    return json.dumps([str(org), provider, str(destination.endpoint)]).encode()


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
    )


def configure(db: Session, org: UUID, data: Generation) -> Settings:
    dest = catalog().get(data.provider)
    if not dest or data.model not in dest.models:
        raise Problem("unapproved", 422)
    previous = settings(db, org)
    sealed = None
    if data.key is not None:
        raw = data.key.get_secret_value()
        if not raw.isascii() or not raw.isprintable() or " " in raw:
            raise Problem("invalid_key", 422)
        nonce = secrets.token_bytes(12)
        sealed = nonce + cipher().encrypt(
            nonce, raw.encode(), binding(org, data.provider, dest)
        )
    elif not previous.configured or data.provider != previous.provider:
        raise Problem("key_required", 422)
    db.execute(
        text("""
        UPDATE organizations SET provider=:provider,model=:model,sealed_key=coalesce(:sealed,sealed_key)
        WHERE id=:org
    """),
        {"org": org, "provider": data.provider, "model": data.model, "sealed": sealed},
    )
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
    listing = payload is None
    url = str(dest.endpoint)
    if listing:
        suffix = "/chat/completions"
        if not url.endswith(suffix):
            raise Problem("provider_failed", 502)
        url = url.removesuffix(suffix) + "/models"
    headers = {"Authorization": "Bearer " + key, "Accept-Encoding": "identity"}
    try:
        async with (
            asyncio.timeout(12),
            httpx2.AsyncClient(
                timeout=8, trust_env=False, follow_redirects=False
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


async def probe(dest: Destination, model: str, key: str) -> None:
    document = await request_provider(
        dest,
        key,
        {
            "model": model,
            "messages": [{"role": "user", "content": "Reply with OK."}],
            dest.token_field: 32,
        },
    )
    try:
        message = document["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError):
        raise Problem("provider_failed", 502) from None
    if not isinstance(message, str) or not message.strip():
        raise Problem("provider_failed", 502)


async def list_models(dest: Destination, key: str) -> list[str]:
    data = (await request_provider(dest, key)).get("data")
    if not isinstance(data, list):
        raise Problem("provider_failed", 502)
    visible: set[str] = set()
    for entry in data:
        if not isinstance(entry, dict) or not isinstance(entry.get("id"), str):
            raise Problem("provider_failed", 502)
        capabilities = entry.get("capabilities")
        if (
            isinstance(capabilities, dict)
            and capabilities.get("completion_chat") is False
        ):
            continue
        visible.add(entry["id"])
    return [model for model in dict.fromkeys(dest.models) if model in visible]


def credentials(db: Session, org: UUID) -> tuple[str, str, Destination, str]:
    row = db.execute(
        text("SELECT provider,model,sealed_key FROM organizations WHERE id=:org"),
        {"org": org},
    ).one()
    dest = catalog().get(row.provider)
    if not row.sealed_key:
        raise Problem("key_required", 422)
    if not dest:
        raise Problem("unapproved", 422)
    sealed = bytes(row.sealed_key)
    try:
        raw = cipher().decrypt(
            sealed[:12], sealed[12:], binding(org, row.provider, dest)
        )
    except (InvalidTag, ValueError):
        raise Problem("encryption", 503) from None
    return row.provider, row.model, dest, raw.decode()


def discover_models(db: Session, org: UUID) -> AvailableModels:
    provider, _, dest, key = credentials(db, org)
    return AvailableModels(
        provider=provider, models=asyncio.run(list_models(dest, key))
    )


def test_connection(db: Session, org: UUID) -> None:
    _, model, dest, key = credentials(db, org)
    if model not in dest.models:
        raise Problem("unapproved", 422)
    asyncio.run(probe(dest, model, key))


def complete(db: Session, org: UUID, system: str, prompt: str) -> str:
    _, model, dest, key = credentials(db, org)
    if model not in dest.models:
        raise Problem("unapproved", 422)
    document = asyncio.run(
        request_provider(
            dest,
            key,
            {
                "model": model,
                "messages": [
                    {"role": "system", "content": system},
                    {"role": "user", "content": prompt},
                ],
                dest.token_field: 1200,
            },
        )
    )
    try:
        answer = document["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError):
        raise Problem("provider_failed", 502) from None
    if not isinstance(answer, str) or not answer.strip():
        raise Problem("provider_failed", 502)
    return answer
