"""Lease one version, release the transaction, then publish only if still current."""

import json
import logging
import subprocess
import sys
import time
from pathlib import Path
from uuid import UUID

from pydantic import BaseModel, TypeAdapter
from sqlalchemy import text
from sqlalchemy.orm import Session

from service import directory, embeddings, index_changes, originals, review
from service.blocks import IMAGE_TYPES, CaptureSettings, Chunk
from service.db import engine
from service.errors import Problem
from service.library import FILES
from service.schemas import Scope
from service.visibility import Visibility

log = logging.getLogger("worker")
DEFAULT_POLICY = CaptureSettings()


class Job(BaseModel):
    org: UUID
    doc: UUID
    number: int
    lease: UUID
    format: str
    storage: UUID
    author: UUID
    attempts: int
    size: int
    sha256: bytes


def claim() -> Job | None:
    with engine.begin() as conn:
        row = (
            conn.execute(
                text("""
        WITH next AS (SELECT org_id,document_id,number FROM versions
          WHERE state IN ('pending','indexing') AND available<=now()
          ORDER BY available FOR UPDATE SKIP LOCKED LIMIT 1)
        UPDATE versions v SET lease=gen_random_uuid(),state='indexing',
          attempts=attempts+1,available=now()+interval '3 minutes' FROM next
        WHERE (v.org_id,v.document_id,v.number)=(next.org_id,next.document_id,next.number)
        RETURNING v.org_id AS org,v.document_id AS doc,v.number,v.lease,v.format,v.storage,v.author,v.attempts,
                  v.size,v.sha256
        """)
            )
            .mappings()
            .one_or_none()
        )
        return Job.model_validate(row) if row else None


def current(db: Session, job: Job, *, publish: bool = False) -> None:
    if publish:
        db.execute(
            text("SELECT id FROM organizations WHERE id=:org FOR UPDATE"),
            job.model_dump(),
        )
    row = (
        db.execute(
            text(
                """SELECT d.branch_id,d.team_id,v.reviewer FROM documents d JOIN versions v
       ON (v.org_id,v.document_id,v.number)=(d.org_id,d.id,d.latest)
       WHERE d.org_id=:org AND NOT d.archived AND d.id=:doc AND v.number=:number AND v.lease=:lease"""
                + (" FOR UPDATE" if publish else "")
            ),
            job.model_dump(),
        )
        .mappings()
        .one_or_none()
    )
    if not row:
        raise Problem()
    scope = Scope(branch_id=row["branch_id"], team_id=row["team_id"])
    for actor in {job.author, row["reviewer"]} - {None}:
        rights = Visibility(job.org, actor, directory.access(db, job.org, actor))
        if not rights.can_edit(scope):
            raise Problem("forbidden", 403)


def extract(
    fmt: str, raw: bytes, policy: CaptureSettings = DEFAULT_POLICY
) -> list[Chunk]:
    try:
        proc = subprocess.run(
            [
                sys.executable,
                "-I",
                str(Path(__file__).with_name("extract.py")),
                fmt,
                policy.model_dump_json(),
            ],
            input=raw,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            env={"PYTHONDONTWRITEBYTECODE": "1"},
            timeout=55 if fmt == "pdf" or fmt in IMAGE_TYPES else 12,
            check=True,
        )
        result = json.loads(proc.stdout)
        if isinstance(result, str):
            raise Problem(result, 422)
        return TypeAdapter(list[Chunk]).validate_python(result, strict=True)
    except (subprocess.SubprocessError, ValueError):
        raise Problem("parser_limit", 422) from None


def publish_version(
    job: Job,
    model: embeddings.Space,
    raw: bytes,
    chunks: list[Chunk],
    vectors: embeddings.Vectors,
    *,
    reused: int = 0,
) -> None:
    with Session(engine) as db, db.begin():
        current(db, job, publish=True)
        originals.verify(raw, job.size, job.sha256)
        if not db.scalar(
            text("""SELECT sha256=:sha256 AND sha256(pending)=:sha256 FROM versions
                  WHERE org_id=:org AND document_id=:doc AND number=:number AND lease=:lease"""),
            job.model_dump(),
        ):
            raise Problem("integrity_failed", 503)
        if (
            model != embeddings.configured(db, job.org)
            or len({len(v) for v in vectors}) != 1
        ):
            raise Problem("reindex_required", 409)
        db.execute(
            text("""INSERT INTO passages(org_id,document_id,version,position,page,section,location,body,embedding)
          VALUES (:org,:doc,:number,:pos,:page,:section,CAST(:location AS jsonb),:body,CAST(:vector AS vector))"""),
            [
                {
                    **job.model_dump(),
                    "pos": i,
                    "page": chunk.page,
                    "section": chunk.section,
                    "location": chunk.location.model_dump_json()
                    if chunk.location
                    else None,
                    "body": chunk.body,
                    "vector": json.dumps(vectors[i]),
                }
                for i, chunk in enumerate(chunks)
            ],
        )
        originals.store(FILES / str(job.storage), raw, job.sha256)
        db.execute(
            text("""UPDATE versions SET state='ready',profile=:profile,pending=NULL,lease=NULL,error=NULL,
            working_copy=NULL,passage_count=:count,reused_count=:reused,ocr_count=:ocr_count,corrected_count=:corrected_count
            WHERE org_id=:org AND document_id=:doc AND number=:number"""),
            {
                **job.model_dump(),
                "profile": model.fingerprint(),
                "count": len(chunks),
                "reused": reused,
                **review.summary(chunks),
            },
        )
        db.execute(
            text("""UPDATE documents SET published=:number,updated=now()
               WHERE org_id=:org AND id=:doc"""),
            job.model_dump(),
        )


def incremental_vectors(
    job: Job, model: embeddings.Space, chunks: list[Chunk], start: float
) -> tuple[embeddings.Vectors, int]:
    # Only exact encoder inputs from this document and model can be reused.
    # Limit the lookup to the active publication and the explicit restore source.
    bodies = list(dict.fromkeys(chunk.body for chunk in chunks))
    existing: dict[str, list[float]] = {}
    adapter = TypeAdapter(list[float])
    with Session(engine) as db:
        current(db, job)
        rows = db.execute(
            text("""SELECT DISTINCT ON (p.body) p.body,CAST(p.embedding AS text) AS vector
             FROM documents d JOIN versions queued
               ON (queued.org_id,queued.document_id,queued.number)=(d.org_id,d.id,d.latest)
             JOIN versions source ON (source.org_id,source.document_id)=(d.org_id,d.id)
               AND source.number IN (d.published,queued.restored_from)
             JOIN passages p ON (p.org_id,p.document_id,p.version)=(source.org_id,source.document_id,source.number)
             WHERE d.org_id=:org AND d.id=:doc AND queued.lease=:lease
               AND source.state='ready' AND source.profile=:profile
               AND p.body=ANY(CAST(:bodies AS text[]))
             ORDER BY p.body,source.number DESC"""),
            {**job.model_dump(), "profile": model.fingerprint(), "bodies": bodies},
        )
        for row in rows:
            existing[row.body] = adapter.validate_json(row.vector, strict=True)
    missing = [body for body in bodies if body not in existing]
    for i in range(0, len(missing), 16):
        if time.monotonic() - start > 120:
            raise Problem("parser_limit", 422)
        batch = missing[i : i + 16]
        with Session(engine) as db:
            current(db, job)
            vectors = embeddings.encode(db, job.org, model, batch)
            existing.update(zip(batch, vectors, strict=True))
    ordered = embeddings.validated(
        lambda: [existing[chunk.body] for chunk in chunks], len(chunks)
    )
    return ordered, len(chunks) - len(missing)


def original_bytes(db: Session, job: Job) -> bytes:
    row = db.execute(
        text("""SELECT v.pending,src.storage FROM versions v
        JOIN documents d ON (v.org_id,v.document_id,v.number)=(d.org_id,d.id,d.latest)
        LEFT JOIN versions src ON (src.org_id,src.document_id,src.number)=(v.org_id,v.document_id,v.restored_from)
                AND src.state='ready' AND src.number>=d.first_visible AND src.sha256=v.sha256
        WHERE v.org_id=:org AND v.document_id=:doc AND v.number=:number AND v.lease=:lease AND NOT d.archived"""),
        job.model_dump(),
    ).one()
    if row.pending is not None:
        return bytes(row.pending)
    if row.storage is None:
        raise Problem("integrity_failed", 503)
    raw = originals.read(FILES / str(row.storage), job.size, job.sha256)
    if not db.scalar(
        text("""UPDATE versions SET pending=:raw WHERE org_id=:org AND document_id=:doc
             AND number=:number AND lease=:lease AND pending IS NULL RETURNING number"""),
        {**job.model_dump(), "raw": raw},
    ):
        raise Problem()
    return raw


def prepared(db: Session, job: Job) -> tuple[list[Chunk] | None, bool]:
    row = db.execute(
        text("""SELECT working_copy,reviewer,restored_from FROM versions
      WHERE org_id=:org AND document_id=:doc AND number=:number AND lease=:lease"""),
        job.model_dump(),
    ).one()
    if row.working_copy is not None and row.reviewer is not None:
        return review.CHUNKS.validate_python(row.working_copy, strict=True), True
    if row.restored_from is not None:
        rows = (
            db.execute(
                text("""SELECT p.page,p.section,p.body,p.location
            FROM passages p JOIN documents d ON (d.org_id,d.id)=(p.org_id,p.document_id)
            JOIN versions v ON (v.org_id,v.document_id,v.number)=(p.org_id,p.document_id,p.version)
            WHERE p.org_id=:org AND p.document_id=:doc AND p.version=:source AND v.sha256=:sha256
            AND p.version>=d.first_visible AND v.state='ready' AND v.corrected_count>0
            ORDER BY p.position"""),
                {**job.model_dump(), "source": row.restored_from},
            )
            .mappings()
            .all()
        )
        if rows:
            return [Chunk.model_validate(dict(r)) for r in rows], False
    return None, False


def stage(job: Job, chunks: list[Chunk]) -> None:
    with Session(engine) as db, db.begin():
        current(db, job, publish=True)
        changed = db.scalar(
            text("""UPDATE versions SET state='review',lease=NULL,reviewer=NULL,
              revision=revision+1,working_copy=CAST(:data AS jsonb),ocr_count=:ocr_count,corrected_count=:corrected_count
              WHERE org_id=:org AND document_id=:doc AND number=:number AND lease=:lease
              AND sha256(pending)=:sha256 AND sha256=:sha256 RETURNING number"""),
            {
                **job.model_dump(),
                "data": review.CHUNKS.dump_json(chunks).decode(),
                **review.summary(chunks),
            },
        )
        if not changed:
            raise Problem("integrity_failed", 503)


def ingest_version(job: Job) -> str:
    if job.attempts > 3:
        raise Problem("interrupted", 409)
    start = time.monotonic()
    with Session(engine) as db, db.begin():
        current(db, job)
        model = embeddings.configured(db, job.org)
        raw = original_bytes(db, job)
        policy = review.settings(db, job.org)
        saved, approved = prepared(db, job)
    originals.verify(raw, job.size, job.sha256)
    chunks = saved or extract(job.format, raw, policy)
    if not approved and review.requires_review(policy, chunks):
        stage(job, chunks)
        return "review"
    vectors, reused = incremental_vectors(job, model, chunks, start)
    publish_version(job, model, raw, chunks, vectors, reused=reused)
    return "ready"


def purge() -> bool:
    with engine.begin() as conn:
        keys = conn.scalars(
            text(
                "SELECT storage FROM file_purges ORDER BY created LIMIT 50 FOR UPDATE SKIP LOCKED"
            )
        ).all()
        for key in keys:
            path = FILES / str(key)
            path.with_suffix(".part").unlink(missing_ok=True)
            path.unlink(missing_ok=True)
            conn.execute(
                text("DELETE FROM file_purges WHERE storage=:key"), {"key": key}
            )
        return bool(keys)


def process() -> bool:
    job = claim()
    if not job:
        return False
    try:
        outcome = ingest_version(job)
    except Exception as exc:  # noqa: BLE001 - isolated parser or worker failure boundary
        # Keep payloads, provider responses and parser diagnostics out of logs.
        outcome = exc.code if isinstance(exc, Problem) else "interrupted"
        transient = outcome in ("interrupted", "embedding_failed") and job.attempts < 3
        with engine.begin() as conn:
            conn.execute(
                text("""UPDATE versions SET state=:state,error=:error,
               lease=NULL,available=now()+interval '5 seconds'
               WHERE org_id=:org AND document_id=:doc AND number=:number AND lease=:lease"""),
                {
                    **job.model_dump(),
                    "state": "pending" if transient else "failed",
                    "error": None if transient else outcome,
                },
            )
    log.info(
        "job=%s org=%s document=%s version=%s outcome=%s",
        job.lease,
        job.org,
        job.doc,
        job.number,
        outcome,
    )
    return True


def run() -> None:
    logging.basicConfig(level=logging.INFO)
    while True:
        try:
            purge()
            migrating = index_changes.process()
            if not process() and not migrating:
                time.sleep(0.5)
            Path("/tmp/heartbeat").touch()
        except Exception as exc:  # noqa: BLE001 - isolated parser or worker failure boundary
            log.error("worker failure=%s", type(exc).__name__)
            time.sleep(2)


if __name__ == "__main__":
    run()
