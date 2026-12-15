"""Prepare private archive entries without locks and activate the whole set atomically."""

import hashlib
import os
import stat
import struct
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO
from uuid import UUID, uuid4

from sqlalchemy import text
from sqlalchemy.orm import Session

from service import (
    folders,
    import_views,
    imports,
    library,
    manifest,
    originals,
    quotas,
    signatures,
    uploads,
)
from service.archive_worker import PREFIX
from service.db import engine
from service.errors import Problem
from service.visibility import Visibility


@dataclass(frozen=True)
class Extracted:
    entry: manifest.Entry
    offset: int
    error: str | None


def inspect(
    stream: BinaryIO, limits: quotas.BatchLimits, single_name: str | None
) -> list[Extracted]:
    stream.seek(0)
    members: list[Extracted] = []
    left = limits.batch_mib * quotas.MIB
    while prefix := stream.read(PREFIX.size):
        length, size, bad = PREFIX.unpack(prefix)
        if (
            len(members) >= limits.batch_files
            or size > left
            or length > 5600
            or bad > 1
        ):
            raise ValueError
        left -= size
        name = stream.read(length).decode()
        if single_name is not None:
            if members or name != "entry":
                raise ValueError
            name = single_name
        offset = stream.tell()
        digest = hashlib.sha256()
        header = b""
        has_null = False
        remaining = 0 if bad else size
        while remaining:
            chunk = stream.read(min(uploads.PART_SIZE, remaining))
            if not chunk:
                raise ValueError
            digest.update(chunk)
            has_null = has_null or b"\0" in chunk
            header = header or chunk[:16]
            remaining -= len(chunk)
        entry = manifest.Entry(
            path=name, size=size, sha256="0" * 64 if bad else digest.hexdigest()
        )
        failure = "invalid_file" if bad else None
        if not bad:
            try:
                signatures.validate_signature(
                    uploads.file_type(entry.path), header, has_null=has_null
                )
            except Problem as exc:
                failure = exc.code
        members.append(Extracted(entry, offset, failure))
    if not members:
        raise ValueError
    return members


def read_container(
    raw: originals.Stored,
    out: BinaryIO,
    kind: str,
    limits: quotas.BatchLimits,
    filename: str,
) -> list[Extracted]:
    with raw.open() as source:
        raw.authenticate(source)
        try:
            proc = subprocess.run(
                [
                    sys.executable,
                    "-IB",
                    str(Path(__file__).with_name("archive_worker.py")),
                    kind,
                    str(limits.batch_files),
                    str(limits.batch_mib * quotas.MIB),
                ],
                check=False,
                stdin=source,
                stdout=out,
                stderr=subprocess.DEVNULL,
                timeout=10,
                env={},
            )
            if proc.returncode == 6:
                raise Problem("dependency_missing", 503)
            if proc.returncode == 5:
                raise Problem("unavailable", 503)
            if proc.returncode == 4:
                raise Problem("import_limit", 413)
            if proc.returncode:
                raise Problem(
                    {1: "invalid_file", 3: "encrypted"}.get(
                        proc.returncode, "parser_limit"
                    ),
                    422,
                )
            return inspect(out, limits, filename[:-3] if kind == "gz" else None)
        except subprocess.SubprocessError:
            raise Problem("parser_limit", 422) from None
        except (ValueError, struct.error):
            raise Problem("invalid_file", 422) from None


@dataclass(frozen=True)
class Ready:
    position: int
    key: UUID
    size: int
    parts: list[bytes]


def reserve_paths(count: int) -> list[UUID]:
    if not count:
        return []
    keys = [uuid4() for _ in range(count)]
    # Commit cleanup obligations before creating any names. Briefly lock
    # their rows while creating empty placeholders. A suspended writer can
    # later reopen but must never recreate a file already removed by purge.
    with engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO file_purges(storage,available) VALUES (:key,clock_timestamp()+interval '1 minute')"
            ),
            [{"key": key} for key in keys],
        )
    with engine.begin() as conn:
        held = set(
            conn.scalars(
                text(
                    "SELECT storage FROM file_purges WHERE storage=ANY(:keys) FOR UPDATE"
                ),
                {"keys": keys},
            )
        )
        if held != set(keys):
            raise Problem("unavailable", 503)
        for key in keys:
            os.close(
                os.open(
                    library.FILES / str(key),
                    os.O_WRONLY | os.O_CREAT | os.O_EXCL,
                    0o600,
                )
            )
    return keys


def store_member(source: BinaryIO, member: Extracted, key: UUID) -> list[bytes]:
    source.seek(member.offset)
    path = library.FILES / str(key)
    remaining = member.entry.size
    digest = hashlib.sha256()
    parts = []
    with os.fdopen(
        os.open(path, os.O_WRONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "wb"
    ) as target:
        info = os.fstat(target.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_size:
            raise Problem("integrity_failed", 503)
        while remaining:
            chunk = source.read(min(remaining, uploads.PART_SIZE))
            if not chunk:
                raise Problem("integrity_failed", 503)
            target.write(chunk)
            digest.update(chunk)
            parts.append(hashlib.sha256(chunk).digest())
            remaining -= len(chunk)
        target.flush()
        os.fsync(target.fileno())
    if digest.hexdigest() != member.entry.sha256:
        raise Problem("integrity_failed", 503)
    return parts


@dataclass(frozen=True)
class Source:
    batch: manifest.BatchDetails
    raw: originals.Stored
    kind: str
    depth: int
    limits: quotas.ImportLimits


def source(
    db: Session, rights: Visibility, batch_id: UUID
) -> Source | manifest.BatchDetails:
    batch = import_views.details(db, rights, batch_id)
    if not batch.archive_format:
        raise Problem("conflict", 409)
    if batch.expanded or batch.failed:
        return batch
    if batch.remaining != 1 or batch.items[0].state != "staged":
        raise Problem("upload_incomplete", 409)
    depth = len(folders.destination(db, rights, batch, batch.folder_id))
    limits = quotas.limits(db, rights.org)
    raw = uploads.sealed(db, rights, batch.items[0])
    if raw.size > limits.file_mib * quotas.MIB:
        raise Problem("file_limit", 413)
    if raw.size > limits.batch_mib * quotas.MIB:
        raise Problem("import_limit", 413)
    return Source(batch, raw, batch.archive_format, depth, limits)


@dataclass(frozen=True)
class Contents:
    rows: list[dict[str, object]]
    files: list[tuple[int, Extracted]]

    def check_space(self, db: Session, org: UUID, raw: originals.Stored) -> None:
        quotas.reserve(
            db, org, [item.entry.size for _, item in self.files], transfer=raw.key
        )

    def store(self, stream: BinaryIO) -> list[Ready]:
        keys = reserve_paths(len(self.files))
        stored = [
            Ready(position, key, item.entry.size, store_member(stream, item, key))
            for key, (position, item) in zip(keys, self.files, strict=True)
        ]
        if stored:
            originals.sync_directory(library.FILES)
            # Authenticate the durable bytes as well as the anonymous
            # input stream before advertising a verified transfer.
            for file, (_, item) in zip(stored, self.files, strict=True):
                originals.Stored(
                    library.FILES / str(file.key),
                    file.size,
                    bytes.fromhex(item.entry.sha256),
                ).check()
        return stored


def decode(plan: Source, stream: BinaryIO) -> Contents:
    members = read_container(
        plan.raw, stream, plan.kind, plan.limits, plan.batch.items[0].path
    )
    rows = manifest.prepare(
        [manifest.Member(m.entry, None) for m in members], plan.depth, plan.limits
    )
    files = []
    for position, (row, member) in enumerate(zip(rows, members, strict=True), start=1):
        if row["state"] == "waiting":
            if member.error:
                row.update(state="rejected", error=member.error)
            else:
                files.append((position, member))
    return Contents(rows, files)


def install(
    db: Session,
    rights: Visibility,
    plan: Source,
    contents: Contents,
    stored: list[Ready],
) -> None:
    contents.check_space(db, rights.org, plan.raw)
    keys = [file.key for file in stored]
    if keys:
        claimed = set(
            db.scalars(
                text("""DELETE FROM file_purges
           WHERE storage=ANY(:keys) AND available>clock_timestamp() RETURNING storage"""),
                {"keys": keys},
            )
        )
        if claimed != set(keys):
            raise Problem("unavailable", 503)
    batch = plan.batch.id
    rows = contents.rows
    params = {"org": rights.org, "batch": batch}
    db.execute(
        text(
            "DELETE FROM import_items WHERE org_id=:org AND batch_id=:batch AND position=1"
        ),
        params,
    )
    db.execute(
        text("""UPDATE import_batches SET expanded=true,last_position=:count
                    WHERE org_id=:org AND id=:batch"""),
        {**params, "count": len(rows)},
    )
    imports.add_rows(db, rights, batch, rows)
    sessions = []
    parts = []
    for file in stored:
        ident = uuid4()
        sessions.append({**params, "id": ident, "pos": file.position, "key": file.key})
        for i, digest in enumerate(file.parts):
            parts.append(
                {
                    "org": rights.org,
                    "id": ident,
                    "part": i + 1,
                    "size": min(uploads.PART_SIZE, file.size - i * uploads.PART_SIZE),
                    "digest": digest,
                }
            )
    if sessions:
        db.execute(
            text("""INSERT INTO upload_sessions(org_id,id,batch_id,position,storage,verified)
                  VALUES (:org,:id,:batch,:pos,:key,true)"""),
            sessions,
        )
        db.execute(
            text("""INSERT INTO upload_parts(org_id,upload_id,part,size,digest)
                  VALUES (:org,:id,:part,:size,:digest)"""),
            parts,
        )


def reject(db: Session, rights: Visibility, batch: UUID, error: Problem) -> None:
    if error.status != 422:
        raise error
    db.execute(
        text("""UPDATE import_items SET state='rejected',error=:error
             WHERE org_id=:org AND batch_id=:batch AND position=1"""),
        {"org": rights.org, "batch": batch, "error": error.code},
    )
