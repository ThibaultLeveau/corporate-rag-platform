"""Both ranking arms operate on exactly the same materialized authorized set."""

import json
import re
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.orm import Session

from service import embeddings
from service.errors import Problem
from service.library import ACTIVE, PASSAGE
from service.schemas import Passage, Scope, Search
from service.visibility import VISIBLE, Visibility

CANDIDATES = (
    """
WITH eligible AS MATERIALIZED (
 SELECT p.id,p.words,p.embedding FROM documents d JOIN versions v ON
 (v.org_id,v.document_id,v.number)=(d.org_id,d.id,d.published)
 JOIN passages p ON (p.org_id,p.document_id,p.version)=(d.org_id,d.id,d.published)
 WHERE """
    + VISIBLE
    + """ AND v.profile=:profile
), q AS (SELECT to_tsquery('simple',:terms) AS query),
lexical AS (
 SELECT id,row_number() OVER (ORDER BY ts_rank_cd(words,query) DESC,id) AS position
 FROM eligible,q WHERE words @@ query ORDER BY position LIMIT 30
), semantic AS (
 SELECT id,row_number() OVER (ORDER BY embedding <=> CAST(:vector AS vector),id) AS position
 FROM eligible WHERE embedding <=> CAST(:vector AS vector) < 0.79
 ORDER BY position LIMIT 30
), ranked AS (
 SELECT id,sum(1.0/(60+position)) AS score FROM (
 SELECT * FROM lexical UNION ALL SELECT * FROM semantic WHERE :hybrid
 ) results GROUP BY id
)
"""
)
STOP = {
    "a",
    "au",
    "aux",
    "avec",
    "ce",
    "ces",
    "cela",
    "quel",
    "quels",
    "quelle",
    "quelles",
    "est",
    "la",
    "le",
    "les",
    "un",
    "une",
    "des",
    "du",
    "de",
    "dans",
    "en",
    "que",
    "qui",
    "pour",
    "et",
    "sur",
    "il",
    "l",
    "d",
    "how",
    "what",
    "when",
    "why",
    "which",
    "is",
    "are",
    "at",
    "of",
    "to",
    "on",
    "for",
    "and",
    "the",
    "in",
    "an",
    "can",
    "i",
    "do",
    "does",
}


def search(
    db: Session, rights: Visibility, query: Search, *, hybrid: bool = True
) -> list[Passage]:
    params = rights.filter(db, query)
    status = (
        db.execute(
            text(
                """SELECT DISTINCT v.profile FROM documents d JOIN versions v ON
     (v.org_id,v.document_id,v.number)=(d.org_id,d.id,d.published) WHERE """
                + VISIBLE
            ),
            params,
        )
        .scalars()
        .all()
    )
    if not status:
        return []
    model = embeddings.configured(db, rights.org)
    if set(status) != {model.fingerprint()}:
        raise Problem("reindex_required", 409)
    vector = embeddings.encode(db, rights.org, model, [query.question])[0]
    tokens = [
        w for w in re.findall(r"[^\W_]+", query.question.lower()) if w not in STOP
    ][:32]
    params.update(
        vector=json.dumps(vector),
        profile=model.fingerprint(),
        terms=" | ".join(tokens),
        hybrid=hybrid,
    )
    rows = db.execute(
        text(
            CANDIDATES
            + "SELECT "
            + PASSAGE
            + ACTIVE
            + " AND p.id IN (SELECT id FROM ranked) ORDER BY (SELECT score FROM ranked WHERE id=p.id) DESC,p.id LIMIT 8"
        ),
        params,
    )
    return [Passage.model_validate(row) for row in rows.mappings()]


type Dependency = tuple[UUID, int]


def verify(
    db: Session, rights: Visibility, scope: Scope, used: set[Dependency]
) -> None:
    params = rights.filter(db, scope)
    if used:
        rows = db.execute(
            text(
                "SELECT d.id,d.published FROM documents d WHERE "
                + VISIBLE
                + " AND d.id=ANY(CAST(:ids AS uuid[]))"
            ),
            {**params, "ids": [d for d, _ in used]},
        )
        if used != {(r.id, r.published) for r in rows}:
            raise Problem()
