"""Reserve outbound requests across all processes before opening a socket."""

from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Literal
from uuid import UUID

from sqlalchemy import text

from service.db import engine
from service.errors import Problem
from service.identity import digest

type Lane = Literal["interactive", "short", "worker", "offline"]
TENANT = {
    "generation": 60,
    "interactive": 120,
    "short": 60,
    "worker": 180,
    "offline": 240,
}
SHARED = {"interactive": 600, "short": 300, "worker": 900, "offline": 600}
WINDOW = 60
_RESERVE = text("""
    INSERT INTO attempts AS current(bucket,hits,until_at)
    VALUES (:id,1,now()+:seconds*interval '1 second')
    ON CONFLICT(bucket) DO UPDATE SET
        hits=CASE WHEN current.until_at<=now() THEN 1 ELSE current.hits+1 END,
        until_at=CASE WHEN current.until_at<=now() THEN excluded.until_at ELSE current.until_at END
    WHERE current.hits<:cap OR current.until_at<=now() RETURNING hits
""")


def consume(org: UUID, lane: Lane | Literal["generation"], *, shared: bool) -> None:
    # Stable order. Refusing the platform debit rolls back the tenant debit.
    # An attempted send counts even if the request times out afterwards.
    limits = [(str(org), TENANT[lane])]
    if shared:
        limits.append(("platform", SHARED[lane]))
    with engine.begin() as conn:
        for scope, cap in limits:
            params = {
                "id": digest(f"inference:{scope}:{lane}"),
                "cap": cap,
                "seconds": WINDOW,
            }
            if conn.scalar(_RESERVE, params) is None:
                raise Problem("rate_limit", 429)


# The platform encoder can run locally or remotely. Only the HTTP adapter
# consumes a reservation. Never use a default tenant for an unscoped call.
_source: ContextVar[tuple[UUID, Lane] | None] = ContextVar(
    "platform_request", default=None
)


@contextmanager
def platform(org: UUID, lane: Lane) -> Iterator[None]:
    token = _source.set((org, lane))
    try:
        yield
    finally:
        _source.reset(token)


def charge_platform() -> None:
    source = _source.get()
    if source is None:
        raise Problem("embedding_missing", 503)
    consume(*source, shared=True)
