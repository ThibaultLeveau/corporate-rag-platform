"""Reserve organization capacity in the same transaction as the job lease."""

from dataclasses import dataclass
from typing import Literal
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.engine import Connection

# Classify by bounded work, not the compressed size of a scan or an archive.
# An article is stored as Markdown but can include large, separate attachments.
SHORT_BYTES = 8192
SHORT = f"""(q.size<={SHORT_BYTES} AND q.format IN ('txt','md') AND NOT EXISTS (
    SELECT FROM documents d WHERE d.org_id=q.org_id AND d.id=q.document_id AND d.article
))"""
PRIORITY = """q.available - CASE WHEN q.size<=1048576 THEN interval '30 seconds'
                            ELSE interval '0' END"""

type Queue = Literal["version", "attachment", "index", "check"]
WAITING: dict[Queue, str] = {
    "version": f"""SELECT q.org_id,{SHORT} AS short,{PRIORITY} AS priority
        FROM versions q WHERE q.state IN ('pending','indexing') AND q.available<=now()""",
    "attachment": """SELECT org_id,false AS short,available AS priority FROM article_attachments
        WHERE state IN ('pending','checking') AND available<=now()""",
    "index": """SELECT org_id,false AS short,available AS priority FROM embedding_jobs
        WHERE state<>'failed' AND available<=now()""",
    "check": """SELECT org_id,false AS short,available AS priority FROM search_checks
        WHERE state IN ('pending','running') AND available<=now()""",
}
ACTIVE = f"""WITH active AS (
    SELECT q.org_id,{SHORT} AS short FROM versions q
      WHERE q.state='indexing' AND q.available>now()
    UNION ALL SELECT org_id,false FROM article_attachments WHERE state='checking' AND available>now()
    UNION ALL SELECT org_id,false FROM embedding_jobs WHERE state='indexing' AND available>now()
    UNION ALL SELECT org_id,false FROM search_checks WHERE state='running' AND available>now()
)"""


@dataclass(frozen=True)
class Turn:
    org: UUID
    short: bool


def reserve(
    conn: Connection, queue: Queue, *, short: bool | None = False
) -> Turn | None:
    candidate = conn.execute(
        text(
            ACTIVE
            + f""", waiting AS ({WAITING[queue]}),
          turns AS (SELECT org_id,short,min(priority) AS priority FROM waiting
                    WHERE CAST(:short AS boolean) IS NULL OR short=:short GROUP BY org_id,short)
        SELECT o.id,t.short FROM turns t JOIN organizations o ON o.id=t.org_id
        WHERE NOT EXISTS(SELECT FROM active a WHERE a.org_id=t.org_id AND a.short=t.short)
        ORDER BY (SELECT count(*) FROM active a WHERE a.org_id=o.id),
                 o.last_dispatch NULLS FIRST,o.id,t.priority
        FOR NO KEY UPDATE OF o SKIP LOCKED LIMIT 1"""
        ),
        {"short": short},
    ).one_or_none()
    if not candidate:
        return None
    # Another claimant could have committed between the first statement's
    # snapshot and its row lock. Read again under that lock at READ COMMITTED.
    granted = conn.scalar(
        text(
            ACTIVE
            + """ UPDATE organizations SET last_dispatch=clock_timestamp()
        WHERE id=:org AND NOT EXISTS (
            SELECT FROM active WHERE org_id=:org AND short=:short
        ) RETURNING id"""
        ),
        {"org": candidate.id, "short": candidate.short},
    )
    return Turn(candidate.id, candidate.short) if granted else None
