"""Scoped reads and fenced checkpoints shared by HTTP and background execution."""

import logging
from uuid import UUID, uuid4

from sqlalchemy import text
from sqlalchemy.orm import Session

from service import conversations, evaluation_store, generation, identity, retrieval
from service import schemas as s
from service.answer_requests import Reservation
from service.db import engine
from service.errors import Problem
from service.research_plan import Checkpoint, Job, Limits
from service.visibility import Visibility, visibility

log = logging.getLogger(__name__)
OWN = "org_id=:org AND user_id=:user AND id=:id"
LIVE = OWN + " AND lease=:lease AND available>clock_timestamp()"


def link_versions(
    db: Session, params: dict[str, UUID], versions: set[retrieval.Dependency]
) -> None:
    if versions:
        db.execute(
            text("""INSERT INTO research_dependencies(org_id,user_id,run_id,document_id,version)
          VALUES (:org,:user,:id,:doc,:version) ON CONFLICT DO NOTHING"""),
            [{**params, "doc": doc, "version": v} for doc, v in versions],
        )


def enqueue(
    db: Session,
    reservation: Reservation,
    actor: identity.Actor,
    query: s.Ask,
    lang: str,
    *,
    evaluation_id: UUID | None = None,
) -> s.ResearchRun:
    org = reservation.org
    rights = visibility(db, org, actor, lock=True)
    rights.filter(db, query)
    history, used = conversations.context(db, rights, query)
    settings = generation.settings(db, org)
    if not settings.configured or not settings.provider or not settings.model:
        raise Problem("generation_missing", 409)
    limits = Limits.configured()
    if evaluation_id:
        limits.web = False
    journal = s.ResearchJournal(id=reservation.key)
    state = Checkpoint(
        journal=journal,
        limits=limits,
        lang=lang,
        history=[t.id for t in history],
        used=used,
        provider=settings.provider,
        model=settings.model,
    )
    params = {**reservation.params(), "id": reservation.key}
    # Leave a tombstone if the conversation, run or a version is later deleted.
    if not db.scalar(
        text("""UPDATE answer_requests SET lease=NULL,expires_at=NULL
        WHERE org_id=:org AND user_id=:user AND request_id=:key AND lease=:lease
        AND expires_at>clock_timestamp() RETURNING request_id"""),
        params,
    ):
        raise Problem("answer_in_progress", 409)
    db.execute(
        text("""INSERT INTO research_runs(org_id,user_id,id,session_hash,query,checkpoint,conversation_id,evaluation_id,deadline)
        VALUES(:org,:user,:id,:digest,CAST(:query AS jsonb),CAST(:state AS jsonb),
            :chat,:evaluation,clock_timestamp()+:seconds*interval '1 second')"""),
        {
            **params,
            "digest": actor.digest,
            "query": query.model_dump_json(),
            "state": state.model_dump_json(),
            "chat": query.conversation_id,
            "evaluation": evaluation_id,
            "seconds": limits.seconds,
        },
    )
    link_versions(db, params, used)
    # A deleted selected document also invalidates a run that had no hit.
    if query.document_ids:
        rows = db.execute(
            text(
                "SELECT id,published FROM documents WHERE org_id=:org AND id=ANY(CAST(:ids AS uuid[]))"
            ),
            {"org": org, "ids": query.document_ids},
        )
        link_versions(db, params, {(r.id, r.published) for r in rows})
    return s.ResearchRun(
        request=s.ResearchRequest.model_validate(query.model_dump()), journal=journal
    )


def stop_actions(journal: s.ResearchJournal) -> None:
    journal.active = 0
    for action in journal.actions:
        if action.attempts and action.attempts[-1].state in ("searching", "reading"):
            action.attempts[-1].state = "stopped"


def read(
    db: Session, org: UUID, actor: identity.Actor, key: UUID, *, cancel: bool = False
) -> s.ResearchRun:
    rights = visibility(db, org, actor, lock=True)
    params = {"org": org, "user": actor.id, "id": key}
    row = db.execute(
        text(
            "SELECT query,checkpoint,conversation_id,turn_id,available,lease FROM research_runs WHERE "
            + OWN
            + " AND evaluation_id IS NULL FOR UPDATE"
        ),
        params,
    ).one_or_none()
    if not row:
        raise Problem()
    query = s.Ask.model_validate(row.query)
    state = Checkpoint.model_validate(row.checkpoint)
    retrieval.verify(db, rights, query, state.used)
    result = None
    if row.turn_id:
        result = conversations.transcript(
            db, rights, row.conversation_id, through=row.turn_id
        )
        if result.turns[-1].id != row.turn_id:
            raise Problem()
    elif query.conversation_id:
        conversations.context(db, rights, query)
    if cancel and row.available is not None:
        stop_actions(state.journal)
        state.journal.phase = "cancelled"
        state.findings.clear()
        db.execute(
            text(
                "UPDATE research_runs SET checkpoint=CAST(:data AS jsonb), available=NULL,lease=NULL WHERE "
                + OWN
            ),
            {**params, "data": state.model_dump_json()},
        )
    return s.ResearchRun(
        request=s.ResearchRequest.model_validate(query.model_dump()),
        journal=state.journal,
        result=result,
    )


def replay(
    db: Session, org: UUID, actor: identity.Actor, query: s.Ask, key: UUID
) -> s.ResearchRun | None:
    visibility(db, org, actor, lock=True)
    if not db.scalar(
        text("SELECT 1 FROM research_runs WHERE " + OWN),
        {"org": org, "user": actor.id, "id": key},
    ):
        return None
    run = read(db, org, actor, key)
    if run.request.model_dump() != query.model_dump():
        raise Problem("conflict", 409)
    return run


def claim() -> Job | None:
    with engine.begin() as conn:
        row = (
            conn.execute(
                text("""WITH next AS (
            SELECT org_id,user_id,id,lease IS NOT NULL AS abandoned FROM research_runs
            WHERE available<=clock_timestamp() ORDER BY created FOR UPDATE SKIP LOCKED LIMIT 1)
            UPDATE research_runs r SET lease=:lease,available=clock_timestamp()+interval '35 seconds'
            FROM next n WHERE (r.org_id,r.user_id,r.id)=(n.org_id,n.user_id,n.id)
            RETURNING r.org_id AS org,r.user_id AS user,r.id,r.evaluation_id,r.lease,r.session_hash,r.query,r.checkpoint,n.abandoned"""),
                {"lease": uuid4()},
            )
            .mappings()
            .one_or_none()
        )
        if not row:
            return None
        job = Job.model_validate(row)
        if row["abandoned"]:
            recover(job.checkpoint, "interrupted")
        return job


def recover(state: Checkpoint, code: str) -> None:
    stop_actions(state.journal)
    state.journal.retries += 1
    state.journal.phase = "retrying"
    state.issue(code)


def guard(db: Session, job: Job, *, lock: bool = False) -> tuple[Visibility, float]:
    state = job.checkpoint
    rights = visibility(db, job.org, job.actor(), lock=lock)
    if job.evaluation_id:
        evaluation_store.guard(db, job.org, job.actor(), job.evaluation_id)
    seconds = db.scalar(
        text(
            "SELECT extract(epoch FROM deadline-clock_timestamp()) FROM research_runs WHERE "
            + LIVE
        ),
        job.params(),
    )
    if seconds is None:
        raise Problem()
    retrieval.verify(db, rights, job.query, state.used)
    previous, _ = conversations.context(db, rights, job.query)
    if [t.id for t in previous] != state.history:
        raise Problem()
    settings = generation.settings(db, job.org)
    if not settings.configured or (settings.provider, settings.model) != (
        state.provider,
        state.model,
    ):
        raise Problem("provider_changed", 409)
    return rights, float(seconds)


def save(db: Session, job: Job, *, finish: bool = False, retry: bool = False) -> None:
    state = job.checkpoint
    if not db.scalar(
        text(
            """UPDATE research_runs SET checkpoint=CAST(:data AS jsonb),
        lease=CASE WHEN :release THEN NULL ELSE lease END,
        available=CASE WHEN :finish THEN NULL ELSE clock_timestamp()+:delay*interval '1 second' END
        WHERE """
            + LIVE
            + " RETURNING id"
        ),
        {
            **job.params(),
            "data": state.model_dump_json(),
            "release": finish or retry,
            "finish": finish,
            "delay": min(2**state.journal.retries, 8) if retry else 35,
        },
    ):
        raise Problem()
    link_versions(db, job.params(), state.used)


def failed(job: Job, code: str) -> None:
    state = job.checkpoint
    recover(state, code)
    retry = (
        code
        in {
            "provider_failed",
            "provider_limit",
            "embedding_failed",
            "rate_limit",
            "interrupted",
        }
        and state.journal.retries <= state.limits.retries
    )
    if not retry:
        state.journal.phase = "failed"
        state.findings.clear()
    with Session(engine) as db, db.begin():
        try:
            save(db, job, finish=not retry, retry=retry)
        except Problem:
            return
    log.info("research=%s outcome=%s", job.id, state.journal.phase)
