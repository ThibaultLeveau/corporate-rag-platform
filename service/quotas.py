"""Storage reservations run under the same organization lock as version creation."""

from uuid import UUID

from pydantic import Field
from sqlalchemy import text
from sqlalchemy.orm import Session

from service.errors import Problem
from service.schemas import Payload

MIB = 1024**2


class BatchLimits(Payload):
    file_mib: int = Field(default=8, ge=1, le=64, strict=True)
    batch_mib: int = Field(default=256, ge=1, le=1024, strict=True)
    batch_files: int = Field(default=250, ge=1, le=500, strict=True)


class ImportLimits(BatchLimits):
    storage_mib: int = Field(default=5120, ge=1, le=1048576, strict=True)


class Storage(Payload):
    limits: ImportLimits
    used_bytes: int
    staged_bytes: int


def limits(db: Session, org: UUID) -> ImportLimits:
    return ImportLimits.model_validate(
        db.scalar(
            text("SELECT import_limits FROM organizations WHERE id=:org"), {"org": org}
        )
    )


def usage(db: Session, org: UUID) -> Storage:
    sizes = db.execute(
        text("""SELECT
         (SELECT coalesce(sum(size),0) FROM versions WHERE org_id=:org) +
         (SELECT coalesce(sum(octet_length(markdown)),0) FROM article_drafts WHERE org_id=:org) +
         (SELECT coalesce(sum(size+coalesce(octet_length(preview),0)),0) FROM article_attachments WHERE org_id=:org) +
         (SELECT coalesce(sum(octet_length(body)),0) FROM article_comments WHERE org_id=:org) +
         (SELECT coalesce(sum(octet_length(content)),0) FROM draft_images WHERE org_id=:org),
         (SELECT coalesce(sum(size),0) FROM import_items WHERE org_id=:org AND state='staged') +
         (SELECT coalesce(sum(i.size),0) FROM upload_sessions u JOIN import_items i
           ON (i.org_id,i.batch_id,i.position)=(u.org_id,u.batch_id,u.position) WHERE u.org_id=:org)"""),
        {"org": org},
    ).one()
    return Storage(
        limits=limits(db, org), used_bytes=sizes[0] + sizes[1], staged_bytes=sizes[1]
    )


def configure(db: Session, org: UUID, data: ImportLimits) -> Storage:
    db.execute(
        text(
            "UPDATE organizations SET import_limits=CAST(:data AS jsonb) WHERE id=:org"
        ),
        {"org": org, "data": data.model_dump_json()},
    )
    return usage(db, org)


def reserve(
    db: Session,
    org: UUID,
    sizes: list[int],
    *,
    transfer: UUID | None = None,
    extra: int = 0,
) -> None:
    if sizes or extra:
        policy = usage(db, org)
        if sizes and max(sizes) > policy.limits.file_mib * MIB:
            raise Problem("file_limit", 413)
        credit = 0
        if transfer is not None:
            # Release follows the version insert under the same org lock.
            credit = db.execute(
                text("""SELECT i.size FROM upload_sessions u
                JOIN import_items i USING(org_id,batch_id,position)
                WHERE u.storage=:key AND u.org_id=:org AND u.verified AND i.state='waiting'"""),
                {"org": org, "key": transfer},
            ).scalar_one()
        if (
            sum(sizes) + extra + policy.used_bytes - credit
            > policy.limits.storage_mib * MIB
        ):
            raise Problem("storage_limit", 409)
