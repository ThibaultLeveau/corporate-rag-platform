"""Worker validation for a bounded, mandatory draft attachment."""

import hashlib
import logging
from uuid import UUID, uuid4

from pydantic import BaseModel, TypeAdapter
from sqlalchemy import text
from sqlalchemy.orm import Session

from service import articles, directory, dispatch, parsers, quotas, review, uploads
from service.blocks import Chunk, Region
from service.db import engine
from service.errors import Problem
from service.visibility import Visibility

CHUNKS = TypeAdapter(list[Chunk])
log = logging.getLogger("worker")


class Job(BaseModel):
    org: UUID
    draft: UUID
    id: UUID
    lease: UUID
    attempts: int


def claim() -> Job | None:
    with engine.begin() as conn:
        turn = dispatch.reserve(conn, "attachment")
        if not turn:
            return None
        row = (
            conn.execute(
                text("""WITH candidate AS (
            SELECT org_id,draft_id,id FROM article_attachments
            WHERE org_id=:org AND state IN ('pending','checking') AND available<=clock_timestamp()
            ORDER BY available,org_id,id LIMIT 1 FOR UPDATE SKIP LOCKED)
            UPDATE article_attachments a SET state='checking',lease=gen_random_uuid(),
              attempts=least(4,attempts+1),available=clock_timestamp()+interval '100 seconds'
            FROM candidate c WHERE (a.org_id,a.draft_id,a.id)=(c.org_id,c.draft_id,c.id)
            RETURNING a.org_id AS org,a.draft_id AS draft,a.id,a.lease,a.attempts"""),
                {"org": turn.org},
            )
            .mappings()
            .one_or_none()
        )
        return Job.model_validate(row) if row else None


ACTIVE = """org_id=:org AND draft_id=:draft AND id=:id AND lease=:lease AND state='checking'
         AND available>clock_timestamp()"""


def authorize(db: Session, job: Job) -> None:
    db.execute(
        text("SELECT id FROM organizations WHERE id=:org FOR UPDATE"), job.model_dump()
    )
    author = db.scalar(
        text("SELECT user_id FROM article_drafts WHERE org_id=:org AND id=:draft"),
        job.model_dump(),
    )
    if not author:
        raise Problem()
    rights = Visibility(job.org, author, directory.access(db, job.org, author))
    draft = articles.read(db, rights, job.draft)
    if draft.outdated:
        raise Problem("draft_outdated", 409)
    if not db.scalar(
        text("SELECT 1 FROM article_attachments WHERE " + ACTIVE), job.model_dump()
    ):
        raise Problem()


def validate(job: Job) -> None:
    if job.attempts > 3:
        raise Problem("interrupted", 409)
    with Session(engine) as db, db.begin():
        authorize(db, job)
        policy = review.settings(db, job.org)
        row = db.execute(
            text(
                "SELECT filename,content,digest,size FROM article_attachments WHERE "
                + ACTIVE
            ),
            job.model_dump(),
        ).one()
    data = bytes(row.content)
    if len(data) != row.size or hashlib.sha256(data).digest() != row.digest:
        raise Problem("integrity_failed", 503)
    fmt = uploads.file_type(row.filename)
    chunks = parsers.run(fmt, data, policy, CHUNKS, "attachment")
    # Never carry a partial or unreviewed OCR transcript into an article.
    check = review.requires_review(policy, chunks) or any(
        isinstance(c.location, Region) and c.location.confidence is not None
        for c in chunks
    )
    preview = CHUNKS.dump_json(chunks, exclude_none=True)
    if not chunks or len(preview) > 4194304:
        raise Problem("parser_limit", 422)
    with Session(engine) as db, db.begin():
        authorize(db, job)
        if review.settings(db, job.org) != policy:
            raise Problem("attachment_policy", 409)
        quotas.reserve(db, job.org, [], extra=len(preview))
        db.execute(
            text(
                """UPDATE article_attachments SET state=:state,preview=:parsed,checksum=sha256(:parsed),
            content=CASE WHEN downloadable THEN content END,lease=NULL WHERE """
                + ACTIVE
                + " RETURNING id"
            ),
            {
                **job.model_dump(),
                "parsed": preview,
                "state": "review" if check else "ready",
            },
        ).scalar_one()


def process() -> bool:
    job = claim()
    if not job:
        return False
    try:
        validate(job)
        outcome = "validated"
    except Exception as exc:  # noqa: BLE001 - do not expose parser diagnostics or document text
        outcome = exc.code if isinstance(exc, Problem) else "interrupted"
        with engine.begin() as conn:
            conn.execute(
                text(
                    """UPDATE article_attachments SET state='failed',content=NULL,error=:reason,lease=NULL
                WHERE """
                    + ACTIVE
                ),
                {**job.model_dump(), "reason": outcome},
            )
    log.info(
        "job=%s org=%s attachment=%s outcome=%s", uuid4(), job.org, job.id, outcome
    )
    return True
