"""Preview one private subset, then commit it under the same authorization lock."""

import hashlib
from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import Field
from sqlalchemy import text
from sqlalchemy.orm import Session

from service import folders, import_views, imports, manifest, quotas
from service import schemas as s
from service.blocks import IMAGE_TYPES, INLINE_SIZE, LARGE_FORMATS
from service.errors import Problem
from service.visibility import Visibility

Action = Literal["publish", "copy", "replace", "skip"]


class ImportDecision(s.Payload):
    position: int = Field(ge=1, le=500, strict=True)
    action: Action
    expected_document: UUID | None = None
    expected_latest: int | None = Field(default=None, ge=1, le=2147483647, strict=True)

    def choice(self) -> manifest.Choice:
        return manifest.Choice(
            action=self.action,
            expected_document=self.expected_document,
            expected_latest=self.expected_latest,
        )

    def model_post_init(self, context: object) -> None:
        self.choice()


class ImportSelection(s.Payload):
    decisions: list[ImportDecision] = Field(min_length=1, max_length=500)

    def model_post_init(self, context: object) -> None:
        if len({d.position for d in self.decisions}) != len(self.decisions):
            raise ValueError("Duplicate position")


class ImportConfirmation(ImportSelection):
    confirmation: UUID


class PlannedItem(s.Payload):
    position: int
    path: str
    title: str
    size: int
    action: Action
    version: int | None
    identical: bool
    ocr: Literal["likely", "inspect", "none"]


class ImportPlan(s.Payload):
    batch_id: UUID
    destination: list[str]
    created: int
    versions: int
    duplicates: int
    skipped: int
    rejected: int
    waiting: int
    size: int
    limits: quotas.BatchLimits
    inline_mib: int
    large_formats: list[str]
    items: list[PlannedItem]


class ImportPreview(ImportPlan):
    confirmation: UUID
    expires: datetime


def propose(
    db: Session,
    rights: Visibility,
    batch: manifest.BatchDetails,
    row: manifest.ImportItem,
    decision: ImportDecision,
    reserved: set[str],
) -> PlannedItem:
    title = row.title
    version = None
    if row.state not in ("waiting", "staged"):
        raise Problem("import_changed", 409)
    if decision.action != "skip":
        if row.state != "staged":
            raise Problem("upload_incomplete", 409)
        if decision.action == "replace":
            if (
                not row.replaceable
                or row.existing_document != decision.expected_document
                or row.existing_version != decision.expected_latest
                or row.existing_version is None
                or not row.existing_title
            ):
                raise Problem("import_changed", 409)
            title = row.existing_title
            version = row.existing_version + 1
        else:
            if decision.action == "copy":
                title = imports.copy_title(
                    db,
                    rights,
                    batch,
                    row.target_folder,
                    title,
                    reserved=reserved,
                    new_folder=row.target_folder is None,
                )
            elif row.collision or title.lower() in reserved:
                raise Problem("import_changed", 409)
            reserved.add(title.lower())
            version = 1
    extension = row.path.rpartition(".")[2].lower()
    return PlannedItem(
        position=row.position,
        path=row.path,
        title=title,
        size=row.size,
        action=decision.action,
        version=version,
        identical=row.identical,
        ocr="none"
        if version is None
        else "likely"
        if extension in IMAGE_TYPES
        else "inspect"
        if extension == "pdf"
        else "none",
    )


def simulate(
    db: Session,
    rights: Visibility,
    batch: manifest.BatchDetails,
    selection: ImportSelection,
) -> tuple[ImportPlan, bytes]:
    if batch.archive_format and not batch.expanded:
        raise Problem("upload_incomplete", 409)
    path = folders.trail(db, rights, s.Selection(folder_id=batch.folder_id))
    destination = [*path.audience_path, *(f.name for f in path.trail if not f.root)]
    lookup = {i.position: i for i in batch.items}
    reserved: dict[str, set[str]] = {}
    targets: set[UUID] = set()
    items = []
    inputs = []
    for decision in sorted(selection.decisions, key=lambda d: d.position):
        row = lookup.get(decision.position)
        if row is None:
            raise Problem()
        if decision.expected_document is not None:
            if decision.expected_document in targets:
                raise Problem("import_changed", 409)
            targets.add(decision.expected_document)
        directory = row.path.rpartition("/")[0].lower()
        items.append(
            propose(
                db, rights, batch, row, decision, reserved.setdefault(directory, set())
            )
        )
        inputs.append((row.model_dump_json(), decision.model_dump_json()))
    limits = quotas.limits(db, rights.org)
    selected = [i for i in items if i.action != "skip"]
    if selected:
        if (
            batch.total > limits.batch_files
            or sum(i.size for i in batch.items) > limits.batch_mib * quotas.MIB
        ):
            raise Problem("import_limit", 413)
        if any(i.size > limits.file_mib * quotas.MIB for i in selected):
            raise Problem("file_limit", 413)
    plan = ImportPlan(
        batch_id=batch.id,
        destination=destination,
        created=sum(i.version == 1 for i in items),
        versions=len(targets),
        duplicates=sum(i.identical for i in items),
        skipped=len(items) - len(selected),
        rejected=sum(i.state == "rejected" for i in batch.items),
        waiting=batch.remaining - len(items),
        size=sum(i.size for i in selected),
        limits=quotas.BatchLimits(
            file_mib=limits.file_mib,
            batch_files=limits.batch_files,
            batch_mib=limits.batch_mib,
        ),
        inline_mib=min(limits.file_mib, INLINE_SIZE // quotas.MIB),
        large_formats=sorted(LARGE_FORMATS),
        items=items,
    )
    # Bind the actual folder chain, target revisions, bytes and actor, without
    # caching any path, file name, document data or user-visible report.
    snapshot = (
        rights.org,
        rights.user,
        [f.id for f in path.trail],
        inputs,
        plan.model_dump_json(),
    )
    return plan, hashlib.sha256(repr(snapshot).encode()).digest()


def preview(
    db: Session, rights: Visibility, batch_id: UUID, selection: ImportSelection
) -> ImportPreview:
    batch = import_views.details(db, rights, batch_id)
    plan, fingerprint = simulate(db, rights, batch, selection)
    token = db.execute(
        text("""INSERT INTO import_previews(org_id,batch_id,fingerprint)
        VALUES(:org,:batch,:fingerprint)
        ON CONFLICT(org_id,batch_id) DO UPDATE SET id=excluded.id,
          fingerprint=excluded.fingerprint,expires=excluded.expires
        RETURNING id,expires"""),
        {"org": rights.org, "batch": batch_id, "fingerprint": fingerprint},
    ).one()
    return ImportPreview(
        **plan.model_dump(), confirmation=token.id, expires=token.expires
    )


def commit(
    db: Session, rights: Visibility, batch_id: UUID, data: ImportConfirmation, key: UUID
) -> manifest.BatchDetails:
    batch = import_views.details(db, rights, batch_id)
    params = {
        "org": rights.org,
        "user": rights.user,
        "batch": batch_id,
        "key": key,
        "digest": hashlib.sha256(data.model_dump_json().encode()).digest(),
    }
    prior = db.execute(
        text("""SELECT batch_id,fingerprint FROM import_confirmations
        WHERE org_id=:org AND user_id=:user AND request_id=:key"""),
        params,
    ).one_or_none()
    if prior:
        if prior.batch_id != batch_id or prior.fingerprint != params["digest"]:
            raise Problem("conflict", 409)
        # A previous success is never permission to see an item after transfer.
        if not {d.position for d in data.decisions} <= {
            i.position for i in batch.items
        }:
            raise Problem()
        return batch
    plan, fingerprint = simulate(db, rights, batch, data)
    verified = db.execute(
        text("""DELETE FROM import_previews WHERE org_id=:org AND batch_id=:batch
        AND id=:token AND expires>clock_timestamp() AND fingerprint=:fingerprint RETURNING id"""),
        {**params, "token": data.confirmation, "fingerprint": fingerprint},
    ).scalar_one_or_none()
    if not verified:
        raise Problem("import_changed", 409)
    # All enqueues, folder creations, slot handovers and the receipt share the
    # transaction. Any late checksum, collision or quota failure rolls it back.
    decisions = {d.position: d.choice() for d in data.decisions}
    for planned in plan.items:
        result = imports.submit(
            db, rights, batch_id, planned.position, decisions[planned.position]
        )
        if result.version != planned.version or (
            planned.action == "skip" and result.state != "skipped"
        ):
            raise Problem("import_changed", 409)
    db.execute(
        text("""INSERT INTO import_confirmations(org_id,user_id,batch_id,request_id,fingerprint)
        VALUES(:org,:user,:batch,:key,:digest)"""),
        params,
    )
    return import_views.details(db, rights, batch_id)
