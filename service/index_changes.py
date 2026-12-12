"""Build the target index off to the side and switch exactly one organization."""

import json
import logging
from uuid import UUID

from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.orm import Session

from service import embeddings, providers
from service import schemas as s
from service.db import engine
from service.errors import Problem


def settings(db: Session, org: UUID) -> s.OrganizationIndex:
    default = embeddings.selected(db)
    if default not in embeddings.available():
        default = None
    row = db.execute(
        text("""SELECT embedding_provider,embedding_model,
        EXISTS(SELECT FROM documents WHERE org_id=:org AND published IS NOT NULL) AS indexed
        FROM organizations WHERE id=:org"""),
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


def activate(db: Session, org: UUID, space: embeddings.Space) -> None:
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
    cancel(db, org)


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
    if (space.provider, space.model) == (before.provider, before.model):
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
        row = (
            conn.execute(
                text("""WITH next AS (
            SELECT org_id FROM embedding_jobs WHERE state<>'failed' AND available<=now()
            ORDER BY available FOR UPDATE SKIP LOCKED LIMIT 1)
            UPDATE embedding_jobs j SET lease=gen_random_uuid(),attempts=attempts+1,
            available=now()+interval '90 seconds',state='indexing' FROM next
            WHERE next.org_id=j.org_id RETURNING j.org_id AS org,lease,model,provider,profile,attempts,dimensions
        """)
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
        WHERE j.org_id=:org AND j.lease=:lease AND m.active AND m.role='owner'"""
            + (" FOR UPDATE OF j" if lock else "")
        ),
        job.model_dump(),
    ):
        raise Problem("forbidden", 403)
    space = target(db, job.org, job.provider, job.model if job.provider else None)
    if space.fingerprint() != job.profile:
        raise Problem("reindex_required", 409)
    return space


REMAINING = """SELECT p.id,p.body FROM passages p JOIN documents d
    ON (d.org_id,d.id,d.published)=(p.org_id,p.document_id,p.version)
    JOIN embedding_jobs j ON j.org_id=p.org_id
    JOIN memberships m ON (m.org_id,m.user_id)=(j.org_id,j.owner_id)
    WHERE p.org_id=:org AND j.lease=:lease AND m.active AND m.role='owner'
    AND NOT EXISTS (SELECT FROM staged_vectors s
        WHERE s.org_id=p.org_id AND s.passage_id=p.id) ORDER BY p.id LIMIT 16"""


def batch(job: Job) -> None:
    if job.attempts > 3:
        raise Problem("interrupted", 409)
    with Session(engine) as db:
        space = authorize(db, job)
        rows = db.execute(text(REMAINING), job.model_dump()).all()
        vectors = (
            embeddings.encode(db, job.org, space, [r.body for r in rows])
            if rows
            else []
        )
    # Do not keep an organization lock during network I/O. Recheck the lease,
    # membership and target before staging or publishing any result.
    with Session(engine) as db, db.begin():
        space = authorize(db, job, lock=True)
        if rows:
            dimension = job.dimensions or len(vectors[0])
            if any(len(v) != dimension for v in vectors):
                raise Problem("embedding_failed", 502)
            db.execute(
                text("""INSERT INTO staged_vectors(org_id,passage_id,embedding)
              SELECT org_id,id,CAST(:vector AS vector) FROM passages WHERE org_id=:org AND id=:id"""),
                [
                    {"org": job.org, "id": r.id, "vector": json.dumps(v)}
                    for r, v in zip(rows, vectors, strict=True)
                ],
            )
            db.execute(
                text("""UPDATE embedding_jobs SET attempts=0,available=now(),
                state='pending',lease=NULL,dimensions=:dim WHERE org_id=:org"""),
                {"org": job.org, "dim": dimension},
            )
            return
        if db.execute(text(REMAINING), job.model_dump()).first():
            raise Problem("index_busy", 409)
        db.execute(
            text("""UPDATE passages p SET embedding=s.embedding FROM staged_vectors s
            WHERE p.org_id=:org AND (p.org_id,p.id)=(s.org_id,s.passage_id)"""),
            job.model_dump(),
        )
        db.execute(
            text("""UPDATE versions v SET profile=:profile FROM documents d WHERE d.org_id=:org
            AND (v.org_id,v.document_id,v.number)=(d.org_id,d.id,d.published)"""),
            job.model_dump(),
        )
        activate(db, job.org, space)


def process() -> bool:
    job = claim()
    if not job:
        return False
    outcome = "processed"
    try:
        batch(job)
    except Exception as exc:  # noqa: BLE001 - never log provider responses or document text
        outcome = exc.code if isinstance(exc, Problem) else "interrupted"
        retry = outcome in ("embedding_failed", "interrupted") and job.attempts < 3
        with engine.begin() as conn:
            changed = conn.scalar(
                text("""UPDATE embedding_jobs SET state=:state,error=:error,
                lease=NULL,available=now()+interval '5 seconds'
                WHERE org_id=:org AND lease=:lease RETURNING org_id"""),
                {
                    **job.model_dump(),
                    "state": "pending" if retry else "failed",
                    "error": None if retry else outcome,
                },
            )
            if changed and not retry:
                conn.execute(
                    text("DELETE FROM staged_vectors WHERE org_id=:org"),
                    job.model_dump(),
                )
    logging.getLogger("worker").info(
        "reindex=%s org=%s outcome=%s", job.lease, job.org, outcome
    )
    return True
