import asyncio
import json
import os
import secrets
from uuid import UUID

import httpx2
from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from pydantic import BaseModel, Field, HttpUrl, TypeAdapter, field_validator
from sqlalchemy import text
from sqlalchemy.orm import Session

from service.errors import Problem
from service.schemas import Generation, Name, Settings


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


async def probe(dest: Destination, model: str, key: str) -> None:
    payload = {
        "model": model,
        "messages": [{"role": "user", "content": "Reply with OK."}],
        dest.token_field: 32,
    }
    headers = {"Authorization": "Bearer " + key, "Accept-Encoding": "identity"}
    try:
        async with (
            asyncio.timeout(12),
            httpx2.AsyncClient(
                timeout=8, trust_env=False, follow_redirects=False
            ) as client,
            client.stream(
                "POST", str(dest.endpoint), json=payload, headers=headers
            ) as response,
        ):
            if response.status_code in {401, 403}:
                raise Problem("key_refused", 424)
            if (
                response.status_code != 200
                or response.headers.get("content-encoding", "identity") != "identity"
            ):
                raise Problem("provider_failed", 502)
            body = bytearray()
            async for part in response.aiter_bytes():
                body.extend(part)
                if len(body) > 65536:
                    raise Problem("provider_failed", 502)
            message = json.loads(body)["choices"][0]["message"]["content"]
            if not isinstance(message, str) or not message.strip():
                raise Problem("provider_failed", 502)
    except (
        httpx2.HTTPError,
        TimeoutError,
        KeyError,
        IndexError,
        TypeError,
        ValueError,
        RecursionError,
    ):
        raise Problem("provider_failed", 502) from None


def test_connection(db: Session, org: UUID) -> None:
    row = db.execute(
        text("SELECT provider,model,sealed_key FROM organizations WHERE id=:org"),
        {"org": org},
    ).one()
    dest = catalog().get(row.provider)
    if not row.sealed_key:
        raise Problem("key_required", 422)
    if not dest or row.model not in dest.models:
        raise Problem("unapproved", 422)
    sealed = bytes(row.sealed_key)
    try:
        raw = cipher().decrypt(
            sealed[:12], sealed[12:], binding(org, row.provider, dest)
        )
    except (InvalidTag, ValueError):
        raise Problem("encryption", 503) from None
    asyncio.run(probe(dest, row.model, raw.decode()))
