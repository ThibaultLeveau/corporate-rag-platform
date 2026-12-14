"""Bind references to the original batch and recheck all participants at read time."""

import json
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.orm import Session

from service import library
from service import schemas as s
from service.article_links import LinkedPassages
from service.blocks import Chunk, Section
from service.dita_references import Reference, address, resolve
from service.errors import Problem
from service.visibility import VISIBLE, Visibility


def register(db: Session, org: UUID, doc: UUID, version: int) -> None:
    params = {"org": org, "doc": doc, "version": version}
    # Positions, unlike file names, cannot be recycled. Freeze the set
    # at submission so a later addition never satisfies an old pointer.
    row = db.execute(
        text("""SELECT i.batch_id,i.position,i.path,
        ARRAY(SELECT j.position FROM import_items j
        WHERE j.org_id=i.org_id AND j.batch_id=i.batch_id
         AND lower(j.path) LIKE ANY(ARRAY['%.dita','%.ditamap'])
         AND j.state IN ('sent','staged','waiting') ORDER BY j.position) AS members
        FROM import_items i WHERE i.org_id=:org AND i.document_id=:doc
        AND i.version=:version AND i.state='sent'"""),
        params,
    ).one()
    db.execute(
        text("""INSERT INTO dita_files(org_id,document_id,version,batch_id,position,address,members)
        VALUES(:org,:doc,:version,:batch,:position,:address,:members)"""),
        {
            **params,
            "batch": row.batch_id,
            "position": row.position,
            "address": address(row.batch_id, row.path),
            "members": row.members,
        },
    )


def blocks(chunks: list[Chunk]) -> dict[tuple[str, ...], int]:
    # Untitled topicrefs and empty conrefs have no independent passage.
    # Place them under the nearest visible containing heading, or the
    # opening block of their own topic, without inventing evidence.
    result: dict[tuple[str, ...], int] = {}
    for chunk in chunks:
        loc = chunk.location
        if not isinstance(loc, Section) or not loc.dita or not loc.element:
            continue
        path = tuple(loc.element)
        result.setdefault(path, loc.block)
        if loc.role == "heading":
            result.setdefault(path[:-1], loc.block)
    return result


def persist(
    db: Session,
    org: UUID,
    doc: UUID,
    version: int,
    chunks: list[Chunk],
    refs: list[Reference],
) -> int:
    params = {"org": org, "doc": doc, "version": version}
    base = db.scalar(
        text("""SELECT address FROM dita_files WHERE org_id=:org
        AND document_id=:doc AND version=:version"""),
        params,
    )
    if not base:
        # Legacy, restored or independently created versions have no
        # verified membership. Never infer it from titles or current folders.
        return 0
    anchors = blocks(chunks)
    links: dict[str, list[dict[str, str]]] = {}
    definitions: dict[str, dict[str, str] | None] = {}
    for ref in refs:
        file_key = resolve(base, ref.path)
        if file_key is None:
            continue
        entry = {"file": file_key, "fragment": ref.fragment, "key": ref.key}
        for name in ref.defines:
            # Even identical duplicate key declarations are ambiguous.
            definitions[name] = None if name in definitions else entry
        path = tuple(ref.source)
        while path and path not in anchors:
            path = path[:-1]
        if path:
            links.setdefault(str(anchors[path]), []).append(entry)
    db.execute(
        text("""UPDATE dita_files SET links=CAST(:links AS jsonb),
        definitions=CAST(:definitions AS jsonb) WHERE org_id=:org
        AND document_id=:doc AND version=:version"""),
        {**params, "links": json.dumps(links), "definitions": json.dumps(definitions)},
    )
    return sum(len(items) for items in links.values())


# Intersect the versioned origin, key-defining map (if needed) and target
# with the same scope before resolving any fragment or counting a page.
# Direct key definitions only. No recursive key chains or remote fallback.
LOOKUP = (
    """WITH origin AS MATERIALIZED (
        SELECT f.batch_id,f.members,f.links->(p.location->>'block') AS edges"""
    + library.ACTIVE_FROM
    + """ LEFT JOIN dita_files f ON (f.org_id,f.document_id,f.version)=(p.org_id,p.document_id,p.version)
        WHERE p.id=:source AND p.location->'dita' IS NOT NULL AND p.attachment_id IS NULL AND """
    + VISIBLE
    + """), allowed AS MATERIALIZED (
        SELECT f.document_id,f.version,f.position,f.members,f.definitions,
            f.address[cardinality(f.address)] AS file_key
        FROM origin o JOIN dita_files f ON f.org_id=:org AND f.batch_id=o.batch_id AND f.position=ANY(o.members)
        JOIN documents d ON (d.org_id,d.id,d.published)=(f.org_id,f.document_id,f.version)
        WHERE """
    + VISIBLE
    + """), edges AS (
        SELECT n, item->>'file' AS file_key,item->>'fragment' AS fragment,item->>'key' AS name
        FROM origin o, jsonb_array_elements(o.edges) WITH ORDINALITY AS ptr(item,n)
    ), keys AS (
        SELECT e.n,e.fragment,m.members,m.definitions->e.name AS binding,
            count(*) OVER(PARTITION BY e.n) AS matches
        FROM edges e JOIN allowed m ON e.name<>'' AND m.definitions ? e.name
    ), targets AS (
        SELECT n,file_key,fragment,NULL::integer[] AS members FROM edges WHERE name=''
        UNION ALL
        SELECT n,binding->>'file',
            CASE WHEN fragment='' THEN binding->>'fragment'
                 ELSE (binding->>'fragment')||'/'||fragment END,members
        FROM keys WHERE matches=1 AND (fragment='' OR
            (binding->>'fragment'<>'' AND strpos(binding->>'fragment','/')=0))
    ), hits AS (
        SELECT t.n,first_block.id FROM targets t JOIN allowed a ON t.file_key=a.file_key
            AND (t.members IS NULL OR a.position=ANY(t.members))
        CROSS JOIN LATERAL (
          SELECT p.id FROM passages p WHERE p.org_id=:org AND p.document_id=a.document_id
            AND p.version=a.version AND p.location->'dita' IS NOT NULL
            AND (t.fragment='' OR CASE WHEN p.location#>>'{dita,map}'='true'
                 THEN t.fragment=p.location#>>'{dita,id}'
                 ELSE split_part(t.fragment,'/',1)=p.location#>>'{dita,topic}'
                    AND (strpos(t.fragment,'/')=0 OR split_part(t.fragment,'/',2)=p.location#>>'{dita,id}')
                 END)
          ORDER BY p.position LIMIT 1
        ) first_block
    ), distinct_hits AS (
        SELECT id,min(n) AS first_link FROM hits WHERE id<>:source GROUP BY id
    )
    SELECT page.*, (SELECT count(*) FROM distinct_hits) AS total FROM origin
    LEFT JOIN LATERAL (SELECT """
    + library.PASSAGE
    + library.ACTIVE_FROM
    + """ JOIN distinct_hits h ON h.id=p.id WHERE """
    + VISIBLE
    + """ ORDER BY h.first_link,p.id LIMIT 10 OFFSET :offset) page ON true"""
)


def follow(
    db: Session, rights: Visibility, passage: UUID, data: s.Selection, offset: int
) -> LinkedPassages:
    params = {**rights.filter(db, data), "source": passage, "offset": offset}
    rows = db.execute(text(LOOKUP), params).mappings().all()
    if not rows:
        raise Problem()
    total = rows[0]["total"]
    items = [
        s.Passage.model_validate({k: v for k, v in row.items() if k != "total"})
        for row in rows
        if row["id"] is not None
    ]
    if len(items) != min(10, max(0, total - offset)):
        raise Problem()
    return LinkedPassages(items=items, total=total)
