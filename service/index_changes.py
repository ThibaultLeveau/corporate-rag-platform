"""Build the target index off to the side and switch exactly one organization."""

import json
import logging
from uuid import UUID, uuid4

from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.orm import Session

from service import dispatch, embeddings, provider_budget, providers, windows
from service import schemas as s
from service.db import engine
from service.errors import Problem
from service.visibility import CURRENT


def settings(db: Session, org: UUID) -> s.OrganizationIndex:
    default = embeddings.selected(db)
    if default not in embeddings.available():
        default = None
    row = db.execute(
        text(
            """SELECT embedding_provider,embedding_model,
        EXISTS(SELECT FROM documents d WHERE org_id=:org AND published IS NOT NULL AND """
            + CURRENT
            + """) AS indexed
        FROM organizations WHERE id=:org"""
        ),
        {"org": org},
    ).one()
    job = (
        db.execute(
            text(
                "SELECT provider,model,state,error FROM embedding_jobs WHERE org_id=:org"
            ),
            {"org": org},
        )
        .mappings()
        .one_or_none()
    )
    return s.OrganizationIndex(
        providers={
            name: d.models for name, d in providers.catalog("embedding").items()
        },
        connected=providers.connected(db, org, "embedding"),
        provider=row.embedding_provider,
        model=row.embedding_model or default,
        default_model=default,
        indexed=row.indexed,
        job=s.IndexJob.model_validate(job) if job else None,
    )


def target(
    db: Session, org: UUID, provider: str | None, model: str | None
) -> embeddings.Space:
    if provider is None:
        if model is not None:
            raise Problem("invalid", 422)
        return embeddings.platform_space(db)
    if model is None:
        raise Problem("invalid", 422)
    providers.destination("embedding", provider, model)
    if provider not in providers.connected(db, org, "embedding"):
        raise Problem("key_required", 422)
    return embeddings.Space(provider, model)


def cancel(db: Session, org: UUID) -> None:
    db.execute(text("DELETE FROM embedding_jobs WHERE org_id=:org"), {"org": org})


def activate(
    db: Session, org: UUID, space: embeddings.Space, *, lease: UUID | None = None
) -> None:
    db.execute(
        text(
            """UPDATE organizations SET embedding_provider=:provider,embedding_model=:model WHERE id=:org"""
        ),
        {
            "org": org,
            "provider": space.provider,
            "model": space.model if space.provider else None,
        },
    )
    if lease is None:
        cancel(db, org)
    elif not db.scalar(
        text("""DELETE FROM embedding_jobs WHERE org_id=:org AND lease=:lease
          AND state='indexing' AND available>clock_timestamp() RETURNING org_id"""),
        {"org": org, "lease": lease},
    ):
        # The profile switch, vectors and check invalidation roll back together.
        raise Problem("interrupted", 409)


def choose(
    db: Session, org: UUID, user: UUID, change: s.IndexChange
) -> s.OrganizationIndex:
    space = target(db, org, change.provider, change.model)
    before = settings(db, org)
    if (before.job and before.job.state != "failed") or db.scalar(
        text(
            "SELECT 1 FROM versions WHERE org_id=:org AND state IN ('pending','indexing') LIMIT 1"
        ),
        {"org": org},
    ):
        raise Problem("index_busy", 409)
    if (space.provider, space.model) == (before.provider, before.model) and not (
        change.reindex and before.indexed
    ):
        return before
    if not before.indexed:
        activate(db, org, space)
    else:
        if not change.reindex:
            raise Problem("reindex_required", 409)
        cancel(db, org)
        db.execute(
            text("""INSERT INTO embedding_jobs(org_id,owner_id,provider,model,profile)
          VALUES(:org,:user,:provider,:model,:profile)"""),
            {
                "org": org,
                "user": user,
                "provider": space.provider,
                "model": space.model,
                "profile": space.fingerprint(),
            },
        )
    return settings(db, org)


class Job(BaseModel):
    org: UUID
    lease: UUID
    model: str
    provider: str | None
    profile: str
    attempts: int
    dimensions: int | None


def claim() -> Job | None:
    with engine.begin() as conn:
        turn = dispatch.reserve(conn, "index")
        if not turn:
            return None
        row = (
            conn.execute(
                text("""WITH next AS (
            SELECT org_id FROM embedding_jobs WHERE org_id=:org AND state<>'failed' AND available<=now()
            ORDER BY available FOR UPDATE SKIP LOCKED LIMIT 1)
            UPDATE embedding_jobs j SET lease=gen_random_uuid(),attempts=attempts+1,
            available=clock_timestamp()+interval '90 seconds',state='indexing' FROM next
            WHERE next.org_id=j.org_id RETURNING j.org_id AS org,lease,model,provider,profile,attempts,dimensions
        """),
                {"org": turn.org},
            )
            .mappings()
            .one_or_none()
        )
        return Job.model_validate(row) if row else None


def authorize(db: Session, job: Job, *, lock: bool = False) -> embeddings.Space:
    if lock:
        db.execute(
            text("SELECT id FROM organizations WHERE id=:org FOR UPDATE"),
            job.model_dump(),
        )
    if not db.scalar(
        text(
            """SELECT 1 FROM embedding_jobs j JOIN memberships m
        ON (j.org_id,j.owner_id)=(m.org_id,m.user_id)
        WHERE j.org_id=:org AND j.lease=:lease AND j.state='indexing' AND j.available>clock_timestamp()
        AND m.active AND m.role='owner'"""
            + (" FOR UPDATE OF j" if lock else "")
        ),
        job.model_dump(),
    ):
        raise Problem("forbidden", 403)
    space = target(db, job.org, job.provider, job.model if job.provider else None)
    if space.fingerprint() != job.profile:
        raise Problem("reindex_required", 409)
    return space


REMAINING = (
    """SELECT p.id,p.body FROM passages p JOIN documents d
    ON (d.org_id,d.id,d.published)=(p.org_id,p.document_id,p.version)
    JOIN embedding_jobs j ON j.org_id=p.org_id
    JOIN memberships m ON (m.org_id,m.user_id)=(j.org_id,j.owner_id)
    WHERE p.org_id=:org AND j.lease=:lease AND j.state='indexing' AND j.available>clock_timestamp()
        AND m.active AND m.role='owner'
    AND """
    + CURRENT
    + """
    AND NOT EXISTS (SELECT FROM staged_vectors s
        WHERE s.org_id=p.org_id AND s.passage_id=p.id) ORDER BY p.id LIMIT 16"""
)


def renew(db: Session, job: Job) -> None:
    if not db.scalar(
        text("""UPDATE embedding_jobs SET available=clock_timestamp()+interval '90 seconds'
          WHERE org_id=:org AND lease=:lease AND state='indexing'
            AND available>clock_timestamp() RETURNING org_id"""),
        job.model_dump(),
    ):
        raise Problem("interrupted", 409)
    db.commit()


def batch(job: Job) -> None:
    if job.attempts > 3:
        raise Problem("interrupted", 409)
    with Session(engine) as db:
        space = authorize(db, job)
        rows = db.execute(text(REMAINING), job.model_dump()).all()
        inputs = [windows.split(space, r.body) for r in rows]

        def encode(values: list[str]) -> embeddings.Vectors:
            renew(db, job)
            authorize(db, job)
            # A deletion must also stop the remaining batches.
            if [r.id for r in rows] != [
                r.id for r in db.execute(text(REMAINING), job.model_dump())
            ]:
                raise Problem("interrupted", 409)
            return embeddings.encode(
                db, job.org, space, values, finish_read=True, lane="worker"
            )

        vectors = windows.encode(inputs, encode)
    # Do not keep an organization lock during network I/O. Recheck the lease,
    # membership and target before staging or publishing any result.
    with Session(engine) as db, db.begin():
        space = authorize(db, job, lock=True)
        if rows:
            if [r.id for r in rows] != [
                r.id for r in db.execute(text(REMAINING), job.model_dump())
            ]:
                raise Problem("interrupted", 409)
            dimension = job.dimensions or len(vectors[0][0])
            if any(len(v) != dimension for group in vectors for v in group):
                raise Problem("embedding_failed", 502)
            db.execute(
                text("""INSERT INTO staged_vectors(org_id,passage_id,part,embedding,input_hash)
              SELECT org_id,id,:part,CAST(:vector AS vector),:hash FROM passages WHERE org_id=:org AND id=:id"""),
                [
                    {
                        "org": job.org,
                        "id": r.id,
                        "vector": json.dumps(v),
                        "part": i,
                        "hash": windows.digest(parts) if i else None,
                    }
                    for r, group, parts in zip(rows, vectors, inputs, strict=True)
                    for i, v in enumerate(group)
                ],
            )
            if not db.scalar(
                text("""UPDATE embedding_jobs SET attempts=0,available=clock_timestamp(),
                state='pending',lease=NULL,dimensions=:dim WHERE org_id=:org
                AND lease=:lease AND state='indexing' AND available>clock_timestamp()
                RETURNING org_id"""),
                {**job.model_dump(), "dim": dimension},
            ):
                raise Problem("interrupted", 409)
            return
        if db.execute(text(REMAINING), job.model_dump()).first():
            raise Problem("index_busy", 409)
        # Drop a whole version if it expired after an earlier batch. Derive
        # both profiles and vectors from this same frozen set at cutover.
        db.execute(
            text(
                """DELETE FROM staged_vectors s USING passages p,documents d
           WHERE s.org_id=:org AND (s.org_id,s.passage_id)=(p.org_id,p.id)
             AND (p.org_id,p.document_id)=(d.org_id,d.id)
             AND (p.version IS DISTINCT FROM d.published OR NOT """
                + CURRENT
                + ")"
            ),
            job.model_dump(),
        )
        db.execute(
            text("""UPDATE passages p SET embedding=s.embedding FROM staged_vectors s
            WHERE p.org_id=:org AND s.part=0 AND (p.org_id,p.id)=(s.org_id,s.passage_id)"""),
            job.model_dump(),
        )
        db.execute(
            text("""UPDATE versions v SET profile=:profile FROM documents d WHERE d.org_id=:org
            AND (v.org_id,v.document_id,v.number)=(d.org_id,d.id,d.published)
            AND EXISTS (SELECT FROM passages p JOIN staged_vectors s ON (s.org_id,s.passage_id)=(p.org_id,p.id)
                 WHERE (p.org_id,p.document_id,p.version)=(d.org_id,d.id,d.published))"""),
            job.model_dump(),
        )
        db.execute(
            text("""DELETE FROM passage_parts x USING staged_vectors s
          WHERE s.org_id=:org AND s.part=0 AND (x.org_id,x.passage_id)=(s.org_id,s.passage_id)"""),
            job.model_dump(),
        )
        db.execute(
            text("""INSERT INTO passage_parts(org_id,passage_id,part,embedding,input_hash)
          SELECT org_id,passage_id,part,embedding,input_hash FROM staged_vectors
          WHERE org_id=:org AND part>0"""),
            job.model_dump(),
        )
        db.execute(
            text("""UPDATE search_checks SET state='pending',rank=NULL,checked=NULL,
           lease=NULL,attempts=0,available=now() WHERE org_id=:org"""),
            job.model_dump(),
        )
        activate(db, job.org, space, lease=job.lease)


def process() -> bool:
    job = claim()
    if not job:
        return False
    outcome = "processed"
    try:
        batch(job)
    except Exception as exc:  # noqa: BLE001 - never log provider responses or document text
        outcome = exc.code if isinstance(exc, Problem) else "interrupted"
        retry = (
            outcome in ("embedding_failed", "interrupted", "rate_limit")
            and job.attempts < 3
        )
        with engine.begin() as conn:
            changed = conn.scalar(
                text("""UPDATE embedding_jobs SET state=:state,error=:error,
                lease=NULL,available=clock_timestamp()+:delay*interval '1 second'
                WHERE org_id=:org AND lease=:lease AND state='indexing'
                  AND available>clock_timestamp() RETURNING org_id"""),
                {
                    **job.model_dump(),
                    "state": "pending" if retry else "failed",
                    "error": None if retry else outcome,
                    "delay": provider_budget.WINDOW if outcome == "rate_limit" else 5,
                },
            )
            if not changed:
                outcome = "abandoned"
            elif not retry:
                conn.execute(
                    text("DELETE FROM staged_vectors WHERE org_id=:org"),
                    job.model_dump(),
                )
    logging.getLogger("worker").info(
        "reindex=%s org=%s outcome=%s", uuid4(), job.org, outcome
    )
    return True
