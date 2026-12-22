"""Independent, expiring leases for import and the private return route."""

import secrets
from time import monotonic
from typing import Literal

from sqlalchemy import text
from sqlalchemy.orm import Session

from service.db import engine
from service.errors import Problem
from service.servicenow import channel, store, sync
from service.servicenow.transport import RemoteError, origins


def process(lane: Literal["sync", "poll"]) -> bool:
    active = origins()
    if not active:
        return False
    start = monotonic()
    condition = (
        "importing AND NOT suspended"
        if lane == "sync"
        else "searching AND policy->>'transport'='private'"
    )
    with Session(engine) as db, db.begin():
        db.execute(text("DELETE FROM sn_receipts WHERE expires<=clock_timestamp()"))
        db.execute(text("DELETE FROM sn_states WHERE expires<=clock_timestamp()"))
        db.execute(
            text(
                "DELETE FROM sn_activity WHERE created<clock_timestamp()-interval '30 days'"
            )
        )
        job = (
            db.execute(
                text(f"""UPDATE sn_connections SET {lane}_lease=gen_random_uuid(),
               next_{lane}=clock_timestamp()+interval '90 seconds'
            WHERE id=(SELECT id FROM sn_connections WHERE {condition} AND next_{lane}<=clock_timestamp()
                AND origin=ANY(CAST(:origins AS text[])) ORDER BY next_{lane},id
                FOR UPDATE SKIP LOCKED LIMIT 1) RETURNING *"""),
                {"origins": active},
            )
            .mappings()
            .one_or_none()
        )
    if not job:
        return False
    row = dict(job)
    try:
        if lane == "sync":
            sync.run(row, start)
        else:
            channel.poll(row, start)
    except Exception as exc:  # noqa: BLE001 - redaction boundary
        # Redact payloads even when a remote schema or parser changes.
        code = exc.code if isinstance(exc, Problem) else "sn_protocol"
        failures = min(row["failures"] + 1, 8) if lane == "sync" else 1
        delay = max(
            5 * 2**failures + secrets.randbelow(5),
            exc.delay if isinstance(exc, RemoteError) else 0,
        )
        extra = ",failures=:attempt,suspended=(:attempt>=6)" if lane == "sync" else ""
        with Session(engine) as db, db.begin():
            if db.scalar(
                text(f"""UPDATE sn_connections SET {lane}_lease=NULL,{lane}_error=:error,
              next_{lane}=clock_timestamp()+:delay*interval '1 second' {extra}
              WHERE org_id=:org_id AND id=:id AND {lane}_lease=:{lane}_lease RETURNING 1"""),
                {**row, "attempt": failures, "delay": delay, "error": code},
            ):
                store.log(db, row, lane, code, start=start)
    return True
