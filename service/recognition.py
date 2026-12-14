"""Staged, explicitly requested rereads. Working copies remain unchanged until acceptance."""

import hashlib
from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, Field, ValidationError, field_validator
from sqlalchemy import text
from sqlalchemy.orm import Session

from service import (
    diagnostics,
    directory,
    identity,
    library,
    originals,
    page_jobs,
    review,
)
from service import schemas as s
from service.blocks import (
    PAGED_FORMATS,
    Chunk,
    ExtractedPage,
    PageSettings,
    PageStatus,
    Region,
)
from service.checkpoints import Job
from service.db import engine
from service.errors import Problem
from service.segments import bounded
from service.visibility import Visibility, visibility

Mode = Literal["auto", "force", "disabled"]
Language = Literal["auto", "fr", "en", "fr+en"]
Number = Annotated[int, Field(strict=True, ge=1, le=300)]
Revision = Annotated[int, Field(strict=True, ge=1, le=2147483647)]
State = Literal["pending", "ready", "applied", "discarded", "expired", "failed"]
OMITTED = ("disabled", "unreadable", "failed")


class RecognitionRequest(s.Payload):
    revision: Revision
    pages: list[Number] = Field(min_length=1, max_length=100)
    mode: Mode
    language: Language

    @field_validator("pages")
    @classmethod
    def ordered(cls, pages: list[int]) -> list[int]:
        if sorted(set(pages)) != pages:
            raise ValueError("Physical page numbers must be unique and ascending")
        return pages


class RecognitionDecision(s.Payload):
    revision: Revision
    action: Literal["apply", "discard"]


class RecognitionReceipt(BaseModel):
    id: UUID
    pages: list[int]
    mode: Mode
    language: Language
    state: State
    revision: int
    processed: int
    expires_at: datetime


class RecognitionComparison(RecognitionReceipt):
    page: int
    before: list[Chunk]
    after: list[Chunk]
    previous_status: PageStatus | None = None
    next_status: PageStatus | None = None


class Run(RecognitionRequest):
    org_id: UUID
    id: UUID
    document_id: UUID
    version: int
    actor: UUID
    state: State
    policy: PageSettings
    digest: bytes
    total: int
    expires_at: datetime
    current_revision: int
    processed: int

    def params(self) -> dict[str, object]:
        return {
            "org": self.org_id,
            "id": self.id,
            "doc": self.document_id,
            "number": self.version,
        }

    def profile(self) -> bytes:
        return hashlib.sha256(
            self.id.bytes + self.digest + self.policy.model_dump_json().encode()
        ).digest()

    def receipt(self) -> RecognitionReceipt:
        return RecognitionReceipt(
            id=self.id,
            pages=self.pages,
            mode=self.mode,
            language=self.language,
            state=self.state,
            revision=self.current_revision,
            processed=self.processed,
            expires_at=self.expires_at,
        )


SELECT_RUN = """SELECT r.org_id,r.id,r.document_id,r.version,r.actor,r.revision,r.pages,r.mode,r.language,
   r.policy,r.digest,r.total,r.expires_at,v.revision AS current_revision,
   CASE WHEN r.state IN ('pending','ready') AND r.expires_at<=clock_timestamp() THEN 'expired' ELSE r.state END AS state,
   CASE WHEN r.state='applied' THEN cardinality(r.pages)
        ELSE (SELECT count(*) FROM ocr_run_pages p WHERE (p.org_id,p.run_id)=(r.org_id,r.id)) END AS processed
   FROM ocr_runs r JOIN versions v ON (r.org_id,r.document_id,r.version,r.digest)=(v.org_id,v.document_id,v.number,v.sha256)
   JOIN documents d ON (d.org_id,d.id,d.latest,d.audience)=(r.org_id,r.document_id,r.version,r.audience)
   WHERE r.org_id=:org AND r.document_id=:doc AND r.version=:number AND r.id=:id"""


def load(db: Session, org: UUID, doc: UUID, number: int, run_id: UUID) -> Run:
    row = (
        db.execute(
            text(SELECT_RUN), {"org": org, "doc": doc, "number": number, "id": run_id}
        )
        .mappings()
        .one_or_none()
    )
    if not row:
        raise Problem()
    return Run.model_validate(row)


def checked(
    db: Session, rights: Visibility, doc: UUID, number: int, run_id: UUID
) -> Run:
    library.document(db, rights, doc, edit=True)
    return load(db, rights.org, doc, number, run_id)


def participants(db: Session, run: Run) -> None:
    author = db.scalar(
        text(
            "SELECT author FROM versions WHERE org_id=:org AND document_id=:doc AND number=:number"
        ),
        run.params(),
    )
    for user in {author, run.actor}:
        rights = Visibility(run.org_id, user, directory.access(db, run.org_id, user))
        library.document(db, rights, run.document_id, edit=True)


def start(
    db: Session,
    rights: Visibility,
    doc: UUID,
    number: int,
    selection: RecognitionRequest,
    key: UUID,
) -> RecognitionReceipt:
    current = library.document(db, rights, doc, edit=True)
    params = {
        "org": rights.org,
        "doc": doc,
        "number": number,
        "key": key,
        "actor": rights.user,
        **selection.model_dump(),
    }
    previous = db.execute(
        text("""SELECT id,document_id,version FROM ocr_runs
       WHERE org_id=:org AND actor=:actor AND request_id=:key"""),
        params,
    ).one_or_none()
    if previous:
        if (previous.document_id, previous.version) != (doc, number):
            raise Problem("review_conflict", 409)
        run = load(db, rights.org, doc, number, previous.id)
        if selection.model_dump() != run.model_dump(
            include=set(RecognitionRequest.model_fields)
        ):
            raise Problem("review_conflict", 409)
        return run.receipt()
    if current.latest.number != number or current.latest.format not in PAGED_FORMATS:
        raise Problem()
    if current.latest.state not in {"review", "failed"} or review.active_recognition(
        db, rights.org, doc, number
    ):
        raise Problem("review_conflict", 409)
    library.check_index(db, rights.org)
    empty = diagnostics.recovery(db, rights.org, doc, number)
    if current.latest.state == "failed" and empty is None:
        raise Problem("review_conflict", 409)
    total = review.physical_count(db, rights.org, doc, number)
    if not total or selection.pages[-1] > total:
        raise Problem("invalid", 422)
    eligible = review.image_pages(db, rights.org, doc, number)
    if eligible is not None and not set(selection.pages).issubset(eligible):
        raise Problem("invalid", 422)
    if empty:
        if selection.revision != empty.revision:
            raise Problem("review_conflict", 409)
        if selection.mode == "disabled" or not set(selection.pages).issubset(
            empty.pages
        ):
            raise Problem("invalid", 422)
        if current.latest.state == "failed" and not db.scalar(
            text("""UPDATE versions SET state='review',error=NULL,revision=revision+1,working_copy='[]'
                WHERE org_id=:org AND document_id=:doc AND number=:number AND revision+1=:revision
                AND state='failed' AND working_copy IS NULL RETURNING number"""),
            params,
        ):
            raise Problem("review_conflict", 409)
    base = review.settings(db, rights.org)
    policy = PageSettings.model_validate(
        {
            **base.model_dump(),
            "force": selection.mode == "force",
            "enabled": selection.mode != "disabled",
            "automatic_language": selection.language == "auto",
            "languages": "fr+en"
            if selection.language == "auto"
            else selection.language,
        }
    )
    db.execute(
        text("""UPDATE ocr_runs SET state='expired' WHERE org_id=:org AND document_id=:doc
        AND version=:number AND state='ready' AND expires_at<=clock_timestamp()"""),
        params,
    )
    run_id = db.scalar(
        text("""INSERT INTO ocr_runs(org_id,document_id,version,audience,digest,actor,request_id,
        revision,total,pages,mode,language,policy)
        SELECT v.org_id,v.document_id,v.number,d.audience,v.sha256,:actor,:key,v.revision,:total,:pages,:mode,:language,CAST(:policy AS jsonb)
        FROM versions v JOIN documents d ON (d.org_id,d.id,d.latest)=(v.org_id,v.document_id,v.number)
        WHERE v.org_id=:org AND v.document_id=:doc AND v.number=:number AND v.state='review' AND v.revision=:revision
        RETURNING id"""),
        {**params, "policy": policy.model_dump_json(), "total": total},
    )
    if not run_id or not db.scalar(
        text("""UPDATE versions SET state='pending',revision=revision+1,attempts=0,
        lease=NULL,available=clock_timestamp(),error=NULL WHERE org_id=:org AND document_id=:doc
        AND number=:number AND state='review' AND revision=:revision RETURNING number"""),
        params,
    ):
        raise Problem("review_conflict", 409)
    run = load(db, rights.org, doc, number, run_id)
    participants(db, run)
    return run.receipt()


def readings(
    db: Session, run: Run, number: int | None = None
) -> dict[int, tuple[ExtractedPage, int]]:
    values = {}
    key = run.profile()
    for row in db.execute(
        text("""SELECT p.number,p.payload,p.checksum,p.elapsed_ms FROM ocr_run_pages p
        JOIN ocr_runs r ON (p.org_id,p.run_id)=(r.org_id,r.id)
        WHERE p.org_id=:org AND p.run_id=:id AND (CAST(:page AS int) IS NULL OR p.number=:page)
        AND r.expires_at>clock_timestamp() AND r.state IN ('pending','ready')"""),
        {**run.params(), "page": number},
    ):
        if (
            row.number not in run.pages
            or page_jobs.checksum(key, row.number, row.payload) != row.checksum
        ):
            raise Problem("integrity_failed", 503)
        try:
            page = page_jobs.PAGE.validate_json(row.payload, strict=True)
        except ValidationError:
            raise Problem("integrity_failed", 503) from None
        if page.number != row.number or page.total != run.total:
            raise Problem("integrity_failed", 503)
        values[row.number] = (page, row.elapsed_ms)
    if run.state == "ready" and set(values) != ({number} if number else set(run.pages)):
        raise Problem("integrity_failed", 503)
    return values


def retained_scans(db: Session, run: Run) -> int:
    return int(
        db.scalar(
            text("""SELECT count(*) FROM extraction_pages WHERE org_id=:org
        AND document_id=:doc AND version=:number AND scanned AND number<>ALL(:pages)"""),
            {**run.params(), "pages": run.pages},
        )
        or 0
    )


def save(db: Session, job: Job, run: Run, page: ExtractedPage, elapsed: int) -> None:
    data = page_jobs.PAGE.dump_json(page)
    if not db.scalar(
        text("""INSERT INTO ocr_run_pages(org_id,run_id,number,payload,checksum,elapsed_ms)
        SELECT r.org_id,r.id,:page,:data,:sum,:elapsed FROM ocr_runs r JOIN versions v
        ON (r.org_id,r.document_id,r.version,r.digest)=(v.org_id,v.document_id,v.number,v.sha256)
        WHERE r.org_id=:org AND r.id=:id AND r.document_id=:doc AND r.version=:number
        AND v.state='indexing' AND v.lease=:lease AND v.available>clock_timestamp() AND v.revision=r.revision+1
        AND r.expires_at>clock_timestamp() AND r.state='pending' AND :page=ANY(r.pages)
        AND (SELECT coalesce(sum(octet_length(payload)),0) FROM ocr_run_pages
               WHERE org_id=:org AND run_id=:id)+:size<=:limit RETURNING number"""),
        {
            **run.params(),
            "lease": job.lease,
            "page": page.number,
            "data": data,
            "sum": page_jobs.checksum(run.profile(), page.number, data),
            "elapsed": elapsed,
            "size": len(data),
            "limit": page_jobs.MAX_BYTES,
        },
    ):
        raise Problem("parser_limit", 422)


def finish(db: Session, job: Job, run: Run, raw: originals.Original) -> None:
    originals.verify(raw, job.size, job.sha256)
    if sorted(readings(db, run)) != run.pages or not db.scalar(
        text("""UPDATE ocr_runs SET state='ready'
        WHERE org_id=:org AND id=:id AND state='pending' AND expires_at>clock_timestamp() RETURNING id"""),
        run.params(),
    ):
        raise Problem("integrity_failed", 503)
    if not db.scalar(
        text("""UPDATE versions SET state='review',revision=revision+1,lease=NULL
        WHERE org_id=:org AND document_id=:doc AND number=:number AND state='indexing'
        AND lease=:lease AND available>clock_timestamp() AND sha256=:sha256
        AND ((disk_original AND storage=:storage) OR sha256(pending)=:sha256)
        AND reviewer IS NULL AND working_copy IS NOT NULL AND revision=:revision RETURNING number"""),
        {**job.model_dump(), "revision": run.revision + 1},
    ):
        raise Problem("integrity_failed", 503)


def ready(db: Session, run: Run, page: int) -> None:
    if (
        page not in run.pages
        or run.state != "ready"
        or run.current_revision != run.revision + 2
    ):
        raise Problem()
    participants(db, run)
    if (
        review.active_recognition(db, run.org_id, run.document_id, run.version)
        != run.id
    ):
        raise Problem()


def public_chunks(chunks: list[Chunk], number: int) -> list[Chunk]:
    return [c.model_copy(update={"fragment": None}) for c in chunks if c.page == number]


def compare(
    db: Session,
    rights: Visibility,
    doc: UUID,
    number: int,
    run_id: UUID,
    page: int | None,
) -> RecognitionComparison:
    run = checked(db, rights, doc, number, run_id)
    selected = page if page is not None else run.pages[0]
    if selected not in run.pages:
        raise Problem()
    result = RecognitionComparison(
        **run.receipt().model_dump(), page=selected, before=[], after=[]
    )
    if run.state == "ready":
        ready(db, run, selected)
        _, chunks, _ = review.draft(db, rights, doc, number)
        found = readings(db, run, selected)[selected][0]
        result.before = public_chunks(chunks, selected)
        result.previous_status = db.scalar(
            text("""SELECT status FROM extraction_pages
            WHERE org_id=:org AND document_id=:doc AND version=:number AND number=:page"""),
            {**run.params(), "page": selected},
        )
        result.next_status = found.status
        if found.status not in OMITTED:
            result.after = public_chunks(found.chunks, selected)
        ready(db, checked(db, rights, doc, number, run_id), selected)
    return result


def source(db: Session, run: Run) -> tuple[str, originals.Original, list[int]]:
    row = db.execute(
        text("""SELECT format,pending,size,storage,disk_original,excluded_pages FROM versions
       WHERE org_id=:org AND document_id=:doc AND number=:number AND state='review' AND revision=:rev AND sha256=:digest"""),
        {**run.params(), "rev": run.current_revision, "digest": run.digest},
    ).one_or_none()
    if not row:
        raise Problem("review_conflict", 409)
    data: originals.Original = (
        originals.Stored(library.FILES / str(row.storage), row.size, run.digest)
        if row.disk_original
        else bytes(row.pending)
    )
    originals.verify(data, row.size, run.digest)
    return row.format, data, row.excluded_pages


def original(
    db: Session,
    actor: identity.Actor,
    org: UUID,
    doc: UUID,
    number: int,
    run_id: UUID,
    page: int,
) -> tuple[bytes, list[int]]:
    run = checked(db, visibility(db, org, actor, lock=True), doc, number, run_id)
    ready(db, run, page)
    fmt, data, excluded = source(db, run)
    db.close()
    png = review.render(fmt, data, page, Region(left=0, top=0, right=1, bottom=1))
    with Session(engine) as check, check.begin():
        current = checked(
            check, visibility(check, org, actor, lock=True), doc, number, run_id
        )
        ready(check, current, page)
        return png, excluded


def replace_pages(db: Session, rights: Visibility, run: Run) -> None:
    ready(db, run, run.pages[0])
    source(db, run)
    _, old, excluded = review.draft(db, rights, run.document_id, run.version)
    keep = [c for c in old if c.page not in run.pages]
    if not old:
        # Keep all unread pages, even if the original had 300 (the maximum
        # for a report and one more than a publishable exclusion list).
        empty = diagnostics.recovery(db, run.org_id, run.document_id, run.version)
        if not empty:
            raise Problem("review_conflict", 409)
        excluded = empty.pages
    missing = set(excluded).difference(run.pages)
    selected = readings(db, run)
    policy = review.settings(db, run.org_id)
    if (
        retained_scans(db, run) + sum(item[0].scanned for item in selected.values())
        > policy.page_limit
    ):
        raise Problem("parser_limit", 422)
    for n, (page, elapsed) in selected.items():
        if page.status in OMITTED:
            missing.add(n)
        else:
            keep.extend(page.chunks)
        if not db.scalar(
            text("""UPDATE extraction_pages SET status=:status,layer_warning=:warning,
               scanned=:scanned,languages=:languages,automatic_language=:automatic,recognized_languages=CAST(:recognized AS text[]),
               reading_rotation=:rotation,passages=:passages,characters=:characters,confidence_min=:confidence,
               low_confidence=:low,elapsed_ms=:elapsed,profile=:profile,reused=false,created=clock_timestamp()
            WHERE org_id=:org AND document_id=:doc AND version=:number AND number=:page AND total=:total RETURNING number"""),
            {
                **run.params(),
                **page_jobs.measure(run.policy, page, elapsed),
                "profile": run.profile(),
            },
        ):
            raise Problem("integrity_failed", 503)
    if not keep:
        raise Problem("no_text", 422)
    try:
        combined = bounded(sorted(keep, key=lambda chunk: chunk.page or 0))
    except ValueError:
        raise Problem("parser_limit", 422) from None
    if not db.scalar(
        text("""UPDATE versions SET working_copy=CAST(:copy AS jsonb),excluded_pages=:missing,
        quality=CAST(:quality AS jsonb),ocr_count=:ocr_count,corrected_count=:corrected_count
        WHERE org_id=:org AND document_id=:doc AND number=:number AND revision=:rev AND state='review' RETURNING number"""),
        {
            **run.params(),
            "rev": run.current_revision,
            "copy": review.CHUNKS.dump_json(combined).decode(),
            "missing": sorted(missing),
            "quality": diagnostics.measure(
                combined, policy.threshold
            ).model_dump_json(),
            **review.summary(combined),
        },
    ):
        raise Problem("review_conflict", 409)


def decide(
    db: Session,
    rights: Visibility,
    doc: UUID,
    number: int,
    run_id: UUID,
    decision: RecognitionDecision,
    key: UUID,
) -> RecognitionReceipt:
    run = checked(db, rights, doc, number, run_id)
    outcome = "applied" if decision.action == "apply" else "discarded"
    params = {
        **run.params(),
        "actor": rights.user,
        "key": key,
        "rev": decision.revision,
        "state": outcome,
    }
    previous = db.scalar(
        text(
            """SELECT id FROM ocr_runs WHERE org_id=:org AND decided_by=:actor AND decision_id=:key"""
        ),
        params,
    )
    if previous:
        if (
            previous == run.id
            and run.state == outcome
            and decision.revision == run.revision + 2
        ):
            return run.receipt()
        raise Problem("review_conflict", 409)
    if (
        run.state != "ready"
        or decision.revision != run.current_revision
        or run.revision + 2 != decision.revision
    ):
        raise Problem("review_conflict", 409)
    if decision.action == "apply":
        replace_pages(db, rights, run)
    if not db.scalar(
        text("""UPDATE ocr_runs SET state=:state,decided_by=:actor,decision_id=:key,decided_at=clock_timestamp()
           WHERE org_id=:org AND id=:id AND state='ready' AND expires_at>clock_timestamp() RETURNING id"""),
        params,
    ):
        raise Problem("review_conflict", 409)
    if not db.scalar(
        text("""UPDATE versions SET revision=revision+1 WHERE org_id=:org AND document_id=:doc
        AND number=:number AND revision=:rev AND state='review' RETURNING number"""),
        params,
    ):
        raise Problem("review_conflict", 409)
    return checked(db, rights, doc, number, run_id).receipt()
