"""Contributor-only comparisons and append-only restoration."""

from collections import Counter
from difflib import SequenceMatcher
from itertools import zip_longest
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.orm import Session

from service import article_assets, diagnostics, formats, library, originals
from service import schemas as s
from service.blocks import WORD_IMAGES
from service.errors import Problem
from service.visibility import Visibility


def snapshots(db: Session, org: UUID, doc: UUID, number: int) -> list[s.VersionPassage]:
    rows = db.execute(
        text(
            """SELECT p.position+1 AS position, p.page,p.section,p.location,p.body,"""
            + library.ATTACHMENT
            + """ AS attachment
        FROM passages p JOIN versions v ON
            (v.org_id,v.document_id,v.number)=(p.org_id,p.document_id,p.version)
        JOIN documents d ON (d.org_id,d.id)=(v.org_id,v.document_id)
        WHERE p.org_id=:org AND p.document_id=:doc AND v.number>=d.first_visible AND p.version=:number AND v.state='ready'
        ORDER BY p.position"""
        ),
        {"org": org, "doc": doc, "number": number},
    ).mappings()
    items = [s.VersionPassage.model_validate(row) for row in rows]
    if not items:
        raise Problem()
    return items


def compare(
    db: Session,
    rights: Visibility,
    doc: UUID,
    version: int,
    against: int,
    changes_only: bool,
    offset: int,
    limit: int,
) -> s.VersionComparison:
    library.document(db, rights, doc, edit=True)
    if version == against:
        raise Problem("invalid", 422)
    before = snapshots(db, rights.org, doc, version)
    after = snapshots(db, rights.org, doc, against)
    # Match complete indexed passages, bounded by the extractor. An insertion
    # at the start must not mark the rest of the publication as rewritten.
    matcher = SequenceMatcher(
        None,
        [(p.attachment.id if p.attachment else None, p.body) for p in before],
        [(p.attachment.id if p.attachment else None, p.body) for p in after],
        autojunk=False,
    )
    items: list[s.VersionDifference] = []
    counts: Counter[s.DifferenceKind] = Counter()
    for _, i, j, k, l in matcher.get_opcodes():
        for left, right in zip_longest(before[i:j], after[k:l]):
            kind: s.DifferenceKind
            if left is None:
                kind = "added"
            elif right is None:
                kind = "removed"
            elif (
                left.body,
                left.page,
                left.section,
                left.location,
                left.attachment,
            ) == (
                right.body,
                right.page,
                right.section,
                right.location,
                right.attachment,
            ):
                kind = "unchanged"
            else:
                kind = "changed"
            counts[kind] += 1
            if not changes_only or kind != "unchanged":
                items.append(s.VersionDifference(kind=kind, before=left, after=right))
    library.document(db, rights, doc, edit=True)
    limits = {
        row.number: row
        for row in db.execute(
            text("""
        SELECT number,excluded_pages,format FROM versions WHERE org_id=:org AND document_id=:doc
            AND number IN (:version,:against) AND state='ready'"""),
            {"org": rights.org, "doc": doc, "version": version, "against": against},
        )
    }
    return s.VersionComparison(
        logical_parts=limits[version].format in WORD_IMAGES,
        against_logical_parts=limits[against].format in WORD_IMAGES,
        excluded_pages=limits[version].excluded_pages,
        against_excluded_pages=limits[against].excluded_pages,
        version=version,
        against=against,
        added=counts["added"],
        removed=counts["removed"],
        changed=counts["changed"],
        unchanged=counts["unchanged"],
        total=len(items),
        items=items[offset : offset + limit],
    )


def restore(
    db: Session, rights: Visibility, doc: UUID, version: int, expected_latest: int
) -> s.Document:
    previous = library.document(db, rights, doc, edit=True)
    if previous.latest.number != expected_latest or previous.published == version:
        raise Problem("version_conflict", 409)
    if previous.latest.state in ("pending", "indexing", "review"):
        raise Problem("index_busy", 409)
    return copy_original(db, rights, previous, version)


def copy_original(
    db: Session, rights: Visibility, previous: s.Document, version: int
) -> s.Document:
    doc = previous.id
    row = db.execute(
        text("""SELECT storage,format,size,sha256,disk_original,preview_only,article_layout::text,state FROM versions v JOIN documents d ON
       (d.org_id,d.id)=(v.org_id,v.document_id)
       WHERE v.org_id=:org AND number>=first_visible AND document_id=:doc AND number=:number AND (state='ready' OR
            (state='failed' AND profile IS NOT NULL AND (
              (error='presentation_review' AND format=ANY(:presentations))
              OR (error='document_review' AND NOT d.article AND format=ANY(:documents)))))"""),
        {
            "org": rights.org,
            "doc": doc,
            "number": version,
            "presentations": list(formats.REVIEW_PRESENTATIONS),
            "documents": list(formats.REVIEW_DOCUMENTS),
        },
    ).one_or_none()
    if not row:
        raise Problem()
    raw: originals.Original
    # A withdrawn original must be parsed afresh from verified bytes. Never copy
    # its old blocks, corrections, or cached embedding results.
    if row.disk_original and row.state == "ready":
        raw = originals.Stored(library.FILES / str(row.storage), row.size, row.sha256)
        raw.check()
    else:
        raw = originals.read(library.FILES / str(row.storage), row.size, row.sha256)
    submitted = library.append_version(
        db,
        rights,
        previous,
        row.format,
        raw,
        row.sha256,
        restored_from=version,
        preview_only=row.preview_only,
        article_layout=row.article_layout,
    )
    if previous.article:
        article_assets.duplicate(
            db, rights.org, doc=doc, version=version, to_version=submitted.latest.number
        )
    return submitted


def open_review(
    db: Session,
    rights: Visibility,
    doc: UUID,
    version: int,
    expected_latest: int,
    key: UUID,
) -> s.ReviewCopy:
    previous = library.document(db, rights, doc, edit=True)
    params = {
        "org": rights.org,
        "doc": doc,
        "source": version,
        "actor": rights.user,
        "key": key,
    }
    # The receipt stays with the new edition, including across author changes on retry.
    previous_job = db.execute(
        text("""SELECT v.review_copy_id,v.document_id,v.restored_from,v.number,
        (v.copy_audience=d.audience AND v.restored_from>=d.first_visible) AS visible
        FROM versions v JOIN documents d ON (d.org_id,d.id)=(v.org_id,v.document_id)
        WHERE v.org_id=:org AND v.copy_actor=:actor AND v.copy_request=:key"""),
        params,
    ).one_or_none()
    if previous_job:
        if (
            previous_job.document_id != doc
            or previous_job.restored_from != version
            or version != expected_latest
        ):
            raise Problem("version_conflict", 409)
        if not previous_job.visible:
            raise Problem()
        identifier = previous_job.review_copy_id
        number = previous_job.number
    else:
        if (
            version != expected_latest
            or previous.latest.number != expected_latest
            or previous.published != version
        ):
            raise Problem("version_conflict", 409)
        if not diagnostics.diagnose(db, rights, doc, version).can_open_review:
            raise Problem("invalid", 422)
        target = copy_original(db, rights, previous, version)
        number = target.latest.number
        identifier = db.scalar(
            text("""UPDATE versions v SET review_copy_id=gen_random_uuid(),copy_actor=:actor,
            copy_request=:key,copy_audience=d.audience FROM documents d WHERE d.org_id=:org AND d.id=:doc
            AND d.published=:source AND d.latest=:number AND v.state='pending' AND v.restored_from=:source
            AND (v.org_id,v.document_id,v.number)=(d.org_id,d.id,d.latest)
            RETURNING review_copy_id"""),
            {**params, "number": number},
        )
        if not identifier:
            raise Problem("version_conflict", 409)
    current = diagnostics.diagnose(db, rights, doc, number)
    return s.ReviewCopy(
        id=identifier,
        document_id=doc,
        source=version,
        version=number,
        state=current.state,
    )
