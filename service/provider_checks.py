"""Check a provider outside PostgreSQL, then validate the exact connection again."""

import asyncio
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.orm import Session

from service import embeddings, generation, identity, providers
from service import schemas as s
from service.db import engine
from service.errors import Problem


@dataclass(frozen=True)
class Target:
    provider: str
    model: str | None
    revision: bytes | None = field(repr=False)


def _target(
    db: Session,
    org: UUID,
    actor: identity.Actor,
    purpose: s.Purpose,
    provider: str | None,
    model: str | None,
) -> Target:
    identity.authorize(db, actor, org, "settings", lock=True)
    identity.require_active_session(db, actor, org)
    if provider is None:
        # Legacy routes implicitly select the active generation configuration.
        current = db.execute(
            text("SELECT provider,model FROM organizations WHERE id=:org"), {"org": org}
        ).one()
        provider, model = current.provider, current.model
        if not provider:
            return Target("", None, None)
    return Target(provider, model, providers.key_revision(db, org, purpose, provider))


@contextmanager
def _checked(
    db: Session,
    org: UUID,
    actor: identity.Actor,
    purpose: s.Purpose,
    provider: str | None,
    model: str | None,
    *,
    listing: bool,
) -> Iterator[tuple[Target, providers.Destination, str]]:
    target = _target(db, org, actor, purpose, provider, model)
    if not listing:
        identity.limit("provider:" + str(org), 6)
    elif provider is None:
        identity.limit("models:" + str(org), 12)
    else:
        identity.limit(f"catalog:{org}:{purpose}", 24)
    if not target.provider or (provider is None and target.revision is None):
        raise Problem("key_required", 422)
    dest = providers.destination(purpose, target.provider, target.model)
    key = providers.open_key(db, org, purpose, target.provider, dest)
    db.close()
    try:
        yield target, dest, key
    finally:
        # Discard stale failures too. A key refused by the provider may already
        # have been replaced, or the requester may have signed out.
        with Session(engine) as check:
            if _target(check, org, actor, purpose, provider, model) != target:
                raise Problem("provider_changed", 409)


def models(
    db: Session,
    org: UUID,
    actor: identity.Actor,
    purpose: s.Purpose = "generation",
    provider: str | None = None,
) -> s.AvailableModels:
    with _checked(db, org, actor, purpose, provider, None, listing=True) as (
        target,
        dest,
        key,
    ):
        return s.AvailableModels(
            provider=target.provider,
            models=asyncio.run(generation.list_models(dest, key)),
        )


def test(
    db: Session,
    org: UUID,
    actor: identity.Actor,
    purpose: s.Purpose = "generation",
    selection: s.ModelSelection | None = None,
) -> None:
    with _checked(
        db,
        org,
        actor,
        purpose,
        selection.provider if selection else None,
        selection.model if selection else None,
        listing=False,
    ) as (target, dest, key):
        model = target.model
        if model is None:
            raise Problem("key_required", 422)
        if purpose == "generation":
            asyncio.run(generation.probe(dest, model, key))
        else:
            embeddings.validated(
                lambda: embeddings.request_vectors(dest, key, model, ["Atlas"]),
                1,
                probe=True,
            )
