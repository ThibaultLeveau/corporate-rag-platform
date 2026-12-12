"""Offline, all-or-nothing embedding space change. Stop API and workers first."""

import argparse
import json
from itertools import groupby

from sqlalchemy import text
from sqlalchemy.orm import Session

from service import embeddings
from service.db import engine
from service.errors import Problem


def rebuild(db: Session, model: str) -> int:
    if model not in embeddings.available():
        raise Problem("unapproved", 422)
    embeddings.selected(db, exclusive=True)
    db.execute(text("LOCK TABLE documents,versions,passages IN EXCLUSIVE MODE NOWAIT"))
    if db.scalar(
        text(
            "SELECT EXISTS(SELECT FROM versions WHERE state IN ('pending','indexing')) OR EXISTS(SELECT FROM embedding_jobs WHERE state<>'failed')"
        )
    ):
        raise Problem("index_busy", 409)
    profile = embeddings.profile(model)
    # Obsolete versions remain private. Only the currently published text is sent.
    rows = db.execute(
        text("""SELECT p.org_id,p.id,p.body FROM passages p JOIN documents d
        ON (d.org_id,d.id,d.published)=(p.org_id,p.document_id,p.version)
        JOIN organizations o ON o.id=d.org_id WHERE o.embedding_provider IS NULL
        ORDER BY p.org_id,p.id""").execution_options(yield_per=16)
    )
    count = 0
    dimension = None
    for partition in rows.partitions(16):
        for _, group in groupby(partition, key=lambda r: r.org_id):
            batch = list(group)
            vectors = embeddings.embed(model, [r.body for r in batch])
            if dimension is None:
                dimension = len(vectors[0])
            if any(len(v) != dimension for v in vectors):
                raise Problem("embedding_failed", 502)
            db.execute(
                text(
                    "UPDATE passages SET embedding=CAST(:data AS vector) WHERE org_id=:org AND id=:id"
                ),
                [
                    {"org": row.org_id, "id": row.id, "data": json.dumps(vector)}
                    for row, vector in zip(batch, vectors, strict=True)
                ],
            )
            count += len(batch)
    db.execute(
        text("""UPDATE versions v SET profile=:profile FROM documents d JOIN organizations o ON o.id=d.org_id WHERE o.embedding_provider IS NULL AND
               (v.org_id,v.document_id,v.number)=(d.org_id,d.id,d.published)"""),
        {"profile": profile},
    )
    db.execute(text("UPDATE embedding_choice SET model=:model"), {"model": model})
    return count


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model", choices=embeddings.available())
    args = parser.parse_args()
    with Session(engine) as db, db.begin():
        total = rebuild(db, args.model)
    print(f"Reindexed {total} passages.")
