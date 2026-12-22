"""Lease one version, release the transaction, then publish only if still current."""

import hashlib
import json
import logging
import os
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from functools import partial
from pathlib import Path
from threading import Event
from uuid import uuid4

from pydantic import TypeAdapter
from sqlalchemy import text
from sqlalchemy.orm import Session

from service import (
    article_assets,
    article_structure,
    attachment_jobs,
    checkpoints,
    diagnostics,
    directory,
    dispatch,
    dita_links,
    dita_references,
    edition,
    embedding_batches,
    embeddings,
    evaluation_worker,
    index_changes,
    originals,
    page_jobs,
    parsers,
    probes,
    provenance,
    provider_budget,
    recognition,
    research,
    review,
    scanned_tables,
    windows,
)
from service.blocks import (
    MAIL_FORMATS,
    OFFICE_IMAGES,
    PAGED_FORMATS,
    AttachmentChunk,
    CaptureSettings,
    Cell,
    Chunk,
    Fragment,
)
from service.checkpoints import Job
from service.db import engine
from service.errors import Problem
from service.library import FILES
from service.schemas import Scope
from service.segments import MAX_CHARS, MAX_PASSAGES, cell_prefix
from service.visibility import CURRENT, Visibility

log = logging.getLogger("worker")
DEFAULT_POLICY = CaptureSettings()


def claim(*, short: bool | None = None) -> Job | None:
    with engine.begin() as conn:
        turn = dispatch.reserve(conn, "version", short=short)
        if not turn:
            return None
        row = (
            conn.execute(
                text(f"""
        WITH next AS (
          SELECT org_id,document_id,number FROM versions q
          WHERE q.org_id=:org AND q.state IN ('pending','indexing') AND q.available<=now()
            AND {dispatch.SHORT}=:short
          ORDER BY {dispatch.PRIORITY},q.available,q.document_id,q.number
          FOR UPDATE OF q SKIP LOCKED LIMIT 1)
        UPDATE versions v SET lease=gen_random_uuid(),processing_id=gen_random_uuid(),
          wait_ms=greatest(0,round(extract(epoch from clock_timestamp()-v.available)*1000)::bigint),
          state='indexing',extraction_reused=false,embedding_progress=NULL,
          attempts=attempts+1,available=clock_timestamp()+interval '3 minutes' FROM next
        WHERE (v.org_id,v.document_id,v.number)=(next.org_id,next.document_id,next.number)
        RETURNING v.org_id AS org,v.document_id AS doc,v.number,v.lease,v.processing_id,
                  CASE WHEN EXISTS (SELECT FROM documents d WHERE d.org_id=v.org_id AND d.id=v.document_id AND d.article)
                       THEN 'article' ELSE v.format END AS format,v.storage,v.author,v.attempts,
                  v.size,v.sha256
        """),
                {"org": turn.org, "short": turn.short},
            )
            .mappings()
            .one_or_none()
        )
        return Job.model_validate(row) if row else None


def current(
    db: Session, job: Job, *, publish: bool = False, inference: bool = False
) -> recognition.Run | None:
    if publish:
        db.execute(
            text("SELECT id FROM organizations WHERE id=:org FOR UPDATE"),
            job.model_dump(),
        )
    row = (
        db.execute(
            text(
                """SELECT d.branch_id,d.team_id,d.sn_connection,d.sn_source,v.reviewer,v.working_copy IS NOT NULL AS has_copy,"""
                + CURRENT
                + """ AS live FROM documents d JOIN versions v
       ON (v.org_id,v.document_id,v.number)=(d.org_id,d.id,d.latest)
       WHERE d.org_id=:org AND NOT d.archived AND d.id=:doc AND v.number=:number AND v.lease=:lease
       AND v.state='indexing' AND v.available>clock_timestamp() AND v.author=:author
       AND (d.sn_connection IS NULL OR EXISTS (SELECT 1 FROM sn_connections sn
         WHERE (sn.org_id,sn.id,sn.generation)=(d.org_id,d.sn_connection,d.sn_generation)
           AND sn.importing AND NOT sn.suspended AND sn.owner_id=v.author))
       AND (v.review_copy_id IS NULL OR (v.copy_audience=d.audience AND v.restored_from=d.published AND v.restored_from>=d.first_visible))
       AND EXISTS(SELECT FROM folders f WHERE f.org_id=d.org_id AND f.id=d.folder_id AND f.archive_root IS NULL)"""
                + (" FOR UPDATE" if publish else "")
            ),
            job.model_dump(),
        )
        .mappings()
        .one_or_none()
    )
    if not row:
        raise Problem()
    if inference and row["sn_connection"]:
        from service.servicenow.sync import verify_input

        verify_input(db, job.org, row["sn_connection"], row["sn_source"])
    if not row["live"]:
        raise Problem("content_expired", 409)
    scope = Scope(branch_id=row["branch_id"], team_id=row["team_id"])
    actors = {job.author, row["reviewer"]} - {None}
    run = None
    if row["has_copy"] and row["reviewer"] is None:
        # A retained but unapproved draft can only be processed for a live comparison.
        run_id = db.scalar(
            text("""SELECT id FROM ocr_runs WHERE org_id=:org AND document_id=:doc
             AND version=:number AND state='pending' AND expires_at>clock_timestamp()"""),
            job.model_dump(),
        )
        if not run_id:
            raise Problem("recognition_expired", 409)
        run = recognition.load(db, job.org, job.doc, job.number, run_id)
        if (
            run.state != "pending"
            or run.revision + 1 != run.current_revision
            or run.digest != job.sha256
        ):
            raise Problem("review_conflict", 409)
        actors.add(run.actor)
    for actor in actors:
        rights = Visibility(job.org, actor, directory.access(db, job.org, actor))
        if not rights.can_edit(scope):
            raise Problem("forbidden", 403)
    return run


def renew(job: Job) -> None:
    # Each parser invocation is capped at 55 s, each provider call at 12 s.
    # Extend before bounded work instead of holding a transaction while waiting.
    with Session(engine) as db, db.begin():
        current(db, job)
        if not db.scalar(
            text("""UPDATE versions SET available=clock_timestamp()+interval '3 minutes'
            WHERE org_id=:org AND document_id=:doc AND number=:number AND lease=:lease
              AND state='indexing' AND available>clock_timestamp() RETURNING number"""),
            job.model_dump(),
        ):
            raise Problem()


def extract(
    fmt: str, raw: originals.Original, policy: CaptureSettings = DEFAULT_POLICY
) -> list[Chunk]:
    return parsers.run(fmt, raw, policy, TypeAdapter(list[Chunk]))


def progress(
    job: Job,
    phase: diagnostics.Phase,
    quality: diagnostics.Quality | None = None,
    *,
    save: tuple[CaptureSettings, list[Chunk]] | None = None,
) -> None:
    with Session(engine) as db, db.begin():
        current(db, job, publish=save is not None)
        if not db.scalar(
            text("""UPDATE versions SET phase=:phase,available=clock_timestamp()+interval '3 minutes',
                   quality=COALESCE(CAST(:quality AS jsonb),quality)
                WHERE org_id=:org AND document_id=:doc AND number=:number
                AND lease=:lease AND state='indexing' AND available>clock_timestamp() RETURNING number"""),
            {
                **job.model_dump(),
                "phase": phase,
                "quality": quality.model_dump_json() if quality else None,
            },
        ):
            raise Problem()
        if save is not None:
            checkpoints.save(db, job, *save)


def publish_version(
    job: Job,
    model: embeddings.Space,
    raw: originals.Original,
    chunks: list[Chunk],
    groups: windows.Groups,
    inputs: list[list[str]],
    *,
    reused: int = 0,
    layout: str | None = None,
    pointers: list[dita_references.Reference] | None = None,
    outgoing_links: int = 0,
) -> None:
    with Session(engine) as db, db.begin():
        current(db, job, publish=True)
        if job.format == "article":
            article_assets.verify(db, job.org, job.doc, job.number)
        originals.verify(raw, job.size, job.sha256)
        if not db.scalar(
            text("""SELECT sha256=:sha256 AND article_layout IS NOT DISTINCT FROM CAST(:layout AS jsonb)
            AND ((disk_original AND storage=:storage) OR sha256(pending)=:sha256) FROM versions
                  WHERE org_id=:org AND document_id=:doc AND number=:number AND lease=:lease"""),
            {**job.model_dump(), "layout": layout},
        ):
            raise Problem("integrity_failed", 503)
        if (
            model != embeddings.configured(db, job.org)
            or len({len(v) for group in groups for v in group}) != 1
            or len(groups) != len(chunks)
            or any(
                len(group) != len(parts)
                for group, parts in zip(groups, inputs, strict=True)
            )
        ):
            raise Problem("reindex_required", 409)
        links = provenance.persist(
            db, job.org, job.doc, job.number, chunks, article=job.format == "article"
        )
        ids = [uuid4() for _ in chunks]
        db.execute(
            text("""INSERT INTO passages(id,org_id,document_id,version,position,page,section,location,body,embedding,block_id,source_start,source_end,article_index,attachment_id,attachment_position)
          VALUES (:id,:org,:doc,:number,:pos,:page,:section,CAST(:location AS jsonb),:body,CAST(:vector AS vector),:block,:start,:end,:article_index,:attachment_id,:attachment_position)"""),
            [
                {
                    **job.model_dump(),
                    **links[i],
                    "id": ids[i],
                    "attachment_id": chunk.attachment_id
                    if isinstance(chunk, AttachmentChunk)
                    else None,
                    "attachment_position": chunk.attachment_position
                    if isinstance(chunk, AttachmentChunk)
                    else None,
                    "article_index": chunk.article_index
                    if layout is not None and job.format == "article"
                    else None,
                    "pos": i,
                    "page": chunk.page,
                    "section": chunk.section,
                    "location": chunk.location.model_dump_json()
                    if chunk.location
                    else None,
                    "body": chunk.body,
                    "vector": json.dumps(groups[i][0]),
                }
                for i, chunk in enumerate(chunks)
            ],
        )
        if pointers:
            outgoing_links = dita_links.persist(
                db, job.org, job.doc, job.number, chunks, pointers
            )
        windows.additional(db, job.org, ids, inputs, groups)
        current(db, job, publish=True)
        if isinstance(raw, bytes):
            originals.store(FILES / str(job.storage), raw, job.sha256)
        elif raw.key != job.storage:
            raise Problem("integrity_failed", 503)
        if not db.scalar(
            text("""UPDATE versions SET state='ready',profile=:profile,pending=NULL,lease=NULL,error=NULL,
            working_copy=NULL,outgoing_links=:outgoing_links,window_count=:windows,passage_count=:count,reused_count=:reused,ocr_count=:ocr_count,corrected_count=:corrected_count
            WHERE org_id=:org AND document_id=:doc AND number=:number AND lease=:lease AND available>clock_timestamp() RETURNING number"""),
            {
                **job.model_dump(),
                "profile": model.fingerprint(),
                "count": len(chunks),
                "outgoing_links": outgoing_links,
                "windows": sum(len(group) for group in groups),
                "reused": reused,
                **review.summary(chunks),
            },
        ):
            raise Problem()
        if not db.scalar(
            text(
                """WITH activated AS (
                    UPDATE documents d SET published=:number,updated=now()
                    WHERE org_id=:org AND id=:doc AND """
                + CURRENT
                + """ RETURNING org_id,id,published,audience
                )
                INSERT INTO publication_records(org_id,document_id,version,publisher,audience)
                SELECT a.org_id,a.id,a.published,coalesce(v.reviewer,v.author),a.audience
                FROM activated a JOIN versions v ON
                  (v.org_id,v.document_id,v.number)=(a.org_id,a.id,a.published)
                WHERE v.state='ready' RETURNING document_id"""
            ),
            job.model_dump(),
        ):
            raise Problem("content_expired", 409)


def incremental_vectors(
    job: Job, model: embeddings.Space, chunks: list[Chunk], start: float
) -> tuple[list[list[str]], windows.Groups, int]:
    # Reuse an entire group only if the document, space, and every window
    # are identical. A legacy single vector cannot cover a longer body.
    bodies = list(dict.fromkeys(chunk.body for chunk in chunks))
    inputs = {body: windows.split(model, body) for body in bodies}
    existing: dict[str, embeddings.Vectors] = {}
    invalid: set[str] = set()
    adapter = TypeAdapter(list[float])
    with Session(engine) as db:
        current(db, job)
        rows = db.execute(
            text("""WITH previous AS (
             SELECT DISTINCT ON (p.body) p.org_id,p.id,p.body,p.embedding
             FROM documents d JOIN versions queued
               ON (queued.org_id,queued.document_id,queued.number)=(d.org_id,d.id,d.latest)
             JOIN versions source ON (source.org_id,source.document_id)=(d.org_id,d.id)
               AND source.number IN (d.published,queued.restored_from)
             JOIN passages p ON (p.org_id,p.document_id,p.version)=(source.org_id,source.document_id,source.number)
             WHERE d.org_id=:org AND d.id=:doc AND queued.lease=:lease
               AND source.state='ready' AND source.profile=:profile
               AND p.body=ANY(CAST(:bodies AS text[]))
             ORDER BY p.body,source.number DESC,p.position
        )
        SELECT p.body,0 AS part,CAST(p.embedding AS text) AS vector,NULL AS input_hash FROM previous p
        UNION ALL
        SELECT p.body,x.part,CAST(x.embedding AS text),x.input_hash FROM previous p JOIN passage_parts x
         ON (p.org_id,p.id)=(x.org_id,x.passage_id)
        ORDER BY body,part"""),
            {**job.model_dump(), "profile": model.fingerprint(), "bodies": bodies},
        )
        for row in rows:
            group = existing.setdefault(row.body, [])
            if row.part == len(group) and (
                row.part == 0 or row.input_hash == windows.digest(inputs[row.body])
            ):
                group.append(adapter.validate_json(row.vector, strict=True))
            else:
                invalid.add(row.body)
    missing = [
        body
        for body in bodies
        if body in invalid or len(existing.get(body, [])) != len(inputs[body])
    ]

    pending = [inputs[body] for body in missing]
    run = embedding_batches.BatchRun(job, model, chunks, pending)
    with Session(engine) as db, db.begin():
        current(db, job, publish=True)
        run.start(db)

    def encode(batch: list[str]) -> embeddings.Vectors:
        if time.monotonic() - start > 120:
            raise Problem("interrupted", 503)
        renew(job)
        with Session(engine) as db, db.begin():
            current(db, job, publish=True)
            saved = run.restore(db, batch)
        if saved is not None:
            return saved
        with Session(engine) as db:
            current(db, job, inference=True)
            run.check_model(db)
            if job.format == "article":
                article_assets.verify(db, job.org, job.doc, job.number)
            short = job.format in ("txt", "md") and job.size <= dispatch.SHORT_BYTES
            vectors = embeddings.encode(
                db,
                job.org,
                model,
                batch,
                finish_read=True,
                lane="short" if short else "worker",
            )
        with Session(engine) as db, db.begin():
            current(db, job, publish=True)
            run.save(db, batch, vectors)
        return vectors

    computed = windows.encode(pending, encode)
    existing.update(zip(missing, computed, strict=True))
    return (
        [inputs[chunk.body] for chunk in chunks],
        [existing[chunk.body] for chunk in chunks],
        len(chunks) - len(missing),
    )


def original_bytes(db: Session, job: Job) -> originals.Original:
    row = db.execute(
        text("""SELECT v.pending,v.disk_original,src.storage,src.disk_original AS restore_from_disk FROM versions v
        JOIN documents d ON (v.org_id,v.document_id,v.number)=(d.org_id,d.id,d.latest)
        LEFT JOIN versions src ON (src.org_id,src.document_id,src.number)=(v.org_id,v.document_id,v.restored_from)
                AND src.state='ready' AND src.number>=d.first_visible AND src.sha256=v.sha256
        WHERE v.org_id=:org AND v.document_id=:doc AND v.number=:number AND v.lease=:lease AND NOT d.archived"""),
        job.model_dump(),
    ).one()
    if row.disk_original:
        return originals.Stored(FILES / str(job.storage), job.size, job.sha256)
    if row.pending is not None:
        return bytes(row.pending)
    if row.storage is None:
        raise Problem("integrity_failed", 503)
    if row.restore_from_disk:
        current(db, job, publish=True)
        source = originals.Stored(FILES / str(row.storage), job.size, job.sha256)
        restored = source.duplicate(FILES / str(job.storage))
        if not db.scalar(
            text("""UPDATE versions SET disk_original=true WHERE org_id=:org AND document_id=:doc
             AND number=:number AND lease=:lease AND available>clock_timestamp() AND storage=:storage RETURNING number"""),
            job.model_dump(),
        ):
            raise Problem()
        return restored
    raw = originals.read(FILES / str(row.storage), job.size, job.sha256)
    if not db.scalar(
        text("""UPDATE versions SET pending=:raw WHERE org_id=:org AND document_id=:doc
             AND number=:number AND lease=:lease AND available>clock_timestamp() AND pending IS NULL RETURNING number"""),
        {**job.model_dump(), "raw": raw},
    ):
        raise Problem()
    return raw


def prepared(db: Session, job: Job) -> tuple[list[Chunk] | None, bool, list[int], bool]:
    row = db.execute(
        text("""SELECT working_copy,reviewer,restored_from,excluded_pages,review_copy_id FROM versions
      WHERE org_id=:org AND document_id=:doc AND number=:number AND lease=:lease"""),
        job.model_dump(),
    ).one()
    if row.working_copy is not None and row.reviewer is not None:
        chunks = review.CHUNKS.validate_python(row.working_copy, strict=True)
        if not chunks:
            raise Problem("no_text", 422)
        page_jobs.verify_coverage(db, job, chunks, row.excluded_pages)
        return chunks, True, row.excluded_pages, False
    review_copy = row.review_copy_id is not None
    if row.restored_from is not None:
        rows = (
            db.execute(
                text("""SELECT p.page,p.section,p.body,p.location,v.excluded_pages,p.position,
                       p.block_id,p.source_start,p.source_end,b.source_text,b.normalized,v.passage_count
            FROM passages p JOIN documents d ON (d.org_id,d.id)=(p.org_id,p.document_id)
            JOIN versions v ON (v.org_id,v.document_id,v.number)=(p.org_id,p.document_id,p.version)
            LEFT JOIN source_blocks b ON (b.org_id,b.document_id,b.version,b.id)=(p.org_id,p.document_id,p.version,p.block_id)
            WHERE p.org_id=:org AND p.document_id=:doc AND p.version=:source AND v.sha256=:sha256
            AND p.version>=d.first_visible AND v.state='ready' AND (:review_copy OR v.corrected_count>0 OR cardinality(v.excluded_pages)>0)
            ORDER BY p.position"""),
                {
                    **job.model_dump(),
                    "source": row.restored_from,
                    "review_copy": review_copy,
                },
            )
            .mappings()
            .all()
        )
        if rows:
            current(db, job, publish=True)
            page_jobs.copy_report(db, job, row.restored_from)
            excluded = rows[0]["excluded_pages"]
            restored = []
            parent = None
            if review_copy and (
                len(rows) != rows[0]["passage_count"]
                or review.physical_count(db, job.org, job.doc, job.number) is None
            ):
                raise Problem("integrity_failed", 503)
            for position, r in enumerate(rows):
                fragment = None
                if review_copy:
                    # Reconstruct the original parent rather than making each overlapping
                    # native window a different block. OCR pieces are independent.
                    # Cell spans cover only the visible value. Rebuild and
                    # verify its retrieval context separately before reuse.
                    piece = r.body
                    if r.location and r.location.get("kind") == "cell":
                        cell = Cell.model_validate(r.location)
                        piece = cell.value
                        prefix = cell_prefix(
                            r.section, cell.table, cell.label, cell.heading
                        )
                        if prefix + piece != r.body:
                            raise Problem("integrity_failed", 503)
                    if (
                        not r.block_id
                        or r.position != position
                        or not r.normalized
                        or r.normalized[r.source_start : r.source_end] != piece
                    ):
                        raise Problem("integrity_failed", 503)
                    fragment = Fragment(
                        text=r.source_text if r.block_id != parent else None,
                        start=r.source_start,
                    )
                    parent = r.block_id
                restored.append(
                    Chunk(
                        page=r.page,
                        section=r.section,
                        body=r.body,
                        location=r.location,
                        fragment=fragment,
                    )
                )
            restored = [scanned_tables.editable(item) for item in restored]
            page_jobs.verify_coverage(db, job, restored, excluded)
            return restored, False, excluded, review_copy
    if review_copy:
        # Never substitute a fresh extraction or publish automatically if evidence is missing.
        raise Problem("integrity_failed", 503)
    return None, False, [], False


def stage(
    job: Job, chunks: list[Chunk], quality: diagnostics.Quality, excluded: list[int]
) -> None:
    with Session(engine) as db, db.begin():
        current(db, job, publish=True)
        page_jobs.verify_coverage(db, job, chunks, excluded)
        if db.scalar(
            text("""SELECT disk_original FROM versions WHERE org_id=:org AND document_id=:doc
                         AND number=:number AND lease=:lease"""),
            job.model_dump(),
        ):
            originals.Stored(FILES / str(job.storage), job.size, job.sha256).check()
        changed = db.scalar(
            text("""UPDATE versions SET state='review',lease=NULL,reviewer=NULL,
              revision=revision+1,excluded_pages=:excluded,working_copy=CAST(:data AS jsonb),quality=CAST(:quality AS jsonb),ocr_count=:ocr_count,corrected_count=:corrected_count
              WHERE org_id=:org AND document_id=:doc AND number=:number AND lease=:lease
              AND available>clock_timestamp() AND ((disk_original AND storage=:storage) OR sha256(pending)=:sha256) AND sha256=:sha256 RETURNING number"""),
            {
                **job.model_dump(),
                "excluded": excluded,
                "data": review.CHUNKS.dump_json(chunks).decode(),
                "quality": quality.model_dump_json(),
                **review.summary(chunks),
            },
        )
        if not changed:
            raise Problem("integrity_failed", 503)


def read_pages(
    job: Job,
    raw: originals.Original,
    policy: CaptureSettings,
    run: recognition.Run | None = None,
) -> tuple[list[Chunk], bool, list[int]] | None:
    start = time.monotonic()
    with Session(engine) as db, db.begin():
        active = current(db, job, publish=True)
        if active != run:
            raise Problem("review_conflict", 409)
        if run:
            pages = {n: item[0] for n, item in recognition.readings(db, run).items()}
            used = recognition.retained_scans(db, run)
        else:
            pages = page_jobs.restore(db, job, policy)
            used = 0
    total = run.total if run else next((p.total for p in pages.values()), None)
    used += sum(p.scanned for p in pages.values())
    count = sum(len(p.chunks) for p in pages.values())
    chars = sum(len(c.body) for p in pages.values() for c in p.chunks)
    completed = 0
    number = 1
    while total is None or number <= total:
        if number in pages or (run and number not in run.pages):
            number += 1
            continue
        if completed and (
            completed >= page_jobs.PAGES_PER_TURN
            or time.monotonic() - start >= page_jobs.TURN_SECONDS
        ):
            with Session(engine) as db, db.begin():
                current(db, job, publish=True)
                page_jobs.pause(db, job)
            return None
        renew(job)
        before = time.monotonic()
        if job.format == "pdf":
            result = page_jobs.parse_page(raw, policy, number, used)
        elif job.format in OFFICE_IMAGES:
            result = page_jobs.parse_office(job.format, raw, policy, number, used)
        else:
            result = page_jobs.parse_image(job.format, raw, policy, number)
        elapsed = round(1000 * (time.monotonic() - before))
        if result.number != number or (total is not None and total != result.total):
            raise Problem("integrity_failed", 503)
        total = result.total
        used += result.scanned
        count += len(result.chunks)
        chars += sum(len(c.body) for c in result.chunks)
        if count > MAX_PASSAGES or chars > MAX_CHARS or used > policy.page_limit:
            raise Problem("parser_limit", 422)
        with Session(engine) as db, db.begin():
            current(db, job, publish=True)
            if run:
                recognition.save(db, job, run, result, elapsed)
            else:
                page_jobs.save(db, job, policy, result, elapsed)
        pages[number] = result
        completed += 1
        number += 1
    if run:
        with Session(engine) as db, db.begin():
            current(db, job, publish=True)
            recognition.finish(db, job, run, raw)
        # Controlled separately from normal extraction. Never pass a trial to embeddings.
        return [], True, []
    chunks = []
    excluded = []
    for number, page in sorted(pages.items()):
        # Drop even a native heading when the rest of that page is missing.
        if page.status in recognition.OMITTED:
            excluded.append(number)
        else:
            chunks.extend(page.chunks)
    if not chunks:
        if excluded:
            first = pages[excluded[0]]
            raise Problem(
                "ocr_disabled"
                if first.status == "disabled"
                else first.error or "ocr_failed",
                422,
            )
        raise Problem("no_text", 422)
    return chunks, any(page.layer_warning for page in pages.values()), excluded


def include_attachments(job: Job, body: list[Chunk]) -> list[Chunk]:
    """Append sealed previews to a reviewed body, including after a checkpoint restart."""
    params = job.model_dump()
    chunks = body.copy()
    total = sum(len(c.body) for c in chunks)
    with Session(engine) as db, db.begin():
        current(db, job, publish=True)
        article_assets.verify(db, job.org, job.doc, job.number)
        previews = db.execute(
            text("""SELECT id,preview,checksum FROM article_attachments
          WHERE org_id=:org AND document_id=:doc AND version=:number AND state='ready' ORDER BY created,id"""),
            params,
            execution_options={"yield_per": 1},
        )
        for ref, data, digest in previews:
            if hashlib.sha256(data).digest() != digest:
                raise Problem("integrity_failed", 503)
            try:
                items = review.CHUNKS.validate_json(data, strict=True)
            except ValueError:
                raise Problem("integrity_failed", 503) from None
            if not items:
                raise Problem("integrity_failed", 503)
            for position, chunk in enumerate(items, 1):
                total += len(chunk.body)
                if total > MAX_CHARS or len(chunks) >= MAX_PASSAGES:
                    raise Problem("parser_limit", 422)
                if chunk.article_index is not None or (
                    position == 1
                    and chunk.fragment is not None
                    and chunk.fragment.text is None
                ):
                    raise Problem("integrity_failed", 503)
                chunks.append(
                    AttachmentChunk(
                        **chunk.model_dump(),
                        attachment_id=ref,
                        attachment_position=position,
                    )
                )
    return chunks


def record_peak(job: Job, size: int) -> None:
    # Preserve the peak across page checkpoints, human review and retries.
    # A worker whose lease has expired cannot amend the replacement's report.
    with Session(engine) as db, db.begin():
        current(db, job)
        if not db.scalar(
            text("""UPDATE versions SET peak_rss_bytes=greatest(peak_rss_bytes,:rss)
                WHERE org_id=:org AND document_id=:doc AND number=:number
                AND lease=:lease AND state='indexing' AND available>clock_timestamp() RETURNING number"""),
            {**job.model_dump(), "rss": size},
        ):
            raise Problem()


def ingest_version(job: Job) -> str:
    with parsers.observe_peak(lambda size: record_peak(job, size)):
        return process_version(job)


def process_version(job: Job) -> str:
    if job.attempts > 3:
        raise Problem("interrupted", 409)
    start = time.monotonic()
    with Session(engine) as db, db.begin():
        run = current(db, job)
        raw = original_bytes(db, job)
        if job.format == "article":
            article_assets.verify(db, job.org, job.doc, job.number)
        layout = (
            db.scalar(
                text("""SELECT article_layout FROM versions
          WHERE org_id=:org AND document_id=:doc AND number=:number AND lease=:lease"""),
                job.model_dump(),
            )
            if job.format == "article"
            else None
        )
        policy = review.settings(db, job.org)
        if run is None:
            saved, approved, excluded, force_review = prepared(db, job)
            if saved is None:
                saved = checkpoints.load(db, job, policy)
    originals.verify(raw, job.size, job.sha256)
    if layout is not None:
        if not isinstance(raw, bytes):
            raise Problem("integrity_failed", 503)
        try:
            markdown, _ = edition.unpack(raw)
        except ValueError:
            raise Problem("integrity_failed", 503) from None
        article_map = article_structure.load(layout, markdown)
    else:
        article_map = None
    if run:
        progress(job, "extraction")
        try:
            return (
                "paused" if read_pages(job, raw, run.policy, run) is None else "review"
            )
        except Problem as exc:
            if exc.code == "parser_limit":
                # Retry reopens only the retained draft. It cannot grant an oversized trial another pass.
                raise Problem("recognition_limit", 422) from None
            raise
    check_layer = False
    if saved is not None:
        chunks = saved
    else:
        progress(job, "extraction")
        if job.format in PAGED_FORMATS:
            complete = read_pages(job, raw, policy)
            if complete is None:
                return "paused"
            chunks, check_layer, excluded = complete
        else:
            chunks = extract(job.format, raw, policy)
    if article_map and any(
        c.article_index is not None and c.article_index >= len(article_map.blocks)
        for c in chunks
    ):
        raise Problem("integrity_failed", 503)
    quality = diagnostics.measure(chunks, policy.threshold)
    if not approved and (
        force_review
        or excluded
        or check_layer
        or review.requires_review(policy, chunks)
    ):
        stage(job, chunks, quality, excluded)
        return "review"
    # The checkpoint holds the article body only. The reviewed transcripts
    # already have their own bounded, checksummed storage.
    checkpoint = (policy, chunks) if saved is None else None
    if job.format == "article":
        chunks = include_attachments(job, chunks)
        quality = diagnostics.measure(chunks, policy.threshold)
    if job.format in {"pdf", "article"} or job.format in MAIL_FORMATS:
        chunks = scanned_tables.contextualize(chunks)
    # Keep private references out of public chunks, previews, checkpoints
    # and model inputs. Run this bounded, offline pass on the verified bytes.
    outgoing_links = (
        parsers.run("article-links", raw, policy, TypeAdapter(int))
        if job.format == "article"
        else 0
    )
    pointers = (
        parsers.run(
            job.format,
            raw,
            policy,
            TypeAdapter(list[dita_references.Reference]),
            "references",
        )
        if job.format in {"dita", "ditamap"}
        else None
    )
    progress(job, "embedding", quality, save=checkpoint)
    with Session(engine) as db:
        current(db, job)
        model = embeddings.configured(db, job.org)
    inputs, groups, reused = incremental_vectors(job, model, chunks, start)
    progress(job, "publication")
    publish_version(
        job,
        model,
        raw,
        chunks,
        groups,
        inputs,
        reused=reused,
        layout=json.dumps(layout) if layout is not None else None,
        pointers=pointers,
        outgoing_links=outgoing_links,
    )
    return "ready"


def purge() -> bool:
    with engine.begin() as conn:
        conn.execute(
            text("""DELETE FROM move_previews WHERE (org_id,user_id,proof) IN
          (SELECT org_id,user_id,proof FROM move_previews WHERE expires<=clock_timestamp()
           ORDER BY expires LIMIT 500 FOR UPDATE SKIP LOCKED)""")
        )
        conn.execute(
            text("""WITH expired AS (
            SELECT org_id,id FROM ocr_runs WHERE state IN ('pending','ready') AND expires_at<=clock_timestamp()
            ORDER BY expires_at LIMIT 100 FOR UPDATE SKIP LOCKED)
            UPDATE ocr_runs r SET state='expired' FROM expired e WHERE (r.org_id,r.id)=(e.org_id,e.id)""")
        )
        conn.execute(
            text("""WITH expired AS (
            SELECT org_id,document_id,version,number FROM extraction_pages WHERE payload IS NOT NULL
              AND created<=now()-interval '24 hours' ORDER BY created LIMIT 100 FOR UPDATE SKIP LOCKED
        ) UPDATE extraction_pages p SET payload=NULL,checksum=NULL FROM expired e
        WHERE (p.org_id,p.document_id,p.version,p.number)=(e.org_id,e.document_id,e.version,e.number)""")
        )
        conn.execute(
            text("""WITH expired AS (
            SELECT org_id,document_id,version,first_window FROM embedding_batches
            WHERE created<=now()-interval '24 hours' ORDER BY created LIMIT 100 FOR UPDATE SKIP LOCKED
        ) DELETE FROM embedding_batches b USING expired e
        WHERE (b.org_id,b.document_id,b.version,b.first_window)=(e.org_id,e.document_id,e.version,e.first_window)""")
        )
        conn.execute(
            text("""WITH expired AS (
            SELECT org_id,document_id,version FROM extraction_checkpoints
            WHERE created<=now()-interval '24 hours' ORDER BY created LIMIT 100 FOR UPDATE SKIP LOCKED
        ) DELETE FROM extraction_checkpoints c USING expired e
        WHERE (c.org_id,c.document_id,c.version)=(e.org_id,e.document_id,e.version)""")
        )
        conn.execute(
            text("""WITH expired AS (
            SELECT org_id,id FROM import_batches WHERE created<now()-interval '30 days'
            ORDER BY created LIMIT 50 FOR UPDATE SKIP LOCKED)
            DELETE FROM import_batches b USING expired e WHERE (b.org_id,b.id)=(e.org_id,e.id)""")
        )
        conn.execute(
            text("""WITH expired AS (
            SELECT i.org_id,i.batch_id,i.position FROM import_items i JOIN import_batches b
            ON (b.org_id,b.id)=(i.org_id,i.batch_id)
            WHERE b.created<now()-interval '24 hours' AND i.state IN ('waiting','staged')
            LIMIT 100 FOR UPDATE OF b,i SKIP LOCKED)
            UPDATE import_items i SET state='skipped',staged=NULL FROM expired e
            WHERE (i.org_id,i.batch_id,i.position)=(e.org_id,e.batch_id,e.position)""")
        )
        keys = conn.scalars(
            text(
                """SELECT storage FROM file_purges WHERE available<=now()
                ORDER BY available,created LIMIT 50 FOR UPDATE SKIP LOCKED"""
            )
        ).all()
        for key in keys:
            path = FILES / str(key)
            try:
                path.with_suffix(".part").unlink(missing_ok=True)
                path.unlink(missing_ok=True)
            except OSError as exc:
                # A locked original must not roll back other purges or starve
                # indexing. Keep the opaque key in the queue, never in the log.
                conn.execute(
                    text("""UPDATE file_purges SET available=now()+interval '1 minute',
                    failures=failures+1 WHERE storage=:key"""),
                    {"key": key},
                )
                log.warning(
                    "purge deferred event=%s reason=%s", uuid4(), type(exc).__name__
                )
                continue
            conn.execute(
                text("DELETE FROM file_purges WHERE storage=:key"), {"key": key}
            )
        return bool(keys)


def process(*, attachments: bool = True, short: bool | None = None) -> bool:
    job = claim(short=short)
    if not job:
        return attachments and not short and attachment_jobs.process()
    try:
        outcome = ingest_version(job)
    except Exception as exc:  # noqa: BLE001 - isolated parser or worker failure boundary
        # Keep payloads, provider responses and parser diagnostics out of logs.
        outcome = exc.code if isinstance(exc, Problem) else "interrupted"
        transient = (
            outcome in ("interrupted", "embedding_failed", "rate_limit")
            and job.attempts < 3
        )
        with engine.begin() as conn:
            conn.execute(
                text("""UPDATE versions SET state=:state,error=:error,
               lease=NULL,available=clock_timestamp()+:delay*interval '1 second'
               WHERE org_id=:org AND document_id=:doc AND number=:number AND lease=:lease AND available>clock_timestamp()"""),
                {
                    **job.model_dump(),
                    "state": "pending" if transient else "failed",
                    "delay": provider_budget.WINDOW
                    if outcome == "rate_limit"
                    else 5 * min(job.attempts, 3),
                    "error": None if transient else outcome,
                },
            )
    # A claim authorizes writes. Use a separate identifier for the log.
    log.info(
        "job=%s org=%s document=%s version=%s outcome=%s",
        job.processing_id,
        job.org,
        job.doc,
        job.number,
        outcome,
    )
    return True


def serve(
    tasks: tuple[Callable[[], bool], ...],
    stop: Event,
    progress: list[float],
    slot: int,
) -> None:
    cursor = slot % len(tasks)
    while not stop.is_set():
        try:
            for _ in tasks:
                task = tasks[cursor]
                cursor = (cursor + 1) % len(tasks)
                if task():
                    break
            else:
                stop.wait(0.5)
            progress[slot] = time.time()
        except Exception as exc:  # noqa: BLE001 - never include the failed payload
            log.error("worker failure=%s", type(exc).__name__)
            stop.wait(2)


def heartbeat_at(path: Path, progress: list[float]) -> None:
    # A healthy idle lane must not mask a stalled reader. Preserve the
    # existing 180-second Compose health check, using the oldest pulse.
    oldest = min(progress)
    if not path.exists():
        path.touch()
    os.utime(path, (oldest, oldest))


def run(*, stop: Event | None = None, heartbeat: Path = Path("/tmp/heartbeat")) -> None:
    logging.basicConfig(level=logging.INFO)
    stop = stop or Event()
    normal: tuple[Callable[[], bool], ...] = (
        index_changes.process,
        probes.process,
        attachment_jobs.process,
        partial(process, attachments=False, short=False),
    )
    small: tuple[Callable[[], bool], ...] = (
        partial(process, attachments=False, short=True),
    )
    from service.servicenow import worker

    lanes: tuple[tuple[Callable[[], bool], ...], ...] = (
        normal,
        normal,
        small,
        (research.process,),
        (evaluation_worker.process,),
        (partial(worker.process, "sync"),),
        (partial(worker.process, "poll"),),
    )
    progress = [time.time()] * len(lanes)
    with ThreadPoolExecutor(max_workers=len(lanes)) as workers:
        try:
            jobs = [
                workers.submit(serve, tasks, stop, progress, i)
                for i, tasks in enumerate(lanes)
            ]
            while not stop.is_set():
                if any(job.done() for job in jobs) and not stop.is_set():
                    raise RuntimeError("Processing thread stopped")
                try:
                    purge()
                    heartbeat_at(heartbeat, progress)
                    stop.wait(0.5)
                except Exception as exc:  # noqa: BLE001 - worker maintenance boundary
                    log.error("worker failure=%s", type(exc).__name__)
                    stop.wait(2)
        finally:
            stop.set()


if __name__ == "__main__":
    run()
