"""Reconcile a bounded page in one commit with its cursor. Never trust a page URL."""

import hashlib
import json
from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import UUID

from pydantic import ValidationError
from sqlalchemy import text
from sqlalchemy.orm import Session

from service import directory, folders, library
from service import schemas as s
from service.blocks import FileType
from service.db import engine
from service.errors import Problem
from service.servicenow import knowledge as km
from service.servicenow import store
from service.servicenow.transport import Client, Row
from service.servicenow.windows import Progress
from service.visibility import Visibility


@dataclass(frozen=True)
class Copy:
    title: str
    fmt: FileType
    data: bytes
    metadata: Row


def copy(
    client: Client, record: km.Record, item: km.Rendering, file: km.File | None = None
) -> Copy:
    title, raw = km.content(item)
    fmt: FileType = "txt"
    if file:
        fmt = km.file_format(file)
        raw = km.file_bytes(client, record, file)
        title = (record.number + " · " + file.file_name)[:96]
    raw, digest = library.verify_upload(fmt, raw, None)
    key = "/".join([record.family, record.language, file.sys_id if file else "article"])
    return Copy(
        title,
        fmt,
        raw,
        {
            "key": key,
            "record": record.model_dump(mode="json"),
            "file": file.model_dump() if file else None,
            "sha256": digest.hex(),
            "rendering": km.fingerprint(item),
            "display": s.ServiceNowSource(
                related_url=client.row["origin"]
                + "/"
                + record.publication
                + ".do?sys_id="
                + record.source
                if record.source
                else None,
                number=record.number,
                revision=record.revision,
                language=record.language,
                url=client.row["origin"] + "/kb_view.do?sys_kb_id=" + record.sys_id,
                synced=datetime.now(UTC),
                filename=file.file_name if file else None,
            ).model_dump(mode="json"),
        },
    )


def persist(
    db: Session, row: Row, rights: Visibility, target: s.Destination, entry: Copy
) -> bool:
    params = {
        **row,
        "key": entry.metadata["key"],
        "metadata": json.dumps(entry.metadata),
    }
    prior = db.execute(
        text("""SELECT d.id,d.sn_source,d.sn_generation,v.state FROM documents d JOIN versions v ON
        (v.org_id,v.document_id,v.number)=(d.org_id,d.id,d.latest)
        WHERE d.org_id=:org_id AND d.sn_connection=:id AND d.sn_source->>'key'=:key"""),
        params,
    ).one_or_none()
    if prior:
        if prior.sn_generation == row["generation"] and all(
            prior.sn_source[field] == entry.metadata[field]
            for field in ("sha256", "rendering", "file", "record")
        ):
            db.execute(
                text("""UPDATE documents SET sn_seen=:cycle,sn_source=CAST(:metadata AS jsonb)
                WHERE org_id=:org_id AND id=:doc"""),
                {**params, "doc": prior.id},
            )
            return False
        # A revision gets a new immutable local proof. Cascades invalidate all
        # references to the predecessor and enqueue its private originals.
        db.execute(
            text("DELETE FROM documents WHERE org_id=:org_id AND id=:doc"),
            {**params, "doc": prior.id},
        )
    doc = library.create_document(
        db,
        rights,
        target,
        entry.title,
        entry.fmt,
        entry.data,
        hashlib.sha256(entry.data).digest(),
        preview_only=True,
    )
    db.execute(
        text("""UPDATE documents SET sn_seen=:cycle,sn_connection=:id,sn_generation=:generation,
                    sn_source=CAST(:metadata AS jsonb),language=:language
                    WHERE org_id=:org_id AND id=:doc"""),
        {**params, "doc": doc.id, "language": entry.metadata["display"]["language"]},
    )
    return True


def verify_input(db: Session, org: UUID, connection: UUID, source: Row) -> None:
    """Check publisher access again before sending queued bytes to an embedder."""
    row = store.get(db, org, connection)
    client = Client(row, "index", budget=8)
    record = km.Record.model_validate(source["record"])
    check = client.call(
        "verify",
        ids=[record.sys_id],
        publication=client.policy.publication,
        descendants=client.policy.descendants,
    )
    if (
        len(check.get("items", [])) != 1
        or km.Record.model_validate(check["items"][0]) != record
        or not record.eligible(client.policy)
    ):
        raise Problem("sn_revision", 409)
    item = km.article(client, record)
    if km.fingerprint(item) != source["rendering"]:
        raise Problem("sn_revision", 409)
    if source["file"]:
        file = km.attachments(item).get(source["file"]["sys_id"])
        if (
            not file
            or file.model_dump() != source["file"]
            or hashlib.sha256(km.file_bytes(client, record, file)).hexdigest()
            != source["sha256"]
        ):
            raise Problem("sn_revision", 409)


def run(row: Row, start: float) -> None:
    client = Client(row, "index", budget=50)
    progress = Progress.model_validate(row.get("checkpoint") or {})
    windowed = client.policy.incremental or client.policy.events
    now = datetime.now(UTC)
    if windowed:
        if not progress.begin(client, now):
            with Session(engine) as db, db.begin():
                db.execute(
                    text("""UPDATE sn_connections SET sync_lease=NULL,
                    next_sync=clock_timestamp()+:delay*interval '1 second',failures=0
                    WHERE org_id=:org_id AND id=:id AND revision=:revision AND sync_lease=:sync_lease"""),
                    {**row, "delay": progress.delay(now, True)},
                )
            return
        client.row = {**row, "checkpoint": progress.model_dump(mode="json")}
    page = km.inventory(client, row["cursor_id"])
    copies: list[Copy] = []
    excluded = 0
    for record in page.items:
        try:
            item = km.article(client, record)
            copies.append(copy(client, record, item))
        except Problem as error:
            if error.code not in ("sn_denied", "sn_missing", "sn_empty", "sn_revision"):
                raise
            excluded += 1
            continue
        if client.policy.files:
            for file in km.attachments(item).values():
                try:
                    copies.append(copy(client, record, item, file))
                except ValidationError:
                    excluded += 1
                except Problem as error:
                    if error.code in (
                        "sn_network",
                        "sn_expired",
                        "sn_quota",
                        "sn_budget",
                    ):
                        raise
                    excluded += 1
    if len({c.metadata["key"] for c in copies}) != len(copies):
        raise Problem("sn_revision", 409)
    with Session(engine) as db, db.begin():
        db.execute(
            text("SELECT id FROM organizations WHERE id=:org_id FOR UPDATE"), row
        )
        if not db.scalar(
            text("""SELECT 1 FROM sn_connections WHERE org_id=:org_id AND id=:id AND revision=:revision
               AND sync_lease=:sync_lease AND importing AND NOT suspended AND next_sync>clock_timestamp() FOR UPDATE"""),
            row,
        ):
            return
        org, owner = row["org_id"], row["owner_id"]
        # Creating a local copy must never fetch unrelated sources with the
        # owner's delegated token. Only the index client may feed this job.
        rights = Visibility(
            org, owner, directory.access(db, org, owner), include_external=False
        )
        destination = client.policy.destination
        if not destination:
            raise Problem("sn_selection", 409)
        folder = folders.folder(db, rights, destination, read_only=True)
        target = s.Destination(
            branch_id=folder.branch_id, team_id=folder.team_id, folder_id=destination
        )
        changed = sum(persist(db, row, rights, target, entry) for entry in copies)
        issue = "sn_partial" if excluded else None
        delta = bool(progress.lower)
        if page.complete and not delta:
            # Unknown disappearances (including empty inventories) are never
            # deletions. Hide them until a fresh proof and inventory agree.
            missing = db.scalar(
                text("""UPDATE documents SET sn_generation=0 WHERE org_id=:org_id
              AND sn_connection=:id AND sn_seen IS DISTINCT FROM :cycle RETURNING 1"""),
                row,
            )
            if missing:
                issue = "sn_incomplete"
        delay = client.policy.interval * 60 if page.complete else 1
        if page.complete and windowed:
            now = datetime.now(UTC)
            progress.finish(now, client.policy.interval)
            delay = progress.delay(now, client.policy.events)
        db.execute(
            text("""UPDATE sn_connections SET cursor_id=:cursor,checkpoint=CAST(:checkpoint AS jsonb),
            cycle=CASE WHEN :done THEN gen_random_uuid() ELSE cycle END,
            last_sync=CASE WHEN :done THEN clock_timestamp() ELSE last_sync END,
            next_sync=clock_timestamp()+:delay*interval '1 second',sync_lease=NULL,failures=0,sync_error=:error
            WHERE org_id=:org_id AND id=:id"""),
            {
                **row,
                "cursor": page.cursor or "",
                "done": page.complete,
                "error": issue,
                "delay": delay,
                "checkpoint": progress.model_dump_json() if windowed else None,
            },
        )
        store.log(
            db, row, "delta" if delta else "inventory", issue or "ok", changed, start
        )
