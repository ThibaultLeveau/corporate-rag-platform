"""Choose substantive, related passages within an evaluation's active catalog."""

import random
import re
import unicodedata

from sqlalchemy import text
from sqlalchemy.orm import Session

from service import evaluation_models as models
from service import evaluation_store as store
from service import evidence, library, research_evidence, retrieval, synthesis
from service import schemas as s
from service.errors import Problem
from service.visibility import Visibility

# Facts may be in short cells, so use substantive prose as a preference, not
# a minimum size for small catalogs. A heading alone never establishes a fact.
PASSAGES = (
    "SELECT d.id,p.position+1 AS position,p.section,left(p.body,3400) AS body,"
    # A paragraph can carry its own subject, condition and outcome. A table
    # coordinate can still be useful when the catalog contains only cells.
    "p.embedding,p.identifiers, CASE WHEN length(p.body)>=120"
    " AND p.location->>'kind'='section' AND coalesce(p.location->>'role','')<>'heading'"
    " THEN 2 WHEN length(p.body)>=100 THEN 1 ELSE 0 END AS substantive"
    + library.ACTIVE
    + " AND (coalesce(p.location->>'role','') <> 'heading'"
    + " OR length(btrim(substring(p.body FROM strpos(p.body,chr(10))+1)))>=60"
    + " AND strpos(p.body,chr(10))>0)"
)
ANCHOR = text(
    PASSAGES
    + " AND d.id=:doc AND p.version=:version"
    + " ORDER BY substantive DESC, (p.position<:start),p.position LIMIT 1"
)
# Filter before computing distance. Reusing the indexed vectors avoids sending
# one document to another model just to find a suitable second publication.
RELATED = text(
    "WITH other AS MATERIALIZED ("
    + PASSAGES
    + " AND d.id<>:doc AND d.id=ANY(CAST(:catalog AS uuid[])))"
    + """, representatives AS (
        SELECT DISTINCT ON (id) id,position,substantive,
               identifiers && CAST(:ids AS text[]) AS linked,
               embedding <=> CAST(:vector AS vector) AS distance
        FROM other WHERE body<>:body
        ORDER BY id,linked DESC,substantive DESC,distance,position
    )
    SELECT id,position,section,body FROM representatives r JOIN other USING(id,position)
    ORDER BY r.linked DESC,r.substantive DESC,r.distance,id LIMIT 5"""
)

# A corpus of two documents may legitimately contain two policies. A request
# to read 'both documents', on the other hand, gives away the retrieval task.
META = re.compile(
    r"\b(?:docs?|documents?|publications?|extraits?|sources?|passages?|fichiers?|"
    r"excerpts?|files?|texts?|textes?)\b|\b[ABCD]\d+\b",
    re.IGNORECASE,
)


def author_title(title: str) -> tuple[str, str | None]:
    # A catalogue entry can be labelled "OPS-12 · Weekend deliveries".
    # Preserve the subject and identifiers in it, such as a shipment number.
    prefix, separator, subject = title.partition(" · ")
    if (
        separator
        and subject.strip()
        and re.fullmatch(r"[A-Za-z][A-Za-z0-9]*[-_]\d+", prefix)
    ):
        return subject.strip(), prefix.casefold()
    return title, None


def mentions_label(value: str, labels: set[str]) -> bool:
    normalized = unicodedata.normalize("NFKC", value).replace("‐", "-")
    return bool(labels & evidence.identifiers(normalized))


def dimensions(body: str) -> set[str]:
    return {unit for _, unit in synthesis.values(body) if unit and unit != "conflict"}


def subjects(body: str) -> set[str]:
    return {
        term
        for term in retrieval.query_terms(body)["terms"].split(" | ")
        if len(term) >= 4 and term.isalpha()
    }


def select(
    db: Session,
    rights: Visibility,
    item: store.Stored,
    index: int,
    attempt: int,
    multi: bool,
) -> list[tuple[str, int, str | None, str]]:
    codes = sorted(item.documents)
    random.Random(item.id.int).shuffle(codes)
    code = codes[(index + attempt - 1) % len(codes)]
    doc = item.documents[code]
    rng = random.Random(f"{item.id}:{index}:{code}:{attempt}")
    params = rights.filter(db, s.Scope())
    anchor = db.execute(
        ANCHOR,
        {
            **params,
            "doc": doc.key,
            "version": doc.version,
            "start": rng.randrange(max(1, doc.passages)),
        },
    ).one_or_none()
    if not anchor:
        raise Problem("evaluation_evidence", 409)
    chosen = [(code, int(anchor.position), anchor.section, str(anchor.body))]
    if multi:
        by_key = {source.key: alias for alias, source in item.documents.items()}
        neighbors = db.execute(
            RELATED,
            {
                **params,
                "doc": doc.key,
                "catalog": list(by_key),
                "body": anchor.body,
                "ids": anchor.identifiers,
                "vector": anchor.embedding,
            },
        ).all()
        # A nearby paragraph can cover the same theme without offering a
        # second fact. Prefer a shared identifier, measure and subject, then
        # keep vector order on ties. Only the reviewer can establish applicability.
        ids = evidence.identifiers(anchor.body)
        units, terms = dimensions(anchor.body), subjects(anchor.body)
        ranked = sorted(
            neighbors,
            key=lambda row: (
                bool(ids & evidence.identifiers(row.body)),
                bool(units & dimensions(row.body)),
                len(terms & subjects(row.body)),
            ),
            reverse=True,
        )
        distinct = []
        seen = {models.normalized(anchor.body)}
        for candidate in ranked:
            body = models.normalized(candidate.body)
            if body not in seen:
                distinct.append(candidate)
                seen.add(body)
            if len(distinct) == 3:
                break
        if not distinct:
            raise Problem("evaluation_evidence", 409)
        # Split the existing second passage budget between alternatives.
        size = 3400 // len(distinct)
        for other in distinct:
            snippet = research_evidence.excerpt(other.body, anchor.body, size)
            chosen.append(
                (by_key[other.id], int(other.position), other.section, snippet)
            )
    return chosen
