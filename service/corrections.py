"""Private OCR revisions, confined to contributors in the original audience."""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.orm import Session

from service import diagnostics, identity, library, originals, review
from service import schemas as s
from service.blocks import WORD_IMAGES, Region
from service.db import engine
from service.errors import Problem
from service.visibility import Visibility, visibility


class Correction(BaseModel):
    revision: int
    position: int
    page: int
    location: Region
    before: str
    after: str
    reason: s.CorrectionReason | None
    author_id: UUID
    author_name: str
    created: datetime


class CorrectionPage(BaseModel):
    logical_parts: bool = Field(
        default_factory=bool,
        exclude_if=lambda v: not v,
        description="Page numbers represent logical text or illustration parts in a reflowable document.",
    )
    excluded_pages: s.ExcludedPages = Field(
        default_factory=list, exclude_if=lambda value: not value
    )
    total: int
    items: list[Correction]


# A transfer can keep the same published version. Its rejected readings and
# contributors' names must not accompany the publication into the new scope.
ELIGIBLE = """
    FROM ocr_corrections c
    JOIN documents d ON (d.org_id,d.id,d.audience)=(c.org_id,c.document_id,c.audience)
    JOIN versions v ON (v.org_id,v.document_id,v.number,v.sha256)=
        (c.org_id,c.document_id,c.version,c.digest)
    WHERE c.org_id=:org AND c.document_id=:doc AND c.version=:version
    AND (v.state='ready' OR (d.latest=v.number AND v.state='review'))
"""


def authorize(
    db: Session, rights: Visibility, doc: UUID, version: int
) -> diagnostics.Diagnostic:
    info = diagnostics.diagnose(db, rights, doc, version)
    if info.state != "ready" and not (
        info.number == info.latest and info.state == "review"
    ):
        raise Problem()
    return info


def history(
    db: Session,
    rights: Visibility,
    doc: UUID,
    version: int,
    position: int | None,
    offset: int,
    limit: int,
) -> CorrectionPage:
    authorize(db, rights, doc, version)
    row = db.execute(
        text(
            """WITH matching AS (
        SELECT c.revision,c.position,c.page,c.location,c.previous_text AS before,
            c.revised_text AS after,c.reason,c.author_id,c.author_name,c.created
        """
            + ELIGIBLE
            + """
        AND (CAST(:position AS integer) IS NULL OR c.position=:position)
        ), selected AS (SELECT * FROM matching ORDER BY revision DESC LIMIT :limit OFFSET :offset)
        SELECT (SELECT count(*) FROM matching) AS total,
            coalesce((SELECT jsonb_agg(selected ORDER BY revision DESC) FROM selected),'[]') AS items"""
        ),
        {
            "org": rights.org,
            "doc": doc,
            "version": version,
            "position": position,
            "offset": offset,
            "limit": limit,
        },
    ).one()
    result = CorrectionPage(total=row.total, items=row.items)
    info = authorize(db, rights, doc, version)
    result.logical_parts = info.format in WORD_IMAGES
    result.excluded_pages = info.excluded_pages
    return result


def region(
    db: Session,
    actor: identity.Actor,
    org: UUID,
    doc: UUID,
    version: int,
    revision: int,
) -> tuple[bytes, list[int]]:
    params = {"org": org, "doc": doc, "version": version, "revision": revision}
    authorize(db, visibility(db, org, actor, lock=True), doc, version)
    row = db.execute(
        text(
            """SELECT c.location,c.page,v.storage,v.size,v.sha256,v.format,
        v.disk_original,v.pending,v.state """
            + ELIGIBLE
            + " AND c.revision=:revision"
        ),
        params,
    ).one_or_none()
    if not row:
        raise Problem()
    # Do not keep the organization lock or a connection while rendering.
    db.close()
    data: originals.Original
    if row.disk_original or row.state == "ready":
        data = originals.Stored(library.FILES / str(row.storage), row.size, row.sha256)
    elif row.pending is not None:
        data = bytes(row.pending)
        originals.verify(data, row.size, row.sha256)
    else:
        raise Problem()
    png = review.render(row.format, data, row.page, Region.model_validate(row.location))
    with Session(engine) as check, check.begin():
        info = authorize(check, visibility(check, org, actor, lock=True), doc, version)
        if not check.scalar(
            text("SELECT 1 " + ELIGIBLE + " AND c.revision=:revision"), params
        ):
            raise Problem()
        return png, info.excluded_pages
