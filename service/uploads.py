"""One opaque, resumable private file per authorized manifest entry."""

import hashlib
import os
import stat
from datetime import datetime
from pathlib import Path
from typing import TypeGuard
from uuid import UUID

from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.orm import Session

from service import (
    import_views,
    library,
    manifest,
    originals,
    quotas,
    seven_zip,
    signatures,
)
from service.blocks import FileType
from service.errors import Problem
from service.formats import refusal
from service.visibility import Visibility

PART_SIZE = quotas.MIB


class UploadStatus(BaseModel):
    id: UUID
    position: int
    expires_at: datetime
    size: int
    part_size: int = PART_SIZE
    received: list[int]
    missing: list[int]
    received_bytes: int
    verified: bool


class Slot(BaseModel):
    batch_id: UUID
    id: UUID
    position: int
    expires_at: datetime
    size: int
    path: str
    storage: UUID
    archive_format: str | None
    expanded: bool
    digest: bytes
    verified: bool

    @property
    def file(self) -> Path:
        return library.FILES / str(self.storage)

    def extent(self, number: int) -> int:
        return min(PART_SIZE, self.size - (number - 1) * PART_SIZE)


def supported(extension: str) -> TypeGuard[FileType]:
    return extension in manifest.FORMATS


def file_type(path: str) -> FileType:
    extension = path.rpartition(".")[2].lower()
    if not supported(extension):
        raise Problem(refusal(extension), 422)
    return extension


def load(db: Session, rights: Visibility, ident: UUID) -> Slot:
    params = {"org": rights.org, "actor": rights.user, "id": ident}
    batch = db.scalar(
        text("""SELECT b.id FROM upload_sessions u JOIN import_batches b
               ON (b.org_id,b.id)=(u.org_id,u.batch_id)
               WHERE u.org_id=:org AND u.id=:id AND b.user_id=:actor"""),
        params,
    )
    if not batch:
        raise Problem()
    # Serialize with retention and recheck current audience and folder access.
    import_views.summary(db, rights, batch)
    row = (
        db.execute(
            text("""SELECT u.id,u.batch_id,u.position,u.storage,u.verified,i.size,i.path,i.digest,b.archive_format,b.expanded,
        b.created+interval '24 hours' AS expires_at
        FROM upload_sessions u JOIN import_items i USING(org_id,batch_id,position)
        JOIN import_batches b ON (b.org_id,b.id)=(i.org_id,i.batch_id)
        WHERE u.org_id=:org AND u.id=:id AND b.user_id=:actor AND i.state='waiting'
        AND b.created>=clock_timestamp()-interval '24 hours'"""),
            params,
        )
        .mappings()
        .one_or_none()
    )
    if not row:
        raise Problem()
    return Slot.model_validate(row)


def status(db: Session, rights: Visibility, slot: Slot) -> UploadStatus:
    parts = list(
        db.scalars(
            text("""SELECT part FROM upload_parts
             WHERE org_id=:org AND upload_id=:id ORDER BY part"""),
            {"org": rights.org, "id": slot.id},
        )
    )
    count = (slot.size + PART_SIZE - 1) // PART_SIZE
    return UploadStatus(
        id=slot.id,
        position=slot.position,
        size=slot.size,
        expires_at=slot.expires_at,
        verified=slot.verified,
        received=parts,
        missing=sorted(set(range(1, count + 1)).difference(parts)),
        received_bytes=sum(slot.extent(part) for part in parts),
    )


def start(db: Session, rights: Visibility, batch: UUID, position: int) -> UploadStatus:
    info = import_views.summary(db, rights, batch)
    item = import_views.items(db, rights, batch, position)[0]
    if item.upload_id:
        return status(db, rights, load(db, rights, item.upload_id))
    if item.state != "waiting" or info.source != "files" or info.expanded:
        raise Problem("conflict", 409)
    quotas.reserve(db, rights.org, [item.size])
    ident = db.execute(
        text("""INSERT INTO upload_sessions(org_id,batch_id,position)
              VALUES (:org,:batch,:position) RETURNING id"""),
        {"org": rights.org, "batch": batch, "position": position},
    ).scalar_one()
    return status(db, rights, load(db, rights, ident))


def write(slot: Slot, number: int, content: bytes) -> None:
    # A previous interrupted transaction may have written unconfirmed bytes.
    # Overwrite only this exact extent, then persist before recording receipt.
    flags = os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_NONBLOCK
    try:
        with os.fdopen(os.open(slot.file, flags, 0o600), "r+b") as output:
            info = os.fstat(output.fileno())
            if (
                not stat.S_ISREG(info.st_mode)
                or info.st_nlink != 1
                or info.st_size > slot.size
            ):
                raise Problem("integrity_failed", 503)
            output.seek((number - 1) * PART_SIZE)
            output.write(content)
            output.flush()
            os.fsync(output.fileno())
        originals.sync_directory(slot.file.parent)
    except OSError:
        raise Problem("unavailable", 503) from None


def receive(
    db: Session,
    rights: Visibility,
    ident: UUID,
    number: int,
    content: bytes,
    checksum: str,
) -> UploadStatus:
    slot = load(db, rights, ident)
    if len(content) != slot.extent(number) or not content:
        raise Problem("invalid", 422)
    digest = hashlib.sha256(content).digest()
    if digest.hex() != checksum:
        raise Problem("checksum_mismatch", 422)
    params = {
        "org": rights.org,
        "id": ident,
        "part": number,
        "size": len(content),
        "digest": digest,
    }
    prior = db.scalar(
        text("""SELECT digest FROM upload_parts WHERE org_id=:org
                         AND upload_id=:id AND part=:part"""),
        params,
    )
    if prior is not None:
        if prior != digest:
            raise Problem("conflict", 409)
    else:
        if slot.verified:
            raise Problem("conflict", 409)
        write(slot, number, content)
        db.execute(
            text("""INSERT INTO upload_parts(org_id,upload_id,part,size,digest)
                      VALUES (:org,:id,:part,:size,:digest)"""),
            params,
        )
    return status(db, rights, slot)


def verify(slot: Slot) -> None:
    digest = hashlib.sha256()
    has_null = False
    header = b""
    try:
        flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
        with os.fdopen(os.open(slot.file, flags), "rb") as source:
            info = os.fstat(source.fileno())
            if not stat.S_ISREG(info.st_mode) or info.st_size != slot.size:
                raise Problem("integrity_failed", 503)
            while chunk := source.read(PART_SIZE):
                header = header or chunk[:16]
                digest.update(chunk)
                has_null = has_null or b"\x00" in chunk
    except OSError:
        raise Problem("unavailable", 503) from None
    if digest.digest() != slot.digest:
        raise Problem("checksum_mismatch", 422)
    if slot.archive_format and not slot.expanded:
        if (
            (slot.archive_format == "7z" and not header.startswith(seven_zip.SIGNATURE))
            or (slot.archive_format == "zip" and not header.startswith(b"PK\x03\x04"))
            or (
                slot.archive_format in ("gz", "tar.gz", "tgz")
                and not header.startswith(b"\x1f\x8b\x08")
            )
        ):
            raise Problem("invalid_file", 422)
        return
    signatures.validate_signature(file_type(slot.path), header, has_null=has_null)


def complete(db: Session, rights: Visibility, ident: UUID) -> UploadStatus | None:
    slot = load(db, rights, ident)
    receipt = status(db, rights, slot)
    if receipt.missing:
        raise Problem("upload_incomplete", 409)
    try:
        verify(slot)
    except Problem as exc:
        if exc.code != "invalid_file":
            raise
        # The whole-file hash matches the manifest. Reattaching cannot fix
        # this signature, so close just this entry and commit its cleanup.
        db.execute(
            text("""UPDATE import_items i SET state='rejected',error='invalid_file'
                 FROM upload_sessions u WHERE u.org_id=:org AND u.id=:id
                 AND (i.org_id,i.batch_id,i.position)=(u.org_id,u.batch_id,u.position)"""),
            {"org": rights.org, "id": ident},
        )
        return None
    db.execute(
        text("UPDATE upload_sessions SET verified=true WHERE org_id=:org AND id=:id"),
        {"org": rights.org, "id": ident},
    )
    receipt.verified = True
    return receipt


def abandon(db: Session, rights: Visibility, ident: UUID) -> None:
    if load(db, rights, ident).expanded:
        # Only the archive has a resumable external source. Removing extracted
        # bytes would leave a waiting row that can never be reattached.
        raise Problem("conflict", 409)
    db.execute(
        text("DELETE FROM upload_sessions WHERE org_id=:org AND id=:id"),
        {"org": rights.org, "id": ident},
    )


def sealed(
    db: Session, rights: Visibility, item: manifest.ImportItem
) -> originals.Stored:
    if not item.upload_id:
        raise Problem("upload_incomplete", 409)
    slot = load(db, rights, item.upload_id)
    if not slot.verified:
        raise Problem("upload_incomplete", 409)
    return originals.Stored(slot.file, slot.size, slot.digest)


def take(
    db: Session, rights: Visibility, item: manifest.ImportItem
) -> originals.Stored:
    raw = sealed(db, rights, item)
    raw.check()
    # The waiting-to-sent transition releases the reservation only after
    # the version has taken ownership. Failure rolls back both operations.
    return raw
