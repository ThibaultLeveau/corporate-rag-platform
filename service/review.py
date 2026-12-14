"""Human review is limited to the latest unpublished edition of an editable document."""

import subprocess
import sys
from pathlib import Path
from uuid import UUID

from pydantic import TypeAdapter
from sqlalchemy import text
from sqlalchemy.orm import Session

from service import article_assets, diagnostics, identity, library, originals, uploads
from service import schemas as s
from service.blocks import OFFICE_IMAGES, CaptureSettings, Cell, Chunk, Region
from service.db import engine
from service.errors import Problem
from service.segments import MAX_CHARS, clean
from service.visibility import Visibility, visibility

CHUNKS = TypeAdapter(list[Chunk])


def settings(db: Session, org: UUID) -> CaptureSettings:
    return CaptureSettings.model_validate(
        db.scalar(
            text("SELECT capture_settings FROM organizations WHERE id=:org"),
            {"org": org},
        )
    )


def configure(db: Session, org: UUID, value: CaptureSettings) -> CaptureSettings:
    if db.scalar(
        text(
            "SELECT 1 FROM versions WHERE org_id=:org AND state IN ('pending','indexing') LIMIT 1"
        ),
        {"org": org},
    ):
        raise Problem("index_busy", 409)
    db.execute(
        text(
            "UPDATE organizations SET capture_settings=CAST(:data AS jsonb) WHERE id=:org"
        ),
        {"org": org, "data": value.model_dump_json()},
    )
    return value


def requires_review(policy: CaptureSettings, chunks: list[Chunk]) -> bool:
    # A usable message body does not establish that the contributor has
    # accepted the loss of an enclosure. Apply this to article previews too.
    if any(c.location and c.location.mail and c.location.mail.skipped for c in chunks):
        return True
    if policy.validation == "all":
        return True
    return any(
        isinstance(c.location, Region)
        and c.location.confidence is not None
        and (
            policy.validation == "scans"
            or c.location.confidence < policy.threshold
            or c.location.adjustment is not None
            or bool(c.uncertain_values)
        )
        for c in chunks
    )


def summary(chunks: list[Chunk]) -> dict[str, int]:
    ocr = [
        where
        for c in chunks
        if (where := c.region) is not None and where.confidence is not None
    ]
    return {
        "ocr_count": len(ocr),
        "corrected_count": sum(region.corrected for region in ocr),
    }


def draft(
    db: Session, rights: Visibility, doc: UUID, number: int
) -> tuple[int, list[Chunk], list[int]]:
    current = library.document(db, rights, doc, edit=True)
    if current.latest.state != "review" or current.latest.number != number:
        raise Problem()
    row = db.execute(
        text("""SELECT revision,working_copy FROM versions
       WHERE org_id=:org AND document_id=:doc AND number=:number AND state='review'"""),
        {"org": rights.org, "doc": doc, "number": number},
    ).one()
    return (
        row.revision,
        CHUNKS.validate_python(row.working_copy, strict=True),
        current.latest.excluded_pages,
    )


def active_recognition(db: Session, org: UUID, doc: UUID, number: int) -> UUID | None:
    identifier = db.scalar(
        text("""SELECT id FROM ocr_runs WHERE org_id=:org AND document_id=:doc
        AND version=:number AND state='ready' AND expires_at>clock_timestamp()"""),
        {"org": org, "doc": doc, "number": number},
    )
    return identifier if isinstance(identifier, UUID) else None


def physical_count(db: Session, org: UUID, doc: UUID, number: int) -> int | None:
    total = db.scalar(
        text("""SELECT max(total) FROM extraction_pages
        WHERE org_id=:org AND document_id=:doc AND version=:number HAVING count(*)=min(total) AND min(total)=max(total)"""),
        {"org": org, "doc": doc, "number": number},
    )
    return total if isinstance(total, int) else None


def image_pages(db: Session, org: UUID, doc: UUID, number: int) -> list[int] | None:
    # Office text and tables never go through OCR. A blank graphics layer
    # cannot be used to replace them or stand in for an original page.
    pages = db.scalar(
        text("""SELECT ARRAY(SELECT p.number FROM extraction_pages p
        WHERE (p.org_id,p.document_id,p.version)=(v.org_id,v.document_id,v.number) AND
            (p.scanned OR p.status='disabled') ORDER BY p.number)
        FROM versions v WHERE v.org_id=:org AND v.document_id=:doc AND v.number=:number
        AND v.format=ANY(CAST(:formats AS text[]))"""),
        {"org": org, "doc": doc, "number": number, "formats": list(OFFICE_IMAGES)},
    )
    return [int(n) for n in pages] if pages is not None else None


def inspect(
    db: Session, rights: Visibility, doc: UUID, number: int, offset: int, limit: int
) -> s.ReviewPage:
    revision, chunks, excluded = draft(db, rights, doc, number)
    warnings = dict(
        db.execute(
            text("""SELECT number,layer_warning FROM extraction_pages
            WHERE org_id=:org AND document_id=:doc AND version=:version AND layer_warning IS NOT NULL"""),
            {"org": rights.org, "doc": doc, "version": number},
        )
        .tuples()
        .all()
    )
    priorities = [
        s.ReviewFocus(page=item.page, position=position, reason=warnings[item.page])
        for position, item in enumerate(chunks, 1)
        if item.page in warnings
        and item.page is not None
        and isinstance(item.location, Region)
        and item.location.confidence is not None
    ]
    return s.ReviewPage(
        recovery=diagnostics.recovery(db, rights.org, doc, number)
        if not chunks
        else None,
        physical_pages=physical_count(db, rights.org, doc, number),
        image_pages=image_pages(db, rights.org, doc, number),
        recognition_id=active_recognition(db, rights.org, doc, number),
        excluded_pages=excluded,
        has_corrections=diagnostics.diagnose(db, rights, doc, number).has_corrections,
        priorities=priorities,
        value_alerts=sorted(
            (
                s.ValueAlert(
                    page=item.page,
                    position=position,
                    confidence=min(value.confidence for value in item.uncertain_values),
                )
                for position, item in enumerate(chunks, 1)
                if item.page and item.uncertain_values
            ),
            key=lambda alert: (alert.confidence, alert.position),
        ),
        revision=revision,
        total=len(chunks),
        items=[
            s.ReviewPassage(position=i, chunk=c.model_copy(update={"fragment": None}))
            for i, c in enumerate(chunks[offset : offset + limit], offset + 1)
        ],
    )


def decide(
    db: Session, rights: Visibility, doc: UUID, number: int, action: s.ReviewAction
) -> s.Document:
    revision, chunks, excluded = draft(db, rights, doc, number)
    if action.revision != revision or active_recognition(db, rights.org, doc, number):
        raise Problem("review_conflict", 409)
    state = "review"
    reviewer = None
    error = None
    change: dict[str, object] | None = None
    if action.action == "correct" and action.position and action.body:
        if action.position > len(chunks):
            raise Problem()
        old = chunks[action.position - 1]
        if (
            not old.page
            or not isinstance(old.location, Region)
            or old.location.confidence is None
        ):
            raise Problem("invalid", 422)
        revised = old.location.model_copy(update={"corrected": True})
        try:
            body = clean(action.body).strip()
            chunks[action.position - 1] = Chunk(
                page=old.page, section=old.section, location=revised, body=body
            )
        except ValueError:
            raise Problem("invalid", 422) from None
        if sum(len(c.body) for c in chunks) > MAX_CHARS:
            raise Problem("parser_limit", 422)
        if body == old.body:
            raise Problem("invalid", 422)
        change = {
            "org": rights.org,
            "doc": doc,
            "number": number,
            "author": rights.user,
            "position": action.position,
            "page": old.page,
            "location": old.location.model_dump_json(),
            "before": old.body,
            "after": body,
            "reason": action.reason,
        }
    elif action.action == "reject":
        state, error = "failed", "review_rejected"
    elif action.action == "approve":
        if not chunks:
            raise Problem("no_text", 422)
        if (action.excluded_pages or []) != excluded:
            raise Problem("review_conflict", 409)
        library.check_index(db, rights.org)
        state, reviewer = "pending", rights.user
    else:
        raise Problem("invalid", 422)
    quality = diagnostics.measure(chunks, settings(db, rights.org).threshold)
    changed = db.scalar(
        text("""UPDATE versions SET revision=revision+1,working_copy=CAST(:copy AS jsonb),
        state=:state,error=:error,excluded_pages=:excluded,quality=CAST(:quality AS jsonb),available=now(),attempts=0,reviewer=:reviewer,ocr_count=:ocr_count,corrected_count=:corrected_count
        WHERE org_id=:org AND document_id=:doc AND number=:number AND revision=:rev AND state='review'
        RETURNING number"""),
        {
            "org": rights.org,
            "doc": doc,
            "number": number,
            "rev": revision,
            "copy": None if error else CHUNKS.dump_json(chunks).decode(),
            "state": state,
            "excluded": [] if error else excluded,
            "error": error,
            "reviewer": reviewer,
            "quality": quality.model_dump_json(),
            **summary(chunks),
        },
    )
    if not changed:
        raise Problem("review_conflict", 409)
    # Derive both identifiers on the row we just updated. An unsuccessful
    # edit leaves neither text nor audit record.
    if change and not db.scalar(
        text("""INSERT INTO ocr_corrections(
            org_id,document_id,version,revision,audience,digest,position,page,location,
            previous_text,revised_text,reason,author_id,author_name)
            SELECT d.org_id,d.id,v.number,v.revision,d.audience,v.sha256,:position,:page,
                CAST(:location AS jsonb),:before,:after,:reason,u.id,u.name
            FROM documents d JOIN versions v ON (d.org_id,d.id)=(v.org_id,v.document_id)
            JOIN users u ON u.id=:author
            WHERE v.org_id=:org AND v.document_id=:doc AND v.number=:number
            RETURNING revision"""),
        change,
    ):
        raise Problem("review_conflict", 409)
    return library.document(db, rights, doc)


def preview(
    db: Session,
    actor: identity.Actor,
    org: UUID,
    doc: UUID,
    number: int,
    position: int,
    *,
    enhanced: bool = False,
) -> tuple[bytes, list[int]]:
    rights = visibility(db, org, actor, lock=True)
    revision: int | None = None
    attachment: UUID | None = None
    item = library.document(db, rights, doc)
    params = {"org": rights.org, "doc": doc, "number": number, "position": position - 1}
    if item.published == number:
        if item.published_preview_only:
            raise Problem()
        row = db.execute(
            text("""SELECT v.format,v.size,v.storage,v.sha256,p.page,p.location,p.attachment_id
            FROM versions v JOIN passages p ON (p.org_id,p.document_id,p.version)=(v.org_id,v.document_id,v.number)
            WHERE v.org_id=:org AND v.document_id=:doc AND v.number=:number AND v.state='ready' AND p.position=:position"""),
            params,
        ).one_or_none()
        if not row or not row.location:
            raise Problem()
        if row.location["kind"] == "cell":
            zone = Cell.model_validate(row.location).region
            if zone is None:
                raise Problem()
            location = zone
        elif row.location["kind"] == "region":
            location = Region.model_validate(row.location)
        else:
            raise Problem()
        page = row.page
        attachment = row.attachment_id
        data: originals.Original
        if attachment:
            article_assets.verify(db, org, doc, number)
            original = db.execute(
                text("""SELECT filename,size,digest,content FROM article_attachments
              WHERE org_id=:org AND document_id=:doc AND version=:number AND id=:attachment
                AND downloadable AND state='ready'"""),
                {**params, "attachment": attachment},
            ).one_or_none()
            if not original:
                raise Problem()
            fmt = uploads.file_type(original.filename)
            data = bytes(original.content)
            originals.verify(data, original.size, original.digest)
        else:
            fmt = row.format
            data = originals.Stored(
                library.FILES / str(row.storage), row.size, row.sha256
            )
    else:
        revision, chunks, _ = draft(db, rights, doc, number)
        if position > len(chunks):
            raise Problem()
        chunk = chunks[position - 1]
        candidate = (
            chunk.location.region
            if isinstance(chunk.location, Cell)
            else chunk.location
        )
        if not isinstance(candidate, Region):
            raise Problem()
        location, page = candidate, chunk.page
        copy = db.execute(
            text("""SELECT format,pending,size,sha256,disk_original,storage FROM versions WHERE
           org_id=:org AND document_id=:doc AND number=:number AND state='review'"""),
            params,
        ).one()
        if copy.disk_original:
            data = originals.Stored(
                library.FILES / str(copy.storage), copy.size, copy.sha256
            )
        else:
            data = bytes(copy.pending)
            originals.verify(data, copy.size, copy.sha256)
        fmt = copy.format
    # Even a pending image is rendered without holding an organization
    # lock. An edit, publication or grant change invalidates this preview.
    db.close()
    if enhanced and not location.adjustment:
        raise Problem()
    png = render(fmt, data, page, location, enhanced)
    with Session(engine) as check, check.begin():
        current = visibility(check, org, actor, lock=True)
        if revision is None:
            active = library.document(check, current, doc)
            if active.published != number or active.published_preview_only:
                raise Problem()
            if attachment:
                article_assets.verify(check, org, doc, number)
        elif draft(check, current, doc, number)[0] != revision:
            raise Problem()
        return (
            png,
            item.published_excluded_pages
            if revision is None
            else item.latest.excluded_pages,
        )


def render(
    fmt: str,
    data: originals.Original,
    page: int | None,
    location: Region,
    enhanced: bool = False,
) -> bytes:
    if not page:
        raise Problem()
    try:
        # A PDF label can contain private text. Pass only rendering geometry
        # and adjustment settings through the process argument list.
        with originals.input_stream(data) as stream:
            job = subprocess.run(
                [
                    sys.executable,
                    "-I",
                    str(Path(__file__).with_name("extract.py")),
                    fmt,
                    "preview",
                    str(page),
                    location.model_dump_json(
                        include={
                            "left",
                            "top",
                            "right",
                            "bottom",
                            "rotation",
                            "adjustment",
                        }
                    ),
                    "enhanced" if enhanced else "original",
                    *(
                        [
                            str(location.mail.message),
                            str(location.mail.attachment.number),
                        ]
                        if location.mail and location.mail.attachment
                        else []
                    ),
                ],
                stdin=stream,
                input=data if isinstance(data, bytes) else None,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                env={"PYTHONDONTWRITEBYTECODE": "1"},
                timeout=8,
                check=True,
            )
    except subprocess.SubprocessError:
        raise Problem("preview_failed", 503) from None
    if not job.stdout.startswith(b"\x89PNG\r\n\x1a\n"):
        raise Problem("preview_failed", 503)
    return job.stdout
