"""Offline, all-or-nothing embedding space change. Stop API and workers first."""

import argparse
import hashlib
import json
import struct
import tempfile
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import datetime
from itertools import groupby, islice
from time import sleep
from typing import BinaryIO, NamedTuple
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from service import embeddings, provider_budget, windows
from service.db import engine
from service.errors import Problem
from service.visibility import CURRENT

# The two anonymous files share one ceiling. Neither contains document text.
MAX_BYTES = 4 * 1024**3
REFERENCE = struct.Struct("!16s16s32s")
HEADER = struct.Struct("!BH32s")

# xmin detects a change even if the previous value was subsequently restored.
# Never persist these short-lived snapshots as business revisions.
SOURCE = """SELECT p.org_id,p.id,sha256(convert_to(jsonb_build_array(
    o.xmin::text,d.xmin::text,v.xmin::text,p.xmin::text,p.document_id,p.version,p.body
    )::text,'UTF8')) AS stamp"""
ELIGIBLE = (
    """ FROM passages p JOIN documents d
    ON (d.org_id,d.id,d.published)=(p.org_id,p.document_id,p.version)
    JOIN versions v ON (v.org_id,v.document_id,v.number)=(p.org_id,p.document_id,p.version)
    JOIN organizations o ON o.id=d.org_id
    WHERE o.embedding_provider IS NULL AND v.state='ready' AND NOT d.archived AND """
    + CURRENT
)


class Reference(NamedTuple):
    org: UUID
    passage: UUID
    stamp: bytes

    def pack(self) -> bytes:
        return REFERENCE.pack(self.org.bytes, self.passage.bytes, self.stamp)


def inventory(db: Session) -> Iterator[Reference]:
    rows = db.execute(
        text(SOURCE + ELIGIBLE + " ORDER BY p.org_id,p.id").execution_options(
            yield_per=256
        )
    )
    try:
        for row in rows:
            yield Reference(row.org_id, row.id, row.stamp)
    finally:
        rows.close()


def references(plan: BinaryIO) -> Iterator[Reference]:
    plan.seek(0)
    while raw := plan.read(REFERENCE.size):
        if len(raw) != REFERENCE.size:
            raise Problem("integrity_failed", 503)
        org, key, stamp = REFERENCE.unpack(raw)
        yield Reference(UUID(bytes=org), UUID(bytes=key), stamp)


def idle(db: Session) -> None:
    if db.scalar(
        text(
            "SELECT EXISTS(SELECT FROM versions WHERE state IN ('pending','indexing')) OR EXISTS(SELECT FROM embedding_jobs WHERE state<>'failed')"
        )
    ):
        raise Problem("index_busy", 409)


def choice(db: Session) -> str:
    return str(
        db.execute(
            text("SELECT xmin::text FROM embedding_choice WHERE singleton")
        ).scalar_one()
    )


@dataclass(frozen=True)
class Snapshot:
    revision: str
    deadline: datetime | None
    model: str
    profile: str
    size: int

    def check_time(self, db: Session) -> None:
        if self.deadline is not None and db.scalar(
            text("SELECT clock_timestamp()>=:deadline"), {"deadline": self.deadline}
        ):
            raise Problem("content_expired", 409)

    def guard(self, db: Session) -> None:
        self.check_time(db)
        if (
            choice(db) != self.revision
            or embeddings.profile(self.model) != self.profile
            or self.model not in embeddings.available()
        ):
            raise Problem("index_busy", 409)

    def bodies(self, batch: list[Reference]) -> list[str]:
        with Session(engine) as db:
            rows = db.execute(
                text(
                    SOURCE
                    + ",p.body"
                    + ELIGIBLE
                    + " AND p.org_id=:org AND p.id=ANY(CAST(:ids AS uuid[])) ORDER BY p.id"
                ),
                {"org": batch[0].org, "ids": [r.passage for r in batch]},
            ).all()
            self.guard(db)
            if [Reference(r.org_id, r.id, r.stamp) for r in rows] != batch:
                raise Problem("index_busy", 409)
            return [r.body for r in rows]


def snapshot(model: str, plan: BinaryIO) -> Snapshot:
    with Session(engine) as db:
        db.execute(text("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY"))
        idle(db)
        deadline = db.scalar(
            text(
                """SELECT min(d.expires_at) FROM documents d JOIN organizations o ON o.id=d.org_id
               WHERE o.embedding_provider IS NULL AND d.published IS NOT NULL AND """
                + CURRENT
            )
        )
        for ref in inventory(db):
            if plan.tell() + REFERENCE.size > MAX_BYTES:
                raise Problem("storage_limit", 413)
            plan.write(ref.pack())
        result = Snapshot(
            choice(db), deadline, model, embeddings.profile(model), plan.tell()
        )
        result.guard(db)
        return result


def calculate(snap: Snapshot, plan: BinaryIO, output: BinaryIO) -> bytes:
    space = embeddings.Space(None, snap.model)
    digest = hashlib.sha256()
    dimension = None

    def encode(values: list[str]) -> embeddings.Vectors:
        # Even two windows of one passage may straddle a withdrawal.
        with provider_budget.platform(batch[0].org, "offline"):
            snap.bodies(batch)
            try:
                return embeddings.embed(snap.model, values)
            except Problem as exc:
                if exc.code != "rate_limit":
                    raise
            sleep(provider_budget.WINDOW)
            snap.bodies(batch)
            return embeddings.embed(snap.model, values)

    for _, group in groupby(references(plan), key=lambda ref: ref.org):
        while batch := list(islice(group, 16)):
            inputs = [windows.split(space, body) for body in snap.bodies(batch)]
            groups = windows.encode(inputs, encode)
            for ref, parts, vectors in zip(batch, inputs, groups, strict=True):
                dimension = dimension or len(vectors[0])
                if any(len(v) != dimension for v in vectors):
                    raise Problem("embedding_failed", 502)
                if (
                    snap.size
                    + output.tell()
                    + HEADER.size
                    + len(vectors) * dimension * 8
                    > MAX_BYTES
                ):
                    raise Problem("storage_limit", 413)
                header = HEADER.pack(len(vectors), dimension, windows.digest(parts))
                data = b"".join(
                    struct.pack(f"!{dimension}d", *vector) for vector in vectors
                )
                digest.update(ref.pack() + header + data)
                output.write(header + data)
    return digest.digest()


def restore_vectors(
    db: Session, plan: BinaryIO, output: BinaryIO, expected: bytes
) -> int:
    digest = hashlib.sha256()
    output.seek(0)
    count = 0
    for org, group in groupby(references(plan), key=lambda ref: ref.org):
        while batch := list(islice(group, 16)):
            hashes: list[bytes] = []
            vectors: windows.Groups = []
            for ref in batch:
                header = output.read(HEADER.size)
                if len(header) != HEADER.size:
                    raise Problem("integrity_failed", 503)
                size, dim, checksum = HEADER.unpack(header)
                if not 1 <= size <= 32 or not 1 <= dim <= 4096:
                    raise Problem("integrity_failed", 503)
                payload = output.read(size * dim * 8)
                if len(payload) != size * dim * 8:
                    raise Problem("integrity_failed", 503)
                digest.update(ref.pack() + header + payload)
                hashes.append(checksum)
                vectors.append(
                    [list(values) for values in struct.iter_unpack(f"!{dim}d", payload)]
                )
            ids = [ref.passage for ref in batch]
            db.execute(
                text(
                    "UPDATE passages SET embedding=CAST(:data AS vector) WHERE org_id=:org AND id=:id"
                ),
                [
                    {"org": org, "id": key, "data": json.dumps(parts[0])}
                    for key, parts in zip(ids, vectors, strict=True)
                ],
            )
            db.execute(
                text(
                    "DELETE FROM passage_parts WHERE org_id=:org AND passage_id=ANY(CAST(:ids AS uuid[]))"
                ),
                {"org": org, "ids": ids},
            )
            windows.store_parts(db, org, ids, hashes, vectors)
            count += len(ids)
    if output.read(1) or digest.digest() != expected:
        raise Problem("integrity_failed", 503)
    return count


def activate(snap: Snapshot, plan: BinaryIO, output: BinaryIO, expected: bytes) -> int:
    with Session(engine) as db, db.begin():
        db.execute(text("SET LOCAL lock_timeout='5s'"))
        embeddings.selected(db, exclusive=True)
        db.execute(
            text("""LOCK TABLE organizations,documents,versions,passages,passage_parts,
           embedding_jobs,search_checks IN EXCLUSIVE MODE""")
        )
        idle(db)
        snap.guard(db)
        prepared = references(plan)
        if (
            any(ref != next(prepared, None) for ref in inventory(db))
            or next(prepared, None) is not None
        ):
            raise Problem("index_busy", 409)
        count = restore_vectors(db, plan, output, expected)
        db.execute(
            text(
                """UPDATE versions v SET profile=:profile FROM documents d JOIN organizations o ON o.id=d.org_id
                WHERE o.embedding_provider IS NULL AND """
                + CURRENT
                + """ AND
                (v.org_id,v.document_id,v.number)=(d.org_id,d.id,d.published)"""
            ),
            {"profile": snap.profile},
        )
        db.execute(
            text("""UPDATE search_checks SET state='pending',rank=NULL,checked=NULL,
          lease=NULL,attempts=0,available=now() WHERE org_id IN
          (SELECT id FROM organizations WHERE embedding_provider IS NULL)""")
        )
        snap.guard(db)
        db.execute(
            text("UPDATE embedding_choice SET model=:model"), {"model": snap.model}
        )
        snap.check_time(db)
        return count


def rebuild(model: str) -> int:
    if model not in embeddings.available():
        raise Problem("unapproved", 422)
    try:
        with tempfile.TemporaryFile() as plan, tempfile.TemporaryFile() as output:
            snap = snapshot(model, plan)
            expected = calculate(snap, plan, output)
            return activate(snap, plan, output, expected)
    except OperationalError as exc:
        if getattr(exc.orig, "sqlstate", None) in ("55P03", "40P01"):
            raise Problem("index_busy", 409) from None
        raise
    except OSError:
        raise Problem("unavailable", 503) from None


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model", choices=embeddings.available())
    args = parser.parse_args()
    try:
        total = rebuild(args.model)
    except Problem as exc:
        raise SystemExit(exc.code) from None
    print(f"Reindexed {total} passages.")
