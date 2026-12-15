"""An import PUT moves exactly one manifest entry into the normal version queue."""

import base64
import hashlib
from uuid import UUID, uuid4

from sqlalchemy import text
from sqlalchemy.orm import Session

from service import (
    dita_links,
    folders,
    import_views,
    library,
    manifest,
    originals,
    quotas,
    signatures,
    uploads,
)
from service import schemas as s
from service.errors import Problem
from service.manifest import (
    ArchiveImport,
    BatchDetails,
    BatchInfo,
    Choice,
    ImportItem,
    Manifest,
    Member,
    ZipImport,
)
from service.visibility import CURRENT, Visibility


def prepare(
    db: Session,
    rights: Visibility,
    data: Manifest | ZipImport | ArchiveImport,
    members: list[Member] | None = None,
    *,
    key: UUID | None = None,
) -> BatchDetails:
    if data.request_id is not None and key is not None and data.request_id != key:
        raise Problem("conflict", 409)
    if data.request_id is None:
        if not key:
            raise Problem("invalid", 422)
        data.request_id = key
    depth = len(folders.destination(db, rights, data, data.folder_id))
    params = {
        "org": rights.org,
        "user": rights.user,
        "request": data.request_id,
        "source": "zip" if isinstance(data, ZipImport) else "files",
        "archive": isinstance(data, ArchiveImport),
        "branch": data.branch_id,
        "team": data.team_id,
        "folder": data.folder_id,
        "fingerprint": hashlib.sha256(
            data.model_dump_json(exclude={"content"}).encode()
        ).digest(),
    }
    prior = db.execute(
        text("""SELECT id,fingerprint FROM import_batches
          WHERE org_id=:org AND user_id=:user AND source=:source AND request_id=:request
              AND (archive_format IS NOT NULL)=:archive"""),
        params,
    ).one_or_none()
    if prior:
        if prior.fingerprint != params["fingerprint"]:
            raise Problem("conflict", 409)
        return import_views.details(db, rights, prior.id)
    if db.scalar(
        text(
            """SELECT count(*)>=100 FROM import_batches b WHERE org_id=:org AND user_id=:user
               AND source<>'direct' AND created>=now()-interval '30 days'
               AND EXISTS(SELECT FROM import_items i WHERE i.org_id=b.org_id AND i.batch_id=b.id)"""
        ),
        params,
    ):
        raise Problem("import_history_full", 409)
    limits = quotas.limits(db, rights.org)
    archive_format = None
    if isinstance(data, ArchiveImport):
        entry = data.archive
        archive_format = manifest.archive_kind(entry.path)
        if entry.size > limits.file_mib * quotas.MIB:
            raise Problem("file_limit", 413)
        if entry.size > limits.batch_mib * quotas.MIB:
            raise Problem("import_limit", 413)
        rows: list[dict[str, object]] = [
            {
                "position": 1,
                "admission": manifest.bounds(limits, archive_format, container=True),
                "path": entry.path,
                "title": entry.path[:96],
                "size": entry.size,
                "digest": bytes.fromhex(entry.sha256),
                "error": None,
                "staged": None,
                "state": "waiting",
            }
        ]
    else:
        files = (
            [Member(entry, None) for entry in data.files]
            if isinstance(data, Manifest)
            else members
        )
        if not files:
            raise Problem("invalid_file", 422)
        rows = manifest.prepare(files, depth, limits)
    quotas.reserve(
        db,
        rights.org,
        [
            int(r["size"])
            for r in rows
            if isinstance(r["size"], int) and r["staged"] is not None
        ],
    )
    batch = db.execute(
        text("""INSERT INTO import_batches(org_id,user_id,request_id,source,branch_id,team_id,folder_id,fingerprint,last_position,preview_only,archive_format)
        VALUES (:org,:user,:request,:source,:branch,:team,:folder,:fingerprint,:last,:preview,:format) RETURNING id"""),
        {
            **params,
            "last": len(rows),
            "preview": data.preview_only,
            "format": archive_format,
        },
    ).scalar_one()
    add_rows(db, rights, batch, rows)
    return import_views.details(db, rights, batch)


def add_rows(
    db: Session, rights: Visibility, batch: UUID, rows: list[dict[str, object]]
) -> None:
    db.execute(
        text("""INSERT INTO import_items(org_id,batch_id,position,path,title,size,digest,error,staged,state,admission)
             VALUES (:org,:batch,:position,:path,:title,:size,:digest,:error,:staged,:state,CAST(:admission AS jsonb))"""),
        [{"org": rights.org, "batch": batch, **r} for r in rows],
    )


def direct(
    db: Session, rights: Visibility, data: s.Upload, doc: UUID | None = None
) -> s.Document:
    item = library.enqueue(db, rights, data, doc)
    # Mirror individual uploads in the same private history without changing
    # either their response or their existing version semantics.
    db.execute(
        text("""WITH receipt AS (
        INSERT INTO import_batches(org_id,user_id,request_id,source,branch_id,team_id,folder_id,fingerprint,preview_only)
          SELECT d.org_id,:user,:request,'direct',d.branch_id,d.team_id,d.folder_id,v.sha256,v.preview_only
          FROM documents d JOIN versions v ON (d.org_id,d.id,d.latest)=(v.org_id,v.document_id,v.number)
          WHERE d.org_id=:org AND d.id=:doc RETURNING id
        )
        INSERT INTO import_items(org_id,batch_id,position,path,title,size,digest,state,document_id,version,admission,submission)
          SELECT :org,receipt.id,1,:path,:title,v.size,v.sha256,'sent',v.document_id,v.number,
                 CAST(:bounds AS jsonb),CAST(:bounds AS jsonb)
          FROM receipt,versions v WHERE v.org_id=:org AND v.document_id=:doc AND v.number=:version"""),
        {
            "org": rights.org,
            "user": rights.user,
            "request": uuid4(),
            "doc": item.id,
            "title": item.title,
            "path": item.title + "." + item.latest.format,
            "bounds": manifest.bounds(
                quotas.limits(db, rights.org), item.latest.format, direct=True
            ),
            "version": item.latest.number,
        },
    )
    if item.latest.format in {"dita", "ditamap"}:
        dita_links.register(db, rights.org, item.id, item.latest.number)
    return item


def resolve(db: Session, rights: Visibility, info: BatchInfo, path: str) -> UUID | None:
    parent = info.folder_id
    for name in path.split("/")[:-1]:
        child = db.scalar(
            text("""SELECT id FROM folders WHERE org_id=:org AND archive_root IS NULL
          AND (branch_id,team_id,parent_id) IS NOT DISTINCT FROM (:branch,:team,:parent)
          AND lower(name)=lower(:name)"""),
            {
                "org": rights.org,
                "parent": parent,
                "branch": info.branch_id,
                "team": info.team_id,
                "name": name,
            },
        )
        if not child:
            child = folders.create(
                db,
                rights,
                s.FolderInput(
                    parent_id=parent,
                    branch_id=info.branch_id,
                    team_id=info.team_id,
                    name=name,
                ),
            ).id
        parent = child
    return parent


def copy_title(
    db: Session,
    rights: Visibility,
    info: BatchInfo,
    parent: UUID | None,
    title: str,
    *,
    reserved: set[str] | None = None,
    new_folder: bool = False,
) -> str:
    existing: set[str] = (
        set()
        if new_folder
        else set(
            db.scalars(
                text(
                    """SELECT lower(title) FROM documents d WHERE org_id=:org AND NOT archived AND """
                    + CURRENT
                    + """
                 AND (branch_id,team_id,folder_id) IS NOT DISTINCT FROM (:branch,:team,:parent)
                 AND starts_with(lower(title),lower(:prefix)) LIMIT 1001"""
                ),
                {
                    "org": rights.org,
                    "branch": info.branch_id,
                    "team": info.team_id,
                    "parent": parent,
                    "prefix": title[:88],
                },
            )
        )
    )
    if len(existing) > 1000:
        raise Problem("conflict", 409)
    for n in range(1, 1002):
        suffix = "" if n == 1 else f" ({n})"
        value = title[: 96 - len(suffix)] + suffix
        if value.lower() not in existing and (
            not reserved or value.lower() not in reserved
        ):
            return value
    raise Problem("conflict", 409)


def queue(
    db: Session,
    rights: Visibility,
    info: BatchInfo,
    item: ImportItem,
    decision: Choice,
    raw: originals.Original,
) -> s.Document:
    fmt = uploads.file_type(item.path)
    if isinstance(raw, bytes):
        signatures.validate_signature(fmt, raw[:16], has_null=b"\0" in raw)
    digest = bytes.fromhex(item.sha256)
    if decision.action == "replace":
        if (
            not item.replaceable
            or item.existing_document != decision.expected_document
            or item.existing_version != decision.expected_latest
            or item.existing_document is None
        ):
            raise Problem("import_changed", 409)
        previous = library.document(db, rights, item.existing_document, edit=True)
        if previous.article:
            raise Problem("article_required", 409)
        return library.append_version(
            db, rights, previous, fmt, raw, digest, preview_only=info.preview_only
        )
    if item.collision and decision.action != "copy":
        raise Problem("import_changed", 409)
    parent = resolve(db, rights, info, item.path)
    title = (
        copy_title(db, rights, info, parent, item.title)
        if decision.action == "copy"
        else item.title
    )
    return library.create_document(
        db,
        rights,
        s.Destination(folder_id=parent, team_id=info.team_id, branch_id=info.branch_id),
        title,
        fmt,
        raw,
        digest,
        preview_only=info.preview_only,
    )


WHERE = " WHERE org_id=:org AND batch_id=:batch AND position=:position"


def submit(
    db: Session, rights: Visibility, batch: UUID, position: int, decision: Choice
) -> ImportItem:
    info = import_views.summary(db, rights, batch)
    if info.archive_format and (not info.expanded or decision.content is not None):
        raise Problem("conflict", 409)
    item = import_views.items(db, rights, batch, position)[0]
    params = {"org": rights.org, "batch": batch, "position": position}
    if decision.action == "retry":
        if (
            (item.state == "failed" or item.retryable)
            and item.document_id
            and item.version
        ):
            library.retry(db, rights, item.document_id, expected_latest=item.version)
        elif item.state not in ("pending", "indexing", "review", "ready"):
            raise Problem("not_failed", 409)
    elif item.state not in ("waiting", "staged"):
        # A response can be lost after commit. Never enqueue another version.
        return item
    elif decision.action == "skip":
        db.execute(
            text("UPDATE import_items SET state='skipped',staged=NULL" + WHERE), params
        )
    else:
        limits = quotas.limits(db, rights.org)
        if info.total > limits.batch_files or db.scalar(
            text("""SELECT sum(size)>:maximum FROM import_items
          WHERE org_id=:org AND batch_id=:batch"""),
            {**params, "maximum": limits.batch_mib * quotas.MIB},
        ):
            raise Problem("import_limit", 413)
        content = decision.content
        raw: originals.Original
        if item.upload_id is not None:
            if content is not None:
                raise Problem("conflict", 409)
            raw = uploads.take(db, rights, item)
        elif item.state == "staged":
            if content is not None:
                raise Problem("invalid", 422)
            raw = db.execute(
                text("SELECT staged FROM import_items" + WHERE), params
            ).scalar_one()
            # Release the reservation in this transaction. A quota error rolls
            # the entire operation back, including this change and new folders.
            db.execute(
                text("UPDATE import_items SET staged=NULL,state='waiting'" + WHERE),
                params,
            )
        else:
            if not content:
                raise Problem("invalid_file", 422)
            try:
                raw = base64.b64decode(content, validate=True)
            except ValueError:
                raise Problem("invalid_file", 422) from None
        if isinstance(raw, bytes) and (
            len(raw) != item.size or hashlib.sha256(raw).hexdigest() != item.sha256
        ):
            raise Problem("checksum_mismatch", 422)
        applied = manifest.bounds(
            limits, uploads.file_type(item.path), inline=isinstance(raw, bytes)
        )
        try:
            doc = queue(db, rights, info, item, decision, raw)
        except Problem as exc:
            if exc.code != "invalid_file":
                raise
            db.execute(
                text(
                    "UPDATE import_items SET state='rejected',error='invalid_file',submission=CAST(:bounds AS jsonb)"
                    + WHERE
                ),
                {**params, "bounds": applied},
            )
        else:
            db.execute(
                text(
                    "UPDATE import_items SET document_id=:doc,version=:number,state='sent',submission=CAST(:bounds AS jsonb)"
                    + WHERE
                ),
                {
                    **params,
                    "doc": doc.id,
                    "number": doc.latest.number,
                    "bounds": applied,
                },
            )
            if doc.latest.format in {"dita", "ditamap"}:
                dita_links.register(db, rights.org, doc.id, doc.latest.number)
    return import_views.items(db, rights, batch, position)[0]


def cancel(
    db: Session, rights: Visibility, batch: UUID, *, include_processing: bool = False
) -> BatchDetails:
    import_views.summary(db, rights, batch)
    if include_processing:
        # Fence a claimed job with its lease. The prior publication and
        # review decisions survive. A later manual retry needs live rights.
        db.execute(
            text(
                import_views.VISIBLE_BATCHES
                + """
              UPDATE versions v SET state='failed',lease=NULL,error='import_cancelled'
              FROM items i WHERE (i.org_id,i.document_id,i.version)=(v.org_id,v.document_id,v.number)
                AND i.state IN ('pending','indexing') AND v.state IN ('pending','indexing')
                AND v.author=:user"""
            ),
            {**rights.filter(db, s.Scope()), "batch": batch},
        )
    db.execute(
        text("""UPDATE import_items SET state='skipped',staged=NULL WHERE
         org_id=:org AND batch_id=:batch AND state IN ('waiting','staged')"""),
        {"org": rights.org, "batch": batch},
    )
    return import_views.details(db, rights, batch)


def forget(db: Session, rights: Visibility, batch: UUID) -> None:
    import_views.summary(db, rights, batch)
    db.execute(
        text(
            "DELETE FROM import_batches WHERE org_id=:org AND id=:batch AND user_id=:user"
        ),
        {"org": rights.org, "batch": batch, "user": rights.user},
    )
