"""Approved provider destinations and independently sealed, organization-scoped keys."""

import json
import os
import secrets
from typing import Literal
from uuid import UUID

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from pydantic import BaseModel, Field, HttpUrl, SecretStr, TypeAdapter, field_validator
from sqlalchemy import text
from sqlalchemy.orm import Session

from service.errors import Problem
from service.schemas import Name, Purpose


class Destination(BaseModel, extra="forbid"):
    endpoint: HttpUrl
    models: list[Name] = Field(min_length=1, max_length=100)
    token_field: Literal["max_tokens", "max_completion_tokens"] = "max_tokens"
    protocol: Literal["chat", "messages", "embeddings"] = "chat"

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


GENERATORS = {
    "OpenAI": Destination(
        endpoint=HttpUrl("https://api.openai.com/v1/chat/completions"),
        models=["gpt-4.1-mini", "gpt-4.1", "gpt-5-mini", "gpt-5"],
        token_field="max_completion_tokens",
    ),
    "Mistral": Destination(
        endpoint=HttpUrl("https://api.mistral.ai/v1/chat/completions"),
        models=["mistral-small-latest", "mistral-large-latest"],
    ),
    "Claude": Destination(
        endpoint=HttpUrl("https://api.anthropic.com/v1/messages"),
        models=[
            "claude-sonnet-5-5",
            "claude-haiku-5-5",
            "claude-opus-5-5",
            "claude-sonnet-4-6",
            "claude-opus-4-6",
            "claude-haiku-4-5",
        ],
        protocol="messages",
    ),
}
ENCODERS = {
    "OpenAI": Destination(
        endpoint=HttpUrl("https://api.openai.com/v1/embeddings"),
        models=["text-embedding-3-small", "text-embedding-3-large"],
        protocol="embeddings",
    ),
    "Mistral": Destination(
        endpoint=HttpUrl("https://api.mistral.ai/v1/embeddings"),
        models=["mistral-embed", "codestral-embed"],
        protocol="embeddings",
    ),
}


def catalog(purpose: Purpose = "generation") -> dict[str, Destination]:
    approved = TypeAdapter(list[Name]).validate_json(os.getenv("AI_PROVIDERS") or "[]")
    presets = GENERATORS if purpose == "generation" else ENCODERS
    result = {name: presets[name] for name in approved if name in presets}
    if purpose == "generation":
        # Preserve the operator's original name, endpoint, model restrictions and token field.
        custom = TypeAdapter(dict[Name, Destination]).validate_json(
            os.getenv("GENERATION_PROVIDERS") or "{}"
        )
        for name, dest in custom.items():
            if dest.protocol == "embeddings":
                continue
            if dest.endpoint == GENERATORS["Claude"].endpoint:
                dest.protocol = "messages"
            result[name] = dest
    return result


def destination(
    purpose: Purpose, provider: str, model: str | None = None
) -> Destination:
    dest = catalog(purpose).get(provider)
    if dest is None or (model is not None and model not in dest.models):
        raise Problem("unapproved", 422)
    return dest


def cipher(purpose: Purpose) -> AESGCM:
    name = "ENCRYPTION_KEY" if purpose == "generation" else "EMBEDDING_ENCRYPTION_KEY"
    try:
        key = bytes.fromhex(os.getenv(name, ""))
        if len(key) != 32:
            raise ValueError
        return AESGCM(key)
    except ValueError:
        raise Problem("encryption", 503) from None


def binding(org: UUID, purpose: Purpose, provider: str, dest: Destination) -> bytes:
    # Keep the exact pre-0004 authenticated data for existing OpenAI keys.
    fields = [str(org), provider, str(dest.endpoint)]
    if purpose == "embedding":
        fields.append(purpose)
    return json.dumps(fields).encode()


def connected(db: Session, org: UUID, purpose: Purpose) -> list[str]:
    return list(
        db.scalars(
            text("""SELECT provider FROM provider_keys WHERE org_id=:org AND purpose=:purpose
        UNION SELECT provider FROM organizations WHERE id=:org AND :purpose='generation'
        AND sealed_key IS NOT NULL ORDER BY provider"""),
            {"org": org, "purpose": purpose},
        )
    )


def save(
    db: Session, org: UUID, purpose: Purpose, provider: str, key: SecretStr
) -> None:
    dest = destination(purpose, provider)
    raw = key.get_secret_value()
    if not raw.isascii() or not raw.isprintable() or " " in raw:
        raise Problem("invalid_key", 422)
    nonce = secrets.token_bytes(12)
    sealed = nonce + cipher(purpose).encrypt(
        nonce, raw.encode(), binding(org, purpose, provider, dest)
    )
    params = {"org": org, "provider": provider, "purpose": purpose, "sealed": sealed}
    if purpose == "generation" and db.scalar(
        text("""UPDATE organizations SET sealed_key=:sealed
          WHERE id=:org AND provider=:provider RETURNING id"""),
        params,
    ):
        return
    db.execute(
        text("""INSERT INTO provider_keys(org_id,purpose,provider,sealed_key)
        VALUES(:org,:purpose,:provider,:sealed) ON CONFLICT(org_id,purpose,provider)
        DO UPDATE SET sealed_key=excluded.sealed_key"""),
        params,
    )


def activate(db: Session, org: UUID, provider: str, model: str) -> None:
    # Callers hold the organization's row lock. Move ciphertext, never plaintext.
    params = {"org": org, "provider": provider, "model": model}
    if db.scalar(
        text("""UPDATE organizations SET model=:model
        WHERE id=:org AND provider=:provider AND sealed_key IS NOT NULL RETURNING id"""),
        params,
    ):
        return
    sealed = db.scalar(
        text("""DELETE FROM provider_keys WHERE org_id=:org AND
        purpose='generation' AND provider=:provider RETURNING sealed_key"""),
        params,
    )
    if sealed is None:
        raise Problem("key_required", 422)
    db.execute(
        text("""INSERT INTO provider_keys(org_id,purpose,provider,sealed_key)
        SELECT id,'generation',provider,sealed_key FROM organizations
        WHERE id=:org AND sealed_key IS NOT NULL"""),
        params,
    )
    db.execute(
        text("""UPDATE organizations SET provider=:provider,model=:model,
        sealed_key=:sealed WHERE id=:org"""),
        {**params, "sealed": sealed},
    )


def remove(db: Session, org: UUID, purpose: Purpose, provider: str) -> None:
    params = {"org": org, "purpose": purpose, "provider": provider}
    if purpose == "generation":
        db.execute(
            text(
                "UPDATE organizations SET sealed_key=NULL WHERE id=:org AND provider=:provider"
            ),
            params,
        )
    db.execute(
        text(
            "DELETE FROM provider_keys WHERE org_id=:org AND purpose=:purpose AND provider=:provider"
        ),
        params,
    )


def _sealed(db: Session, org: UUID, purpose: Purpose, provider: str) -> bytes | None:
    value = db.scalar(
        text("""SELECT sealed_key FROM provider_keys WHERE org_id=:org AND
       purpose=:purpose AND provider=:provider UNION ALL
       SELECT sealed_key FROM organizations WHERE id=:org AND :purpose='generation' AND provider=:provider"""),
        {"org": org, "purpose": purpose, "provider": provider},
    )
    return bytes(value) if value else None


def key_revision(
    db: Session, org: UUID, purpose: Purpose, provider: str
) -> bytes | None:
    # Encryption assigns a fresh nonce even if the owner saves the same key.
    sealed = _sealed(db, org, purpose, provider)
    return sealed[:12] if sealed else None


def open_key(
    db: Session, org: UUID, purpose: Purpose, provider: str, dest: Destination
) -> str:
    sealed = _sealed(db, org, purpose, provider)
    if not sealed:
        raise Problem("key_required", 422)
    try:
        return (
            cipher(purpose)
            .decrypt(sealed[:12], sealed[12:], binding(org, purpose, provider, dest))
            .decode()
        )
    except (InvalidTag, ValueError):
        raise Problem("encryption", 503) from None
