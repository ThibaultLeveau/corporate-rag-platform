"""Offline, all-or-nothing embedding space change. Stop API and workers first."""

import argparse
import json
from itertools import groupby

from sqlalchemy import text
from sqlalchemy.orm import Session

from service import embeddings, windows
from service.db import engine
from service.errors import Problem
from service.visibility import CURRENT


def rebuild(db: Session, model: str) -> int:
    if model not in embeddings.available():
        raise Problem("unapproved", 422)
    embeddings.selected(db, exclusive=True)
    db.execute(
        text(
            "LOCK TABLE documents,versions,passages,passage_parts,search_checks IN EXCLUSIVE MODE NOWAIT"
        )
    )
    if db.scalar(
        text(
            "SELECT EXISTS(SELECT FROM versions WHERE state IN ('pending','indexing')) OR EXISTS(SELECT FROM embedding_jobs WHERE state<>'failed')"
        )
    ):
        raise Problem("index_busy", 409)
    profile = embeddings.profile(model)
    # The table locks freeze writes, never time. Roll back this offline job
    # if any active deadline passes before the atomic model change.
    deadline = db.scalar(
        text(
            """SELECT min(d.expires_at) FROM documents d JOIN organizations o ON o.id=d.org_id
               WHERE o.embedding_provider IS NULL AND d.published IS NOT NULL AND """
            + CURRENT
        )
    )

    def guard() -> None:
        if deadline is not None and db.scalar(
            text("SELECT clock_timestamp()>=:deadline"), {"deadline": deadline}
        ):
            raise Problem("content_expired", 409)

    def encode(values: list[str]) -> embeddings.Vectors:
        guard()
        return embeddings.embed(model, values)

    # Obsolete versions remain private. Only the currently published text is sent.
    rows = db.execute(
        text(
            """SELECT p.org_id,p.id,p.body FROM passages p JOIN documents d
        ON (d.org_id,d.id,d.published)=(p.org_id,p.document_id,p.version)
        JOIN organizations o ON o.id=d.org_id WHERE o.embedding_provider IS NULL AND """
            + CURRENT
            + """
        ORDER BY p.org_id,p.id"""
        ).execution_options(yield_per=16)
    )
    space = embeddings.Space(None, model)
    count = 0
    dimension = None
    for partition in rows.partitions(16):
        for org, group in groupby(partition, key=lambda r: r.org_id):
            batch = list(group)
            inputs = [windows.split(space, r.body) for r in batch]
            vectors = windows.encode(inputs, encode)
            if dimension is None:
                dimension = len(vectors[0][0])
            if any(
                len(v) != dimension for group_vectors in vectors for v in group_vectors
            ):
                raise Problem("embedding_failed", 502)
            db.execute(
                text(
                    "UPDATE passages SET embedding=CAST(:data AS vector) WHERE org_id=:org AND id=:id"
                ),
                [
                    {"org": row.org_id, "id": row.id, "data": json.dumps(vector[0])}
                    for row, vector in zip(batch, vectors, strict=True)
                ],
            )
            ids = [row.id for row in batch]
            db.execute(
                text(
                    "DELETE FROM passage_parts WHERE org_id=:org AND passage_id=ANY(CAST(:ids AS uuid[]))"
                ),
                {"org": org, "ids": ids},
            )
            windows.additional(db, org, ids, inputs, vectors)
            count += len(batch)
    db.execute(
        text(
            """UPDATE versions v SET profile=:profile FROM documents d JOIN organizations o ON o.id=d.org_id WHERE o.embedding_provider IS NULL AND """
            + CURRENT
            + """ AND
               (v.org_id,v.document_id,v.number)=(d.org_id,d.id,d.published)"""
        ),
        {"profile": profile},
    )
    db.execute(text("UPDATE embedding_choice SET model=:model"), {"model": model})
    db.execute(
        text("""UPDATE search_checks SET state='pending',rank=NULL,checked=NULL,
      lease=NULL,attempts=0,available=now() WHERE org_id IN
      (SELECT id FROM organizations WHERE embedding_provider IS NULL)""")
    )
    guard()
    return count


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model", choices=embeddings.available())
    args = parser.parse_args()
    with Session(engine) as db, db.begin():
        total = rebuild(db, args.model)
    print(f"Reindexed {total} passages.")
