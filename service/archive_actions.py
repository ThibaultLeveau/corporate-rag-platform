"""Recover archive decisions, and remove only a complete, confirmed archive."""

from typing import Literal
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.orm import Session

from service import filing, move_receipts
from service import schemas as s
from service.errors import Problem
from service.visibility import CURRENT, Visibility

type Operation = Literal["archive", "purge"]


def prior(
    db: Session,
    rights: Visibility,
    operation: Operation,
    key: UUID,
    request: s.ResourceBatch,
) -> bool:
    row = db.execute(
        text("""SELECT audiences,fingerprint FROM archive_actions
         WHERE org_id=:org AND user_id=:user AND operation=:op AND request_id=:key"""),
        {"org": rights.org, "user": rights.user, "op": operation, "key": key},
    ).one_or_none()
    if not row:
        return False
    # A purge leaves no target through which to check access. Retain only the
    # original audiences and a digest, never the path, token or impact.
    for scope in move_receipts.SCOPES.validate_python(row.audiences):
        rights.filter(db, scope)
        if not rights.can_edit(scope):
            raise Problem()
    if move_receipts.digest(request.model_dump_json()) != row.fingerprint:
        raise Problem("conflict", 409)
    return True


def remember(
    db: Session,
    rights: Visibility,
    operation: Operation,
    key: UUID,
    request: s.ResourceBatch,
    batch: filing.Batch,
) -> None:
    scopes = {
        (entry.branch_id, entry.team_id) for entry in [*batch.nodes, *batch.files]
    }
    audiences = [s.Scope(branch_id=b, team_id=t) for b, t in scopes]
    db.execute(
        text("""INSERT INTO archive_actions(org_id,user_id,operation,request_id,fingerprint,audiences)
        VALUES(:org,:user,:op,:key,:digest,CAST(:audiences AS jsonb))"""),
        {
            "org": rights.org,
            "user": rights.user,
            "op": operation,
            "key": key,
            "digest": move_receipts.digest(request.model_dump_json()),
            "audiences": move_receipts.SCOPES.dump_json(audiences).decode(),
        },
    )


def change(
    db: Session, rights: Visibility, data: s.ArchiveChange, key: UUID | None
) -> None:
    if key and prior(db, rights, "archive", key, data):
        # A later opposite decision must never be undone by this replay.
        filing.collect(db, rights, data, archived=data.archived)
        return
    batch = filing.archive(db, rights, data)
    if key:
        remember(db, rights, "archive", key, data, batch)


def plan(
    db: Session,
    rights: Visibility,
    source: s.ResourceBatch,
    confirmation: str | None = None,
) -> tuple[filing.Batch, s.PurgeImpact]:
    batch = filing.collect(db, rights, source, archived=True)
    filing.ensure_idle(db, rights, batch)
    params = batch.params(rights)
    # A new article without a document can detach safely. An existing article's
    # unpublished edits and transfers in progress must not cascade away.
    if db.scalar(
        text("""SELECT EXISTS(SELECT FROM article_drafts WHERE org_id=:org
                         AND document_id=ANY(CAST(:docs AS uuid[])))
                   OR EXISTS(SELECT FROM import_batches b JOIN import_items i
                     ON (i.org_id,i.batch_id)=(b.org_id,b.id)
                     WHERE b.org_id=:org AND b.folder_id=ANY(CAST(:folders AS uuid[]))
                       AND i.state IN ('waiting','staged'))"""),
        params,
    ):
        raise Problem("archive_protected", 409)
    folders = db.execute(
        text("""SELECT id,move_revision FROM folders
      WHERE org_id=:org AND id=ANY(CAST(:folders AS uuid[])) ORDER BY id FOR SHARE"""),
        params,
    ).all()
    documents = db.execute(
        text("""SELECT id,latest,archived_version,updated,policy_revision FROM documents
      WHERE org_id=:org AND id=ANY(CAST(:docs AS uuid[])) ORDER BY id FOR SHARE"""),
        params,
    ).all()
    # Share the move proof lifecycle and grant invalidation triggers. Use a
    # distinct domain so a move preview can never authorize destruction.
    signature = move_receipts.digest(
        "purge:" + repr((rights.org, rights.user, source, batch, folders, documents))
    )
    proof, expires = move_receipts.authorize(db, rights, signature, confirmation)
    return batch, s.PurgeImpact(
        documents=len(documents),
        folders=len(folders),
        confirmation=proof,
        expires=expires,
    )


def purge(db: Session, rights: Visibility, data: s.ConfirmPurge, key: UUID) -> None:
    if prior(db, rights, "purge", key, data):
        return
    source = s.ResourceBatch(folder_id=data.folder_id, document_ids=data.document_ids)
    batch, _ = plan(db, rights, source, data.confirmation)
    params = batch.params(rights)
    removed = db.scalars(
        text(
            """DELETE FROM documents d WHERE d.org_id=:org AND d.archived
          AND d.id=ANY(CAST(:docs AS uuid[])) AND """
            + CURRENT
            + " RETURNING id"
        ),
        params,
    ).all()
    if len(removed) != len(batch.files):
        raise Problem()
    if batch.nodes:
        deleted = db.scalars(
            text("""DELETE FROM folders WHERE org_id=:org AND NOT root AND archive_root=:root
             AND id=ANY(CAST(:folders AS uuid[])) RETURNING id"""),
            {**params, "root": data.folder_id},
        ).all()
        if len(deleted) != len(batch.nodes):
            raise Problem()
    remember(db, rights, "purge", key, data, batch)
