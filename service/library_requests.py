"""Keep folder and personal check replays inside the live access policy."""

import hashlib
from typing import Literal
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.orm import Session

from service import folders, probes
from service import schemas as s
from service.errors import Problem
from service.visibility import Visibility

type Operation = Literal["folder", "check", "run"]


def fingerprint(data: s.CheckInput | s.FolderInput | UUID) -> bytes:
    # Input models normalize UUIDs, document selections and the recursive alias.
    value = str(data) if isinstance(data, UUID) else data.model_dump_json()
    return hashlib.sha256(value.encode()).digest()


def prior(
    db: Session, rights: Visibility, operation: Operation, key: UUID
) -> tuple[UUID, bytes] | None:
    row = db.execute(
        text("""SELECT coalesce(folder_id,check_id) AS target,fingerprint
        FROM library_requests WHERE org_id=:org AND user_id=:user
          AND operation=:op AND request_id=:key"""),
        {"org": rights.org, "user": rights.user, "op": operation, "key": key},
    ).one_or_none()
    if row is None:
        return None
    if row.target is None:
        raise Problem()
    return row.target, row.fingerprint


def remember(
    db: Session,
    rights: Visibility,
    operation: Operation,
    key: UUID,
    target: UUID,
    digest: bytes,
) -> None:
    db.execute(
        text("""INSERT INTO library_requests(org_id,user_id,operation,request_id,folder_id,check_id,fingerprint)
        VALUES(:org,:user,:op,:key,:folder,:check,:digest)"""),
        {
            "org": rights.org,
            "user": rights.user,
            "op": operation,
            "key": key,
            "folder": target if operation == "folder" else None,
            "check": target if operation != "folder" else None,
            "digest": digest,
        },
    )


def create_folder(
    db: Session, rights: Visibility, data: s.FolderInput, key: UUID | None
) -> s.Folder:
    if key is not None and (saved := prior(db, rights, "folder", key)):
        ident, previous = saved
        folder = folders.folder(db, rights, ident, read_only=True)
        if not folder.editable:
            raise Problem()
        if previous != fingerprint(data):
            raise Problem("conflict", 409)
        return folder
    created = folders.create(db, rights, data)
    if key is not None:
        remember(db, rights, "folder", key, created.id, fingerprint(data))
    return created


def check(
    db: Session, rights: Visibility, data: s.CheckInput | UUID, key: UUID | None
) -> s.SearchCheck:
    operation: Operation = "run" if isinstance(data, UUID) else "check"
    if key is not None and (saved := prior(db, rights, operation, key)):
        ident, previous = saved
        # Re-evaluate the entire selection even for conflicting payloads.
        result = probes.get(db, rights, ident)
        if previous != fingerprint(data):
            raise Problem("conflict", 409)
        return result
    result = (
        probes.rerun(db, rights, data)
        if isinstance(data, UUID)
        else probes.create(db, rights, data)
    )
    if key is not None:
        remember(db, rights, operation, key, result.id, fingerprint(data))
    return result
