"""A set pins the complete readable corpus, including sources of negative cases."""

import hashlib
import json
import random
from functools import cache
from pathlib import Path
from uuid import UUID, uuid4

from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.orm import Session

from service import embeddings, generation, identity
from service import evaluation_models as m
from service import schemas as s
from service.errors import Problem
from service.visibility import VISIBLE, visibility


class Source(m.EvaluationDocument):
    key: UUID
    version: int
    passages: int


class Stored(BaseModel):
    id: UUID
    plan: m.EvaluationPlan
    documents: dict[str, Source]
    questions: list[m.EvaluationQuestion]

    def export(self) -> m.EvaluationExport:
        plan = self.plan
        return m.EvaluationExport(
            corpus={"document_count": len(self.documents)},
            evaluation={
                "input": "question",
                "scope": "global",
                "references": "position (1-based) or lines (1-based)",
                "abstention": "no supported answer",
                "score": "correct / total",
            },
            summary=plan,
            title=self.plan.title,
            language=self.plan.language,
            documents=dict(self.documents),
            questions=self.questions,
        )


@cache
def build() -> str:
    # Stable in the API and worker containers, which do not contain .git.
    digest = hashlib.sha256()
    for path in sorted(Path(__file__).parent.glob("*.py")):
        digest.update(path.name.encode())
        digest.update(path.read_bytes())
    return digest.hexdigest()[:12]


def configuration(db: Session, org: UUID, label: str) -> m.EvaluationConfig:
    setting = generation.settings(db, org)
    if not setting.configured or not setting.provider or not setting.model:
        raise Problem("generation_missing", 409)
    space = embeddings.configured(db, org)
    return m.EvaluationConfig(
        label=label,
        build=build(),
        provider=setting.provider,
        model=setting.model,
        embedding=f"{space.provider or 'platform'}/{space.model}",
    )


def catalog(
    db: Session, org: UUID, actor: identity.Actor, *, lock: bool = True
) -> dict[UUID, Source]:
    rights = visibility(db, org, actor, lock=lock)
    # Workers reconstruct actors from the original session. Always read both
    # privileges again, scoped to the same membership as the visible corpus.
    if not db.scalar(
        text("""SELECT u.operator OR m.role='owner'
                FROM memberships m JOIN users u ON u.id=m.user_id
                WHERE m.org_id=:org AND m.user_id=:user AND m.active"""),
        {"org": org, "user": actor.id},
    ):
        raise Problem()
    rows = db.execute(
        text(
            """SELECT d.id AS key,d.title,d.published AS version,v.passage_count AS passages,
        encode(v.sha256,'hex') AS sha256 FROM documents d JOIN versions v ON
        (v.org_id,v.document_id,v.number)=(d.org_id,d.id,d.published) WHERE """
            + VISIBLE
            + " ORDER BY d.id LIMIT 2001"
        ),
        rights.filter(db, s.Scope()),
    ).mappings()
    docs = {row["key"]: Source.model_validate(row) for row in rows}
    if len(docs) > 2000:
        raise Problem("evaluation_capacity", 409)
    return docs


OWN = "org_id=:org AND user_id=:user"
SET_KEY = OWN + " AND id=:set_id"
JOB_KEY = OWN + " AND id=:job_id"
JOB_FIELDS = "id,set_id,created,config,mode,status,processed,correct,errors,error"


def params(org: UUID, user: UUID, set_id: UUID) -> dict[str, UUID]:
    return {"org": org, "user": user, "set_id": set_id}


def visible(documents: dict[str, Source], current: dict[UUID, Source]) -> bool:
    return all(current.get(doc.key) == doc for doc in documents.values())


def stored_plan(
    db: Session, keys: dict[str, UUID], data: dict[str, object]
) -> m.EvaluationPlan:
    if "retrieval" not in data:
        return m.EvaluationPlan.model_validate(data)

    # Old plans stored overlapping totals. Only the questions tell us which
    # tasks actually used multiple documents, particularly for imported files.
    legacy = LegacyPlan.model_validate(data)
    rows = db.execute(
        text(
            "SELECT q->>'task', q->>'document_scope' FROM evaluation_sets, "
            "jsonb_array_elements(questions) q WHERE " + SET_KEY
        ),
        keys,
    ).all()
    categories = [m.category(task, scope) for task, scope in rows]
    if len(categories) < legacy.total:
        # Reconstruct the unfilled slots in a stopped pre-upgrade generation.
        rng = random.Random(keys["set_id"].int)
        tasks: list[m.Task] = []
        tasks.extend(["retrieval"] * legacy.retrieval)
        tasks.extend(["retrieval_reasoning"] * legacy.retrieval_reasoning)
        tasks.extend(["abstention"] * legacy.abstention)
        rng.shuffle(tasks)
        rng.sample(range(legacy.total), legacy.complex)
        multiple = set(rng.sample(range(legacy.total), legacy.multi))
        categories.extend(
            m.category(tasks[i], "multi" if i in multiple else "single")
            for i in range(len(rows), legacy.total)
        )
    return m.EvaluationPlan.from_categories(legacy.title, legacy.language, categories)


class LegacyPlan(BaseModel):
    title: s.Name
    language: s.Language
    total: m.Count
    retrieval: m.Count
    retrieval_reasoning: m.Count
    abstention: m.Count
    complex: m.Count
    multi: m.Count


def load(
    db: Session,
    org: UUID,
    actor: identity.Actor,
    set_id: UUID,
    *,
    exact: bool = False,
    lock: bool = True,
    questions: bool = True,
) -> Stored:
    current = catalog(db, org, actor, lock=lock)
    projection = "questions" if questions else "'[]'::jsonb AS questions"
    row = (
        db.execute(
            text(
                "SELECT id,plan,documents,"
                + projection
                + " FROM evaluation_sets WHERE "
                + SET_KEY
            ),
            params(org, actor.id, set_id),
        )
        .mappings()
        .one_or_none()
    )
    if not row:
        raise Problem()
    plan = stored_plan(db, params(org, actor.id, set_id), row["plan"])
    item = Stored.model_validate({**row, "plan": plan})
    if not visible(item.documents, current):
        raise Problem()
    if exact and len(current) != len(item.documents):
        raise Problem("evaluation_changed", 409)
    return item


def list_sets(db: Session, org: UUID, actor: identity.Actor) -> list[m.EvaluationSet]:
    current = catalog(db, org, actor)
    result = []
    rows = db.execute(
        text(
            "SELECT id,created,plan,documents,jsonb_array_length(questions) AS size FROM evaluation_sets WHERE "
            + OWN
            + " ORDER BY created DESC"
        ),
        {"org": org, "user": actor.id},
    )
    for row in rows:
        docs = {k: Source.model_validate(v) for k, v in row.documents.items()}
        if visible(docs, current):
            jobs = db.execute(
                text(
                    "SELECT "
                    + JOB_FIELDS
                    + " FROM evaluation_jobs WHERE "
                    + OWN
                    + " AND set_id=:set_id ORDER BY created DESC"
                ),
                params(org, actor.id, row.id),
            ).mappings()
            result.append(
                m.EvaluationSet(
                    id=row.id,
                    created=row.created,
                    plan=stored_plan(db, params(org, actor.id, row.id), row.plan),
                    size=row.size,
                    compatible=len(current) == len(docs),
                    jobs=[m.EvaluationJob.model_validate(j) for j in jobs],
                )
            )
    return result


def start(
    db: Session,
    org: UUID,
    actor: identity.Actor,
    set_id: UUID,
    mode: s.AnswerMode | None,
    label: str,
) -> m.EvaluationJob:
    identity.limit(f"evaluations:{actor.id}", 20)
    keys = params(org, actor.id, set_id)
    if (
        db.scalar(
            text(
                "SELECT count(*) FROM evaluation_jobs WHERE "
                + OWN
                + " AND set_id=:set_id"
            ),
            keys,
        )
        >= 100
    ):
        raise Problem("evaluation_capacity", 409)
    config = configuration(db, org, label)
    row = (
        db.execute(
            text(
                """INSERT INTO evaluation_jobs(org_id,user_id,set_id,session_hash,mode,config)
        VALUES(:org,:user,:set_id,:digest,:mode,CAST(:config AS jsonb)) ON CONFLICT DO NOTHING RETURNING """
                + JOB_FIELDS
            ),
            {
                **keys,
                "digest": actor.digest,
                "mode": mode,
                "config": config.model_dump_json(),
            },
        )
        .mappings()
        .one_or_none()
    )
    if not row:
        raise Problem("evaluation_busy", 409)
    return m.EvaluationJob.model_validate(row)


def create(
    db: Session,
    org: UUID,
    actor: identity.Actor,
    plan: m.EvaluationPlan,
    file: m.EvaluationFile | None = None,
) -> m.EvaluationSet:
    current = catalog(db, org, actor)
    if not current or (plan.multi and len(current) < 2):
        raise Problem("evaluation_sources", 409)
    if (
        db.scalar(
            text("SELECT count(*) FROM evaluation_sets WHERE " + OWN),
            {"org": org, "user": actor.id},
        )
        >= 40
    ):
        raise Problem("evaluation_capacity", 409)
    docs = {str(key): doc for key, doc in current.items()}
    if file:
        # Legacy codes (e.g. BLO-01) are local aliases only. Reject collisions
        # and verify titles AND byte digests against the active organization.
        docs = {}
        for code, source in file.documents.items():
            matches = [
                d
                for d in current.values()
                if (d.title, d.sha256) == (source.title, source.sha256)
                and (source.version is None or d.version == source.version)
                and (len(code) != 36 or str(d.key) == code)
            ]
            if len(matches) != 1:
                raise Problem("evaluation_changed", 409)
            docs[code] = matches[0]
        if {d.key for d in docs.values()} != current.keys() or len(docs) != len(
            current
        ):
            raise Problem("evaluation_changed", 409)
        evidence = []
        for q in file.questions:
            for ref in q.references:
                doc = docs[ref.document_id]
                if ref.position is not None and ref.position > doc.passages:
                    raise Problem("invalid", 422)
                if ref.quote:
                    if ref.position is None:
                        raise Problem("invalid", 422)
                    evidence.append(
                        {
                            "document": str(doc.key),
                            "version": doc.version,
                            "offset_index": ref.position - 1,
                            "quote": ref.quote,
                        }
                    )
        # Verify imported excerpts in one query, restricted to the already
        # authorized version IDs. Legacy line references carry no quotations.
        if evidence and db.scalar(
            text("""
            SELECT EXISTS(SELECT FROM jsonb_to_recordset(CAST(:refs AS jsonb))
                AS r(document uuid,version int,offset_index int,quote text)
                LEFT JOIN passages p ON (p.org_id,p.document_id,p.version,p.position)
                  =(:org,r.document,r.version,r.offset_index)
                WHERE p.id IS NULL OR strpos(p.body,r.quote)=0)"""),
            {"org": org, "refs": json.dumps(evidence)},
        ):
            raise Problem("invalid", 422)
    key = uuid4()
    keys = params(org, actor.id, key)
    db.execute(
        text("""INSERT INTO evaluation_sets(org_id,user_id,id,plan,documents,questions)
       VALUES(:org,:user,:set_id,CAST(:plan AS jsonb),CAST(:docs AS jsonb),CAST(:questions AS jsonb))"""),
        {
            **keys,
            "plan": plan.model_dump_json(),
            "docs": json.dumps(
                {code: d.model_dump(mode="json") for code, d in docs.items()}
            ),
            "questions": json.dumps([q.model_dump(mode="json") for q in file.questions])
            if file
            else "[]",
        },
    )
    db.execute(
        text("""INSERT INTO evaluation_sources(org_id,user_id,set_id,document_id,version)
       VALUES(:org,:user,:set_id,:doc,:version)"""),
        [{**keys, "doc": d.key, "version": d.version} for d in docs.values()],
    )
    if not file:
        start(db, org, actor, key, None, plan.title)
    return next(e for e in list_sets(db, org, actor) if e.id == key)


def report(
    db: Session,
    org: UUID,
    actor: identity.Actor,
    set_id: UUID,
    job_id: UUID,
    *,
    review: m.EvaluationReview | None = None,
    stop: bool = False,
) -> m.EvaluationReport:
    load(db, org, actor, set_id)
    keys = {**params(org, actor.id, set_id), "job_id": job_id}
    row = (
        db.execute(
            text(
                "SELECT "
                + JOB_FIELDS
                + ",results FROM evaluation_jobs WHERE "
                + JOB_KEY
                + " AND set_id=:set_id FOR UPDATE"
            ),
            keys,
        )
        .mappings()
        .one_or_none()
    )
    if not row:
        raise Problem()
    job = m.EvaluationJob.model_validate(row)
    results = [m.EvaluationResult.model_validate(v) for v in row["results"]]
    if stop and job.status == "running":
        db.execute(
            text(
                "UPDATE evaluation_jobs SET status='stopped',lease=NULL,pending_grade=NULL WHERE "
                + JOB_KEY
            ),
            keys,
        )
        clear_research(db, keys)
        job.status = "stopped"
    if review:
        if job.status != "completed":
            raise Problem("evaluation_busy", 409)
        match = next((v for v in results if v.question_id == review.question_id), None)
        if not match or match.reason == "error":
            raise Problem("invalid", 422)
        match.override = review.correct
        job.correct = sum(r.passed() for r in results)
        db.execute(
            text(
                "UPDATE evaluation_jobs SET results=CAST(:data AS jsonb),correct=:correct WHERE "
                + JOB_KEY
            ),
            {
                **keys,
                "data": json.dumps([r.model_dump() for r in results]),
                "correct": job.correct,
            },
        )
    return m.EvaluationReport(job=job, results=results)


def clear_research(db: Session, keys: dict[str, UUID]) -> None:
    db.execute(
        text("DELETE FROM research_runs WHERE " + OWN + " AND evaluation_id=:job_id"),
        keys,
    )


def guard(
    db: Session,
    org: UUID,
    actor: identity.Actor,
    job_id: UUID,
    lease: UUID | None = None,
    *,
    questions: bool = False,
) -> Stored:
    row = db.execute(
        text(
            "SELECT set_id,config FROM evaluation_jobs WHERE "
            + JOB_KEY
            + """ AND status='running'
      AND session_hash=:digest AND (CAST(:lease AS uuid) IS NULL OR (lease=:lease AND available>clock_timestamp()))"""
        ),
        {
            "org": org,
            "user": actor.id,
            "job_id": job_id,
            "lease": lease,
            "digest": actor.digest,
        },
    ).one_or_none()
    if not row:
        raise Problem()
    item = load(db, org, actor, row.set_id, exact=True, lock=False, questions=questions)
    config = m.EvaluationConfig.model_validate(row.config)
    if configuration(db, org, config.label) != config:
        raise Problem("evaluation_changed", 409)
    return item


def resume(
    db: Session, org_id: UUID, user: identity.Actor, set_id: UUID, job_id: UUID
) -> m.EvaluationJob:

    identity.limit(f"evaluations:{user.id}", 20)
    item = load(db, org_id, user, set_id, exact=True)
    keys = {**params(org_id, user.id, set_id), "job_id": job_id}
    row = db.execute(
        text(
            "SELECT config,mode,processed FROM evaluation_jobs WHERE "
            + JOB_KEY
            + " AND set_id=:set_id AND status IN ('failed','stopped') FOR UPDATE"
        ),
        keys,
    ).one_or_none()
    if not row:
        raise Problem()
    config = m.EvaluationConfig.model_validate(row.config)
    current = configuration(db, org_id, config.label)
    # d053075 uses the same four-way plan, shuffle and stored references.
    # Upgrade only on explicit resume, never during a run or while scoring.
    if row.mode is None:
        if row.processed != len(item.questions) or row.processed >= item.plan.total:
            raise Problem("evaluation_changed", 409)
        if config.build == "5fb0188ae108":
            config = config.model_copy(update={"build": current.build})
    if current != config:
        raise Problem("evaluation_changed", 409)
    changed = (
        db.execute(
            text(
                """UPDATE evaluation_jobs SET status='running',error=NULL,session_hash=:digest,
        config=CAST(:config AS jsonb),attempts=0,available=clock_timestamp(),lease=NULL WHERE """
                + JOB_KEY
                + " AND NOT EXISTS(SELECT 1 FROM evaluation_jobs WHERE "
                + OWN
                + " AND set_id=:set_id AND status='running') RETURNING "
                + JOB_FIELDS
            ),
            {**keys, "digest": user.digest, "config": current.model_dump_json()},
        )
        .mappings()
        .one_or_none()
    )
    if not changed:
        raise Problem("evaluation_busy", 409)
    return m.EvaluationJob.model_validate(changed)
