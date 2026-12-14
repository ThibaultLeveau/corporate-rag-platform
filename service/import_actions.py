"""Recover live import results without issuing delayed mutations twice."""

import hashlib
from dataclasses import dataclass
from typing import Literal
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.orm import Session

from service import archive_transfers, import_views, imports, manifest, uploads
from service.errors import Problem
from service.visibility import Visibility

type Operation = Literal["open", "seal", "expand", "submit", "cancel"]


@dataclass(frozen=True)
class Receipt:
    batch: UUID
    position: int | None
    upload: UUID | None
    fingerprint: bytes

    def check(self, digest: bytes) -> None:
        if digest != self.fingerprint:
            raise Problem("conflict", 409)


def prior(
    db: Session, rights: Visibility, op: Operation, key: UUID | None
) -> Receipt | None:
    if key is None:
        return None
    row = db.execute(
        text("""SELECT batch_id,position,upload_id,fingerprint FROM import_actions
        WHERE org_id=:org AND user_id=:user AND operation=:op AND request_id=:key"""),
        {"org": rights.org, "user": rights.user, "op": op, "key": key},
    ).one_or_none()
    if row is None:
        return None
    if row.batch_id is None:
        raise Problem()
    return Receipt(row.batch_id, row.position, row.upload_id, row.fingerprint)


def remember(
    db: Session, rights: Visibility, op: Operation, key: UUID | None, receipt: Receipt
) -> None:
    if key is not None:
        db.execute(
            text("""INSERT INTO import_actions
           (org_id,user_id,operation,request_id,batch_id,position,upload_id,fingerprint)
           VALUES (:org,:user,:op,:key,:batch,:position,:upload,:digest)"""),
            {
                "org": rights.org,
                "user": rights.user,
                "op": op,
                "key": key,
                "batch": receipt.batch,
                "position": receipt.position,
                "upload": receipt.upload,
                "digest": receipt.fingerprint,
            },
        )


def start(
    db: Session, rights: Visibility, batch: UUID, position: int, key: UUID | None
) -> uploads.UploadStatus:
    digest = hashlib.sha256(f"{batch}/{position}".encode()).digest()
    if saved := prior(db, rights, "open", key):
        if saved.upload is None:
            raise Problem()
        slot = uploads.load(db, rights, saved.upload)
        saved.check(digest)
        return uploads.status(db, rights, slot)
    result = uploads.start(db, rights, batch, position)
    remember(db, rights, "open", key, Receipt(batch, position, result.id, digest))
    return result


def complete(
    db: Session, rights: Visibility, upload: UUID, key: UUID | None
) -> uploads.UploadStatus | None:
    digest = hashlib.sha256(upload.bytes).digest()
    if saved := prior(db, rights, "seal", key):
        if saved.upload is None:
            raise Problem()
        slot = uploads.load(db, rights, saved.upload)
        saved.check(digest)
        # A receipt is not a substitute for checking the private file again.
        uploads.verify(slot)
        return uploads.status(db, rights, slot)
    result = uploads.complete(db, rights, upload)
    if result is not None and key is not None:
        slot = uploads.load(db, rights, upload)
        remember(
            db,
            rights,
            "seal",
            key,
            Receipt(slot.batch_id, slot.position, upload, digest),
        )
    return result


def submit(
    db: Session,
    rights: Visibility,
    batch: UUID,
    position: int,
    data: manifest.Choice,
    key: UUID | None,
) -> manifest.ImportItem:
    if key is None:
        return imports.submit(db, rights, batch, position, data)
    digest = hashlib.sha256(f"{batch}/{position}/".encode())
    digest.update(data.model_dump_json().encode())
    if saved := prior(db, rights, "submit", key):
        if saved.position is None:
            raise Problem()
        import_views.summary(db, rights, saved.batch)
        item = import_views.items(db, rights, saved.batch, saved.position)[0]
        saved.check(digest.digest())
        return item
    result = imports.submit(db, rights, batch, position, data)
    remember(db, rights, "submit", key, Receipt(batch, position, None, digest.digest()))
    return result


def expand(
    db: Session, rights: Visibility, batch: UUID, key: UUID | None
) -> manifest.BatchDetails:
    digest = hashlib.sha256(batch.bytes).digest()
    if saved := prior(db, rights, "expand", key):
        result = import_views.details(db, rights, saved.batch)
        saved.check(digest)
        return result
    result = archive_transfers.expand(db, rights, batch)
    remember(db, rights, "expand", key, Receipt(batch, None, None, digest))
    return result


def cancel(
    db: Session,
    rights: Visibility,
    batch: UUID,
    key: UUID | None,
    *,
    include_processing: bool,
) -> manifest.BatchDetails:
    digest = hashlib.sha256(batch.bytes + bytes([include_processing])).digest()
    if saved := prior(db, rights, "cancel", key):
        result = import_views.details(db, rights, saved.batch)
        saved.check(digest)
        return result
    result = imports.cancel(db, rights, batch, include_processing=include_processing)
    remember(db, rights, "cancel", key, Receipt(batch, None, None, digest))
    return result
