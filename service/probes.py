"""Private, scope-bound regression questions. Never store other search results."""

import logging
from uuid import UUID, uuid4

from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.orm import Session

from service import directory, library, retrieval
from service import schemas as s
from service.db import engine
from service.errors import Problem
from service.visibility import EDITABLE, VISIBLE, Visibility

MAX_CHECKS = 50

# Only the original passage FK is durable. Resolve the corresponding text in
# the current publication. Never return the obsolete body, location or title.
SELECT = (
    """
 SELECT c.id,c.question,c.team_id,c.branch_id,c.folder_id,c.include_subfolders,c.state,c.rank,c.checked,
   d.id AS document_id,d.title,d.published AS version,matched.id AS passage_id,matched.position+1 AS position,
   c.selected_count,ARRAY(SELECT s.document_id FROM check_documents s
      WHERE (s.org_id,s.check_id)=(c.org_id,c.id) ORDER BY s.document_id) AS document_ids
 FROM search_checks c
 JOIN passages original ON (original.org_id,original.id)=(c.org_id,c.passage_id)
 JOIN documents d ON (d.org_id,d.id)=(c.org_id,original.document_id)
 LEFT JOIN LATERAL (
    SELECT p.id,p.position FROM passages p
     WHERE (p.org_id,p.document_id,p.version)=(d.org_id,d.id,d.published)
     AND p.body=original.body AND p.section IS NOT DISTINCT FROM original.section
     AND p.location->>'kind' IS NOT DISTINCT FROM original.location->>'kind'
     AND (original.location->'region' IS NULL OR
        (p.location->'region' IS NOT NULL AND p.page=original.page))
     AND p.location->>'address' IS NOT DISTINCT FROM original.location->>'address'
     AND p.location->>'sheet' IS NOT DISTINCT FROM original.location->>'sheet'
     AND p.location->>'table' IS NOT DISTINCT FROM original.location->>'table'
     AND p.location->>'slide' IS NOT DISTINCT FROM original.location->>'slide'
     AND p.location->>'block' IS NOT DISTINCT FROM original.location->>'block'
     AND p.location->>'number' IS NOT DISTINCT FROM original.location->>'number'
     AND p.attachment_id IS NOT DISTINCT FROM original.attachment_id
     ORDER BY (p.location IS NOT DISTINCT FROM original.location) DESC,
       (p.page IS NOT DISTINCT FROM original.page) DESC, abs(p.position-original.position),p.position LIMIT 1
 ) matched ON true
 WHERE c.user_id=:user AND original.version>=d.first_visible AND d.published IS NOT NULL
 AND (CAST(:id AS uuid) IS NULL OR c.id=:id)
 AND (CAST(:doc AS uuid) IS NULL OR d.id=:doc)
 AND (CAST(:lease AS uuid) IS NULL OR
      (c.lease=:lease AND c.state='running' AND c.available>clock_timestamp()))
 AND """
    + EDITABLE
    + " AND "
    + VISIBLE
)


def available(
    db: Session,
    rights: Visibility,
    *,
    key: UUID | None = None,
    doc: UUID | None = None,
    lease: UUID | None = None,
) -> list[s.SearchCheck]:
    params = {**rights.filter(db, s.Scope()), "id": key, "doc": doc, "lease": lease}
    rows = db.execute(text(SELECT + " ORDER BY c.created DESC,c.id"), params).mappings()
    valid = []
    for row in rows:
        item = dict(row)
        if item.pop("selected_count") != len(item["document_ids"]):
            continue
        item["document_ids"] = item["document_ids"] or None
        check = s.SearchCheck.model_validate(item)
        try:
            retrieval.verify(db, rights, check, {(check.document_id, check.version)})
        except Problem as exc:
            if exc.status != 404:
                raise
            continue
        valid.append(check)
    return valid


def get(
    db: Session, rights: Visibility, key: UUID, lease: UUID | None = None
) -> s.SearchCheck:
    results = available(db, rights, key=key, lease=lease)
    if not results:
        raise Problem()
    return results[0]


def create(db: Session, rights: Visibility, data: s.CheckInput) -> s.SearchCheck:
    source = library.citation(db, rights, data.passage_id)
    retrieval.verify(db, rights, data, {(source.document_id, source.version)})
    library.document(db, rights, source.document_id, edit=True)
    params = {
        **data.model_dump(),
        "user": rights.user,
        "org": rights.org,
        "count": len(data.document_ids or []),
    }
    if (
        db.scalar(
            text(
                "SELECT count(*) FROM search_checks WHERE org_id=:org AND user_id=:user"
            ),
            params,
        )
        >= MAX_CHECKS
    ):
        raise Problem("check_limit", 409)
    key = db.scalar(
        text("""INSERT INTO search_checks(org_id,user_id,passage_id,question,branch_id,team_id,folder_id,include_subfolders,selected_count)
        VALUES(:org,:user,:passage_id,:question,:branch_id,:team_id,:folder_id,:include_subfolders,:count) RETURNING id"""),
        params,
    )
    if not isinstance(key, UUID):
        raise Problem()
    if data.document_ids:
        db.execute(
            text(
                "INSERT INTO check_documents(org_id,check_id,document_id) VALUES (:org,:id,:doc)"
            ),
            [{"org": rights.org, "id": key, "doc": doc} for doc in data.document_ids],
        )
    return get(db, rights, key)


def rerun(db: Session, rights: Visibility, key: UUID) -> s.SearchCheck:
    get(db, rights, key)
    db.execute(
        text("""UPDATE search_checks SET state='pending',rank=NULL,checked=NULL,
      lease=NULL,attempts=0,available=now() WHERE org_id=:org AND user_id=:user AND id=:id AND state NOT IN ('pending','running')"""),
        {"org": rights.org, "user": rights.user, "id": key},
    )
    return get(db, rights, key)


def remove(db: Session, rights: Visibility, key: UUID) -> None:
    get(db, rights, key)
    db.execute(
        text(
            "DELETE FROM search_checks WHERE org_id=:org AND id=:id AND user_id=:user"
        ),
        {"org": rights.org, "user": rights.user, "id": key},
    )


class Job(BaseModel):
    org: UUID
    user: UUID
    id: UUID
    lease: UUID
    attempts: int


def claim() -> Job | None:
    with engine.begin() as conn:
        row = (
            conn.execute(
                text("""WITH next AS (
          SELECT org_id,id FROM search_checks WHERE state IN ('pending','running') AND available<=now()
          ORDER BY available FOR UPDATE SKIP LOCKED LIMIT 1)
          UPDATE search_checks c SET state='running',lease=gen_random_uuid(),attempts=attempts+1,
            available=clock_timestamp()+interval '90 seconds' FROM next
          WHERE (c.org_id,c.id)=(next.org_id,next.id)
          RETURNING c.org_id AS org,c.user_id AS "user",c.id,c.lease,c.attempts""")
            )
            .mappings()
            .one_or_none()
        )
        return Job.model_validate(row) if row else None


def authorize(db: Session, job: Job) -> tuple[Visibility, s.SearchCheck]:
    rights = Visibility(job.org, job.user, directory.access(db, job.org, job.user))
    return rights, get(db, rights, job.id, job.lease)


def renew(db: Session, job: Job) -> None:
    if not db.scalar(
        text("""UPDATE search_checks SET available=clock_timestamp()+interval '90 seconds'
         WHERE org_id=:org AND id=:id AND lease=:lease AND state='running'
           AND available>clock_timestamp() RETURNING id"""),
        job.model_dump(),
    ):
        raise Problem()
    # This dedicated session holds only reads and the lease extension.
    db.commit()


def evaluate(job: Job) -> s.CheckState:
    if job.attempts > 3:
        raise Problem("interrupted", 409)
    with Session(engine) as db:
        initial, check = authorize(db, job)

        def guard() -> None:
            renew(db, job)
            rights, current = authorize(db, job)
            if rights != initial or check != current:
                raise Problem()

        hits = (
            retrieval.search(db, initial, check, guard=guard)
            if check.passage_id
            else []
        )
    # Reacquire the organization lock only after I/O. Any publication, deletion
    # or index cutover invalidates the lease before this result can be saved.
    with Session(engine) as db, db.begin():
        db.execute(
            text("SELECT id FROM organizations WHERE id=:org FOR UPDATE"),
            job.model_dump(),
        )
        rights, current = authorize(db, job)
        if rights != initial or check != current:
            raise Problem()
        retrieval.verify(
            db, rights, current, {(p.document_id, p.version) for p in hits}
        )
        rank = next(
            (i for i, p in enumerate(hits[:5], 1) if p.id == current.passage_id), None
        )
        state: s.CheckState = (
            "changed" if current.passage_id is None else "hit" if rank else "miss"
        )
        if not db.scalar(
            text("""UPDATE search_checks SET state=:state,rank=:rank,checked=clock_timestamp(),lease=NULL
          WHERE org_id=:org AND id=:id AND lease=:lease AND state='running'
            AND available>clock_timestamp() RETURNING id"""),
            {**job.model_dump(), "state": state, "rank": rank},
        ):
            raise Problem()
        return state


def process() -> bool:
    job = claim()
    if not job:
        return False
    try:
        outcome: str = evaluate(job)
    except Exception as exc:  # noqa: BLE001 - do not expose questions or provider responses
        retry = job.attempts < 3 and (
            not isinstance(exc, Problem)
            or exc.code in ("interrupted", "embedding_failed")
        )
        outcome = "pending" if retry else "failed"
        with engine.begin() as conn:
            changed = conn.scalar(
                text("""UPDATE search_checks SET state=:state,lease=NULL,
              checked=CASE WHEN :retry THEN NULL ELSE now() END,available=now()+interval '5 seconds'
              WHERE org_id=:org AND id=:id AND lease=:lease AND state='running'
                AND available>clock_timestamp() RETURNING id"""),
                {**job.model_dump(), "state": outcome, "retry": retry},
            )
            if not changed:
                outcome = "abandoned"
    logging.getLogger("worker").info(
        "check=%s org=%s outcome=%s", uuid4(), job.org, outcome
    )
    return True
