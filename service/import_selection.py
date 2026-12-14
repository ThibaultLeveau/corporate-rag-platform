"""Edit an active file manifest while keeping individual part URLs immutable."""

import hashlib
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.orm import Session

from service import folders, import_views, imports, manifest, quotas
from service.errors import Problem
from service.visibility import Visibility


def changed(db: Session, rights: Visibility, batch: UUID) -> manifest.BatchDetails:
    db.execute(
        text("DELETE FROM import_previews WHERE org_id=:org AND batch_id=:batch"),
        {"org": rights.org, "batch": batch},
    )
    return import_views.details(db, rights, batch)


def append(
    db: Session, rights: Visibility, batch: UUID, data: manifest.AddItems, key: UUID
) -> manifest.BatchDetails:
    current = import_views.details(db, rights, batch)
    params = {
        "org": rights.org,
        "user": rights.user,
        "batch": batch,
        "key": key,
        "digest": hashlib.sha256(data.model_dump_json().encode()).digest(),
    }
    prior = db.execute(
        text("""SELECT batch_id,fingerprint FROM import_additions
        WHERE org_id=:org AND user_id=:user AND request_id=:key"""),
        params,
    ).one_or_none()
    if prior:
        if prior.batch_id != batch or prior.fingerprint != params["digest"]:
            raise Problem("conflict", 409)
        return current
    if not current.appendable:
        raise Problem("selection_closed", 409)
    depth = len(folders.destination(db, rights, current, current.folder_id))
    # Validate additions together with the live paths to catch collisions
    # between a file and an existing directory, even across requests.
    entries = [
        manifest.Entry(path=item.path, size=item.size, sha256=item.sha256)
        for item in current.items
    ]
    rows = manifest.prepare(
        [manifest.Member(entry, None) for entry in [*entries, *data.files]],
        depth,
        quotas.limits(db, rights.org),
    )[len(entries) :]
    last = db.execute(
        text("""UPDATE import_batches SET last_position=last_position+:count
        WHERE org_id=:org AND id=:batch AND user_id=:user AND last_position+:count<=500
        AND created>=clock_timestamp()-interval '24 hours' RETURNING last_position"""),
        {**params, "count": len(rows)},
    ).scalar_one_or_none()
    if last is None:
        raise Problem("import_limit", 413)
    for position, row in enumerate(rows, last - len(rows) + 1):
        row["position"] = position
    imports.add_rows(db, rights, batch, rows)
    db.execute(
        text("""INSERT INTO import_additions(org_id,batch_id,user_id,request_id,fingerprint)
        VALUES(:org,:batch,:user,:key,:digest)"""),
        params,
    )
    return changed(db, rights, batch)


def remove(
    db: Session, rights: Visibility, batch: UUID, position: int
) -> manifest.BatchDetails:
    current = import_views.summary(db, rights, batch)
    item = import_views.items(db, rights, batch, position)[0]
    if (
        current.source != "files"
        or current.archive_format is not None
        or item.state not in ("waiting", "staged", "rejected")
        or not current.remaining
    ):
        raise Problem("selection_closed", 409)
    if current.total <= 1:
        raise Problem("last_item", 409)
    # The upload FK releases reservations and queues a post-commit purge.
    result = db.execute(
        text("""DELETE FROM import_items i USING import_batches b
        WHERE (i.org_id,i.batch_id)=(b.org_id,b.id) AND i.org_id=:org AND b.user_id=:user
        AND i.batch_id=:batch AND i.position=:position AND i.state IN ('waiting','rejected')
        AND b.created>=clock_timestamp()-interval '24 hours' RETURNING i.position"""),
        {"org": rights.org, "user": rights.user, "batch": batch, "position": position},
    ).scalar_one_or_none()
    if result is None:
        raise Problem("selection_closed", 409)
    return changed(db, rights, batch)
