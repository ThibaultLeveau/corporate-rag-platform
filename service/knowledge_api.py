from typing import Annotated
from urllib.parse import quote
from uuid import UUID

from fastapi import Body, Depends, Header, Path, Query, Request, Response
from fastapi.responses import StreamingResponse
from pydantic import Field, StrictBytes
from pydantic.json_schema import SkipJsonSchema
from sqlalchemy import text
from sqlalchemy.orm import Session

from service import (
    archive_actions,
    article_attachments,
    article_files,
    article_links,
    article_paste,
    article_publication,
    article_reviews,
    article_templates,
    articles,
    assistant,
    capabilities,
    catalogue,
    conversations,
    corrections,
    diagnostics,
    dita_links,
    document_requests,
    draft_actions,
    draft_comparison,
    edition,
    editor_forms,
    embeddings,
    evaluation_api,
    filing,
    folders,
    identity,
    import_actions,
    import_preview,
    import_reports,
    import_selection,
    import_views,
    imports,
    index_changes,
    library,
    library_requests,
    maintenance,
    manifest,
    page_jobs,
    probes,
    provenance,
    provider_checks,
    providers,
    quotas,
    recognition,
    research_store,
    retrieval,
    review,
    section_context,
    sheet_context,
    uploads,
    version_notes,
    versioning,
)
from service import schemas as s
from service.api import Db, User, org, router
from service.blocks import INLINE_SIZE, CaptureSettings
from service.db import engine
from service.errors import Problem
from service.formats import ARCHIVE_RULES, REFUSED, RULES
from service.visibility import CURRENT, visibility

__all__ = ["router"]

docs = org + "/documents"
doc = docs + "/{document_id}"
chats = org + "/conversations"
Offset = Annotated[int, Query(ge=0, le=1000000)]
Limit = Annotated[int, Query(ge=1, le=100)]
VersionNumber = Annotated[int, Path(ge=1, le=2147483647)]


POLL_SECONDS = 2
DIAGNOSTIC_TRACKING = "Diagnostic for the accepted document version. Stop on ready or failed. Review requires contributor action."
CHECK_TRACKING = "Private search check. Poll while pending or running. Results are hit, miss, changed or failed."


EditorKey = Annotated[
    UUID | None,
    Header(
        alias="Idempotency-Key",
        description="Reuse the same UUID for the same author, organization, operation and input after a lost response. An altered target, revision, caption or file conflicts. A removed result cannot be recovered.",
    ),
]


ImportKey = Annotated[
    UUID | None,
    Header(
        alias="Idempotency-Key",
        description="Reuse the same UUID after a lost response to read the current authorized result. Changing the target, decision, content or cancellation scope conflicts. Start a deliberate retry with a fresh UUID.",
    ),
]


DecisionKey = Annotated[
    UUID | None,
    Header(
        alias="Idempotency-Key",
        description="Reuse this UUID to recover the current result for the same decision. Changes to the target, revision or decision conflict.",
    ),
]


LibraryKey = Annotated[
    UUID | None,
    Header(
        alias="Idempotency-Key",
        description="Reuse this UUID to recover the current folder or personal check after an identical request by the same actor for this operation. A changed request conflicts.",
    ),
]


SubmissionKey = Annotated[
    UUID | None,
    Header(
        alias="Idempotency-Key",
        description="Reuse this UUID for one identical request by the same actor in this organization and operation. A changed request conflicts. Location identifies the accepted version.",
    ),
]


def accepted(description: str) -> dict[int | str, dict[str, object]]:
    return {
        202: {
            "headers": {
                "Location": {
                    "description": description,
                    "schema": {"type": "string", "format": "uri-reference"},
                },
                "Retry-After": {
                    "description": "Seconds to wait before polling Location.",
                    "schema": {
                        "type": "integer",
                        "minimum": 1,
                        "example": POLL_SECONDS,
                    },
                },
            }
        }
    }


def track(response: Response, location: str) -> None:
    response.headers["Location"] = location
    response.headers["Retry-After"] = str(POLL_SECONDS)


def track_version(
    response: Response, org_id: UUID, document_id: UUID, number: int
) -> None:
    track(
        response,
        f"/api/v1/organizations/{org_id}/documents/{document_id}/versions/{number}/diagnostic",
    )


def submit_document(
    db: Db,
    org_id: UUID,
    user: User,
    response: Response,
    key: UUID | None,
    request: document_requests.Submission,
) -> s.Document:
    identity.limit("upload:" + str(user.id), 30)
    job = document_requests.submit(
        db, visibility(db, org_id, user, lock=True), key, request
    )
    track_version(response, org_id, job.document.id, job.version)
    return job.document


def track_check(
    response: Response, org_id: UUID, check: s.SearchCheck
) -> s.SearchCheck:
    track(response, f"/api/v1/organizations/{org_id}/search-checks/{check.id}")
    return check


class SelectionPage(s.Selection):
    offset: int = Field(default=0, ge=0, le=1_000_000)
    limit: int = Field(default=25, ge=1, le=100)


class PassagePage(SelectionPage):
    limit: int = Field(default=20, ge=1, le=20)


class QueuePage(SelectionPage):
    view: diagnostics.QueueFilter = "all"
    title: str = Field(default="", max_length=96)


def unique_scope(request: Request) -> None:
    # Multi-valued document_ids are intentional. Never let a repeated
    # scalar silently replace the requested scope with the last value.
    for name in (
        "branch_id",
        "team_id",
        "audience_root_id",
        "folder_id",
        "include_subfolders",
        "recursive",
        "common_only",
    ):
        if len(request.query_params.getlist(name)) > 1:
            raise Problem("invalid", 422)


@router.get("/embeddings")
def embedding_options(db: Db, user: User) -> s.EmbeddingOptions:
    identity.operator(user)
    return embeddings.options(db)


@router.put("/embeddings")
def choose_embedding(data: s.EmbeddingChoice, db: Db, user: User) -> s.EmbeddingOptions:
    identity.operator(user)
    return embeddings.options(db, data.model)


@router.get(org + "/folders")
def list_folders(
    org_id: UUID,
    db: Db,
    user: User,
    branch_id: UUID | None = None,
    team_id: UUID | None = None,
    roots: bool = False,
    parent_id: UUID | None = None,
    archived: bool = False,
    offset: Offset = 0,
    limit: Limit = 25,
) -> s.FolderPage:
    if team_id and branch_id:
        raise Problem("invalid", 422)
    return folders.folders(
        db,
        visibility(db, org_id, user, lock=True),
        s.Scope(branch_id=branch_id, team_id=team_id),
        archived,
        offset,
        limit,
        roots=roots,
        parent_id=parent_id,
    )


@router.get(org + "/folders/{folder_id}")
def folder_path(
    org_id: UUID,
    folder_id: UUID,
    db: Db,
    user: User,
    branch_id: UUID | None = None,
    team_id: UUID | None = None,
) -> s.FolderPath:
    if team_id and branch_id:
        raise Problem("invalid", 422)
    return folders.trail(
        db,
        visibility(db, org_id, user, lock=True),
        s.Selection(folder_id=folder_id, team_id=team_id, branch_id=branch_id),
    )


@router.post(org + "/folders", status_code=201)
def create_folder(
    org_id: UUID, data: s.FolderInput, db: Db, user: User, key: LibraryKey = None
) -> s.Folder:
    return library_requests.create_folder(
        db, visibility(db, org_id, user, lock=True), data, key
    )


@router.put(org + "/folders/{folder_id}")
def rename_folder(
    org_id: UUID, folder_id: UUID, data: s.FolderName, db: Db, user: User
) -> s.Folder:
    return folders.rename(
        db, visibility(db, org_id, user, lock=True), folder_id, data.name
    )


@router.delete(org + "/folders/{folder_id}")
def delete_folder(org_id: UUID, folder_id: UUID, db: Db, user: User) -> s.Done:
    folders.delete(db, visibility(db, org_id, user, lock=True), folder_id)
    return s.Done()


@router.get(org + "/library/tags", dependencies=[Depends(unique_scope)])
def list_tags(
    org_id: UUID,
    db: Db,
    user: User,
    filters: Annotated[SelectionPage, Query()],
) -> s.TagPage:
    return library.tags(
        db,
        visibility(db, org_id, user, lock=True),
        filters,
        filters.offset,
        filters.limit,
    )


@router.put(org + "/library/tags")
def update_tags(org_id: UUID, data: s.TagEdit, db: Db, user: User) -> s.Done:
    filing.edit_tags(db, visibility(db, org_id, user, lock=True), data)
    return s.Done()


@router.post(org + "/library/moves/preview")
def preview_transfer(org_id: UUID, data: s.Move, db: Db, user: User) -> s.MoveImpact:
    identity.limit("move:" + str(user.id), 60)
    return filing.transfer(db, visibility(db, org_id, user, lock=True), data)


@router.post(org + "/library/moves")
def move_resources(
    org_id: UUID,
    data: s.ConfirmMove,
    db: Db,
    user: User,
    key: Annotated[UUID | None, Header(alias="Idempotency-Key")] = None,
) -> s.MoveImpact:
    identity.limit("move:" + str(user.id), 60)
    return filing.transfer(db, visibility(db, org_id, user, lock=True), data, key)


@router.put(org + "/library/archive")
def update_archive(
    org_id: UUID,
    data: s.ArchiveChange,
    db: Db,
    user: User,
    key: Annotated[
        UUID | None,
        Header(
            alias="Idempotency-Key",
            description="Reuse this UUID for one archive or restore decision while the result remains accessible. Use a fresh key for a new decision.",
        ),
    ] = None,
) -> s.Done:
    identity.limit("archive:" + str(user.id), 30)
    archive_actions.change(db, visibility(db, org_id, user, lock=True), data, key)
    return s.Done()


@router.post(org + "/library/purges/preview")
def preview_purge(
    org_id: UUID, data: s.ResourceBatch, db: Db, user: User
) -> s.PurgeImpact:
    """Check an entire archived folder or 1–50 individually archived documents. Proof expires after ten minutes."""
    identity.limit("purge_preview:" + str(user.id), 30)
    _, impact = archive_actions.plan(db, visibility(db, org_id, user, lock=True), data)
    return impact


@router.post(org + "/library/purges")
def purge_archive(
    org_id: UUID,
    data: s.ConfirmPurge,
    db: Db,
    user: User,
    key: Annotated[
        UUID,
        Header(
            alias="Idempotency-Key",
            description="Replay the identical confirmation to recover acceptance without purging twice.",
        ),
    ],
) -> s.Done:
    """Permanently remove the confirmed archive and enqueue private file removal. Requires current read and contribution rights for every audience."""
    identity.limit("purge_confirm:" + str(user.id), 12)
    archive_actions.purge(db, visibility(db, org_id, user, lock=True), data, key)
    return s.Done()


batches = org + "/imports"
batch = batches + "/{batch_id}"


@router.get(org + "/import-limits")
def get_import_limits(org_id: UUID, db: Db, user: User) -> quotas.Storage:
    identity.authorize(db, user, org_id, "settings", lock=True)
    return quotas.usage(db, org_id)


@router.put(org + "/import-limits")
def set_import_limits(
    org_id: UUID, data: quotas.ImportLimits, db: Db, user: User
) -> quotas.Storage:
    identity.authorize(db, user, org_id, "settings", lock=True)
    return quotas.configure(db, org_id, data)


@router.get(batches)
def list_imports(
    org_id: UUID,
    db: Db,
    user: User,
    offset: Offset = 0,
    limit: Limit = 20,
    status: manifest.ImportFilter | None = None,
) -> manifest.ImportPage:
    return import_views.listing(
        db, visibility(db, org_id, user, lock=True), offset, limit, status
    )


@router.post(batches, status_code=201)
def create_import(
    org_id: UUID,
    data: manifest.Manifest,
    db: Db,
    user: User,
    key: Annotated[UUID | None, Header(alias="Idempotency-Key")] = None,
) -> manifest.BatchDetails:
    identity.limit("import:" + str(user.id), 20)
    return imports.prepare(db, visibility(db, org_id, user, lock=True), data, key=key)


@router.post(batches + "/archives", status_code=201)
def create_archive_import(
    org_id: UUID,
    data: manifest.ArchiveImport,
    db: Db,
    user: User,
    key: Annotated[UUID, Header(alias="Idempotency-Key")],
) -> manifest.BatchDetails:
    identity.limit("archive:" + str(user.id), 20)
    return imports.prepare(db, visibility(db, org_id, user, lock=True), data, key=key)


@router.put(batch + "/expand")
def expand_archive(
    org_id: UUID, batch_id: UUID, db: Db, user: User, key: ImportKey = None
) -> manifest.BatchDetails:
    identity.limit("expand:" + str(user.id), 12)
    return import_actions.expand(db, user, org_id, batch_id, key)


@router.post(batches + "/zip", status_code=201)
def import_zip(
    org_id: UUID,
    data: manifest.ZipImport,
    db: Db,
    user: User,
    key: Annotated[UUID | None, Header(alias="Idempotency-Key")] = None,
) -> manifest.BatchDetails:
    identity.limit("unpack:" + str(user.id), 6)
    folders.destination(db, visibility(db, org_id, user), data, data.folder_id)
    db.close()
    try:
        members = manifest.unpack(data)
    except Problem:
        with Session(engine) as check, check.begin():
            folders.destination(
                check, visibility(check, org_id, user, lock=True), data, data.folder_id
            )
        raise
    with Session(engine) as write, write.begin():
        return imports.prepare(
            write, visibility(write, org_id, user, lock=True), data, members, key=key
        )


@router.get(batch)
def get_import(
    org_id: UUID, batch_id: UUID, db: Db, user: User
) -> manifest.BatchDetails:
    return import_views.details(db, visibility(db, org_id, user, lock=True), batch_id)


@router.post(batch + "/preview")
def preview_import(
    org_id: UUID,
    batch_id: UUID,
    data: import_preview.ImportSelection,
    db: Db,
    user: User,
) -> import_preview.ImportPreview:
    identity.limit("preview-import:" + str(user.id), 30)
    return import_preview.preview(
        db, visibility(db, org_id, user, lock=True), batch_id, data
    )


@router.post(
    batch + "/commit",
    status_code=202,
    responses=accepted(
        "Current import batch. Check individual items for review, rejections and partial results."
    ),
)
def commit_import(
    org_id: UUID,
    batch_id: UUID,
    data: import_preview.ImportConfirmation,
    key: Annotated[UUID, Header(alias="Idempotency-Key")],
    db: Db,
    user: User,
    response: Response,
) -> manifest.BatchDetails:
    identity.limit("commit-import:" + str(user.id), 20)
    result = import_preview.commit(
        db, visibility(db, org_id, user, lock=True), batch_id, data, key
    )
    track(response, f"/api/v1/organizations/{org_id}/imports/{batch_id}")
    return result


@router.post(batch + "/items", status_code=201)
def add_import_items(
    org_id: UUID,
    batch_id: UUID,
    data: manifest.AddItems,
    db: Db,
    user: User,
    key: Annotated[UUID, Header(alias="Idempotency-Key")],
) -> manifest.BatchDetails:
    identity.limit("add-import-items:" + str(user.id), 60)
    return import_selection.append(
        db, visibility(db, org_id, user, lock=True), batch_id, data, key
    )


@router.delete(batch + "/items/{position}")
def remove_import_item(
    org_id: UUID,
    batch_id: UUID,
    position: Annotated[int, Path(ge=1, le=500)],
    db: Db,
    user: User,
) -> manifest.BatchDetails:
    identity.limit("remove-import-item:" + str(user.id), 600)
    return import_selection.remove(
        db, visibility(db, org_id, user, lock=True), batch_id, position
    )


@router.get(batch + "/items")
def list_import_items(
    org_id: UUID,
    batch_id: UUID,
    db: Db,
    user: User,
    view: import_reports.ReportView = "all",
    offset: Offset = 0,
    limit: Limit = 25,
) -> import_reports.ImportReport:
    return import_reports.report(
        db, visibility(db, org_id, user, lock=True), batch_id, view, offset, limit
    )


@router.get(batch + "/report.json")
def import_report_json(
    org_id: UUID,
    batch_id: UUID,
    db: Db,
    user: User,
    response: Response,
    view: import_reports.ReportView = "all",
) -> import_reports.ImportReport:
    identity.limit("report:" + str(user.id), 30)
    result = import_reports.report(
        db, visibility(db, org_id, user, lock=True), batch_id, view
    )
    response.headers["Content-Disposition"] = "attachment; filename=import.json"
    return result


@router.get(
    batch + "/report.csv",
    response_class=Response,
    responses={
        200: {
            "content": {"text/csv": {"schema": {"type": "string", "format": "binary"}}}
        }
    },
)
def import_report_csv(
    org_id: UUID,
    batch_id: UUID,
    db: Db,
    user: User,
    view: import_reports.ReportView = "all",
) -> Response:
    identity.limit("report:" + str(user.id), 30)
    result = import_reports.report(
        db, visibility(db, org_id, user, lock=True), batch_id, view
    )
    return Response(
        content=import_reports.as_csv(result),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=import.csv"},
    )


transfer = org + "/uploads/{upload_id}"


@router.put(batch + "/items/{position}/upload")
def start_upload(
    org_id: UUID,
    batch_id: UUID,
    position: Annotated[int, Path(ge=1, le=500)],
    db: Db,
    user: User,
    key: ImportKey = None,
) -> uploads.UploadStatus:
    identity.limit("start-upload:" + str(user.id), 600)
    return import_actions.start(
        db, visibility(db, org_id, user, lock=True), batch_id, position, key
    )


@router.get(transfer)
def read_upload(
    org_id: UUID, upload_id: UUID, db: Db, user: User
) -> uploads.UploadStatus:
    rights = visibility(db, org_id, user, lock=True)
    return uploads.status(db, rights, uploads.load(db, rights, upload_id))


@router.put(transfer + "/parts/{part}")
def upload_part(
    org_id: UUID,
    upload_id: UUID,
    part: Annotated[int, Path(ge=1, le=1024)],
    checksum: Annotated[str, Header(alias="X-Part-SHA256", pattern=r"^[a-f0-9]{64}$")],
    data: Annotated[
        bytes,
        Body(
            media_type="application/octet-stream",
            min_length=1,
            max_length=uploads.PART_SIZE,
            json_schema_extra={"format": "binary"},
        ),
    ],
    db: Db,
    user: User,
) -> uploads.UploadStatus:
    identity.limit("part:" + str(user.id), 1200)
    return uploads.receive(
        db, visibility(db, org_id, user, lock=True), upload_id, part, data, checksum
    )


@router.put(transfer + "/complete", response_model=uploads.UploadStatus)
def complete_upload(
    org_id: UUID, upload_id: UUID, db: Db, user: User, key: ImportKey = None
) -> uploads.UploadStatus | Response:
    identity.limit("complete-upload:" + str(user.id), 600)
    status = import_actions.complete(
        db, visibility(db, org_id, user, lock=True), upload_id, key
    )
    if status is None:
        return Response(
            content=s.Error(code="invalid_file").model_dump_json(),
            status_code=422,
            media_type="application/json",
        )
    return status


@router.delete(transfer)
def abandon_upload(org_id: UUID, upload_id: UUID, db: Db, user: User) -> s.Done:
    identity.limit("abandon-upload:" + str(user.id), 600)
    uploads.abandon(db, visibility(db, org_id, user, lock=True), upload_id)
    return s.Done()


@router.put(batch + "/items/{position}")
def submit_item(
    org_id: UUID,
    batch_id: UUID,
    position: Annotated[int, Path(ge=1, le=500)],
    data: manifest.Choice,
    db: Db,
    user: User,
    key: ImportKey = None,
) -> manifest.ImportItem:
    identity.limit("submit:" + str(user.id), 600)
    if data.action == "retry":
        identity.limit("upload:" + str(user.id), 30)
    return import_actions.submit(
        db, visibility(db, org_id, user, lock=True), batch_id, position, data, key
    )


@router.post(batch + "/cancel")
def cancel_import(
    org_id: UUID,
    batch_id: UUID,
    db: Db,
    user: User,
    include_processing: bool = False,
    key: ImportKey = None,
) -> manifest.BatchDetails:
    identity.limit("cancel-import:" + str(user.id), 60)
    return import_actions.cancel(
        db,
        visibility(db, org_id, user, lock=True),
        batch_id,
        key,
        include_processing=include_processing,
    )


@router.delete(batch)
def forget_import(org_id: UUID, batch_id: UUID, db: Db, user: User) -> s.Done:
    imports.forget(db, visibility(db, org_id, user, lock=True), batch_id)
    return s.Done()


@router.get(docs, dependencies=[Depends(unique_scope)])
def list_documents(
    org_id: UUID,
    db: Db,
    user: User,
    filters: Annotated[catalogue.DocumentFilters, Query()],
) -> s.Library:
    return catalogue.documents(db, visibility(db, org_id, user, lock=True), filters)


@router.get(org + "/library/facets", dependencies=[Depends(unique_scope)])
def list_facets(
    org_id: UUID,
    db: Db,
    user: User,
    filters: Annotated[catalogue.FacetFilters, Query()],
) -> catalogue.FacetPage:
    return catalogue.choices(db, visibility(db, org_id, user, lock=True), filters)


@router.get(doc + "/access")
def document_access(
    org_id: UUID, document_id: UUID, db: Db, user: User
) -> catalogue.DocumentAccess:
    return catalogue.access(db, visibility(db, org_id, user, lock=True), document_id)


@router.put(doc + "/language")
def set_document_language(
    org_id: UUID,
    document_id: UUID,
    data: catalogue.DocumentLanguage,
    db: Db,
    user: User,
) -> catalogue.DocumentAccess:
    return catalogue.declare(
        db, visibility(db, org_id, user, lock=True), document_id, data
    )


@router.post(docs, status_code=202, responses=accepted(DIAGNOSTIC_TRACKING))
def upload_document(
    org_id: UUID,
    response: Response,
    data: s.Publication,
    db: Db,
    user: User,
    key: SubmissionKey = None,
) -> s.Document:
    return submit_document(db, org_id, user, response, key, data)


@router.get(doc)
def get_document(org_id: UUID, document_id: UUID, db: Db, user: User) -> s.Document:
    return library.document(db, visibility(db, org_id, user, lock=True), document_id)


@router.put(doc)
def rename_document(
    org_id: UUID, document_id: UUID, data: s.Title, db: Db, user: User
) -> s.Document:
    rights = visibility(db, org_id, user, lock=True)
    library.document(db, rights, document_id, edit=True)
    db.execute(
        text(
            "UPDATE documents SET title=:title,updated=now() WHERE org_id=:org AND id=:doc"
        ),
        {"org": org_id, "doc": document_id, "title": data.title},
    )
    return library.document(db, rights, document_id)


@router.delete(doc)
def delete_document(
    org_id: UUID,
    document_id: UUID,
    db: Db,
    user: User,
    expired_revision: Annotated[int | None, Query(ge=1, le=2147483647)] = None,
) -> s.Done:
    rights = visibility(db, org_id, user, lock=True)
    if expired_revision is not None:
        maintenance.allow_expired_removal(db, rights, document_id, expired_revision)
    else:
        library.document(db, rights, document_id, edit=True)
    db.execute(
        text("DELETE FROM documents WHERE org_id=:org AND id=:doc"),
        {"org": org_id, "doc": document_id},
    )
    return s.Done()


@router.get(doc + "/versions")
def list_versions(
    org_id: UUID,
    document_id: UUID,
    db: Db,
    user: User,
    offset: Offset = 0,
    limit: Limit = 25,
    include_notes: bool = False,
) -> list[s.Version]:
    item = library.document(db, visibility(db, org_id, user, lock=True), document_id)
    rows = db.execute(
        text(
            """SELECT number,created,format,size,state,error,excluded_pages,preview_only,
            (:notes AND change_note IS NOT NULL) AS has_note,
            CASE WHEN restored_from>=first_visible THEN restored_from END AS restored_from,
            passage_count,reused_count,ocr_count,corrected_count FROM versions v JOIN documents d ON
            (d.org_id,d.id)=(v.org_id,v.document_id)
       WHERE v.org_id=:org AND document_id=:doc AND number>=first_visible AND """
            + CURRENT
            + " ORDER BY number DESC LIMIT :limit OFFSET :offset"
        ),
        {
            "org": org_id,
            "doc": document_id,
            "limit": limit,
            "offset": offset,
            "notes": item.editable and include_notes,
        },
    )
    return [
        library.version_for(item, s.Version.model_validate(row))
        for row in rows.mappings()
    ]


@router.get(doc + "/versions/{version}/note")
def read_version_note(
    org_id: UUID, document_id: UUID, version: VersionNumber, db: Db, user: User
) -> version_notes.VersionNote:
    return version_notes.read(
        db, visibility(db, org_id, user, lock=True), document_id, version
    )


@router.put(doc + "/versions/{version}/note")
def update_version_note(
    org_id: UUID,
    document_id: UUID,
    version: VersionNumber,
    data: version_notes.VersionNote,
    db: Db,
    user: User,
) -> version_notes.VersionNote:
    return version_notes.update(
        db, visibility(db, org_id, user, lock=True), document_id, version, data
    )


@router.get(doc + "/versions/{version}/compare")
def compare_versions(
    org_id: UUID,
    document_id: UUID,
    version: VersionNumber,
    against: Annotated[int, Query(ge=1, le=2147483647)],
    db: Db,
    user: User,
    changes_only: bool = True,
    offset: Offset = 0,
    limit: Limit = 25,
) -> s.VersionComparison:
    identity.limit("compare:" + str(user.id), 60)
    return versioning.compare(
        db,
        visibility(db, org_id, user, lock=True),
        document_id,
        version,
        against,
        changes_only,
        offset,
        limit,
    )


@router.post(
    doc + "/versions/{version}/review-copy",
    status_code=202,
    responses=accepted(DIAGNOSTIC_TRACKING),
)
def open_review_copy(
    org_id: UUID,
    document_id: UUID,
    version: VersionNumber,
    data: s.RestoreVersion,
    key: Annotated[UUID, Header(alias="Idempotency-Key")],
    db: Db,
    user: User,
    response: Response,
) -> s.ReviewCopy:
    identity.limit("upload:" + str(user.id), 30)
    job = versioning.open_review(
        db,
        visibility(db, org_id, user, lock=True),
        document_id,
        version,
        data.expected_latest,
        key,
    )
    track_version(response, org_id, document_id, job.version)
    return job


@router.post(
    doc + "/versions/{version}/restore",
    status_code=202,
    responses=accepted(DIAGNOSTIC_TRACKING),
)
def restore_version(
    org_id: UUID,
    response: Response,
    document_id: UUID,
    version: VersionNumber,
    data: s.RestoreVersion,
    db: Db,
    user: User,
    key: SubmissionKey = None,
) -> s.Document:
    return submit_document(
        db,
        org_id,
        user,
        response,
        key,
        document_requests.Restore(document_id, version, data.expected_latest),
    )


@router.post(
    doc + "/versions", status_code=202, responses=accepted(DIAGNOSTIC_TRACKING)
)
def replace_document(
    org_id: UUID,
    response: Response,
    document_id: UUID,
    data: s.Upload,
    db: Db,
    user: User,
    key: SubmissionKey = None,
) -> s.Document:
    return submit_document(
        db, org_id, user, response, key, document_requests.Replace(document_id, data)
    )


@router.post(doc + "/retry", status_code=202, responses=accepted(DIAGNOSTIC_TRACKING))
def retry_index(
    org_id: UUID,
    response: Response,
    document_id: UUID,
    db: Db,
    user: User,
    expected_latest: Annotated[int | None, Query(ge=1, le=2147483647)] = None,
    key: SubmissionKey = None,
) -> s.Document:
    return submit_document(
        db,
        org_id,
        user,
        response,
        key,
        document_requests.Retry(document_id, expected_latest),
    )


COVERAGE_HEADER = {
    "X-Excluded-Pages": {
        "description": "Comma-separated physical pages excluded from the transcription, if partial. The original still includes them.",
        "schema": {"type": "string"},
    }
}


def coverage_headers(excluded: list[int]) -> dict[str, str]:
    return {"X-Excluded-Pages": ",".join(map(str, excluded))} if excluded else {}


@router.get(
    doc + "/versions/{version}/file",
    response_class=Response,
    responses={
        200: {
            "headers": COVERAGE_HEADER,
            "content": {
                "application/octet-stream": {
                    "schema": {"type": "string", "format": "binary"}
                }
            },
        }
    },
)
def download(
    org_id: UUID,
    document_id: UUID,
    version: int,
    db: Db,
    user: User,
    original: Annotated[
        bool,
        Query(
            description="Request original bytes for formats added after V1. Otherwise these formats download as UTF-8 passages."
        ),
    ] = False,
) -> Response:
    identity.limit("download:" + str(user.id), 60)
    filename, size, blocks, excluded = library.stream(
        db, user, org_id, document_id, version, original_file=original
    )
    return StreamingResponse(
        content=blocks,
        media_type="application/octet-stream",
        headers={
            **coverage_headers(excluded),
            "Content-Length": str(size),
            "Content-Disposition": "attachment; filename*=UTF-8''"
            + quote(filename, safe=""),
        },
    )


@router.get(doc + "/passages", dependencies=[Depends(unique_scope)])
def preview_document(
    org_id: UUID,
    document_id: UUID,
    db: Db,
    user: User,
    filters: Annotated[PassagePage, Query()],
) -> list[s.Passage]:
    """Read up to 20 published passages within the optional search selection."""
    return library.passages(
        db,
        visibility(db, org_id, user, lock=True),
        document_id,
        filters,
        filters.offset,
        filters.limit,
    )


@router.get(org + "/citations/{passage_id}")
def get_citation(org_id: UUID, passage_id: UUID, db: Db, user: User) -> s.Passage:
    return library.citation(db, visibility(db, org_id, user, lock=True), passage_id)


@router.get(org + "/citations/{passage_id}/section")
def cited_section(
    org_id: UUID, passage_id: UUID, db: Db, user: User
) -> section_context.CitedSection:
    identity.limit("cited_section:" + str(user.id), 90)
    return section_context.read(db, visibility(db, org_id, user, lock=True), passage_id)


@router.post(org + "/citations/{passage_id}/references")
def cited_references(
    org_id: UUID,
    passage_id: UUID,
    data: s.Selection,
    db: Db,
    user: User,
    offset: Offset = 0,
) -> article_links.LinkedPassages:
    identity.limit("cited_references:" + str(user.id), 90)
    return dita_links.follow(
        db, visibility(db, org_id, user, lock=True), passage_id, data, offset
    )


@router.get(org + "/citations/{passage_id}/row")
def cited_row(
    org_id: UUID,
    passage_id: UUID,
    db: Db,
    user: User,
    offset: Annotated[
        int | None,
        Query(
            ge=0, le=1200, description="Omit to open the page containing the citation."
        ),
    ] = None,
    limit: Annotated[int, Query(ge=1, le=20)] = 5,
) -> sheet_context.CitedRow:
    identity.limit("cited_row:" + str(user.id), 90)
    return sheet_context.read(
        db, visibility(db, org_id, user, lock=True), passage_id, offset, limit
    )


@router.post(org + "/search")
def search(org_id: UUID, data: s.Search, db: Db, user: User) -> list[s.Passage]:
    identity.limit("search:" + str(user.id), 30)
    db.close()
    with Session(engine) as work:
        result = retrieval.interactive(work, visibility(work, org_id, user), user, data)
        retrieval.verify(
            work,
            visibility(work, org_id, user, lock=True),
            data,
            {(p.document_id, p.version) for p in result},
        )
        return result


checks = org + "/search-checks"


@router.get(checks)
def list_search_checks(
    org_id: UUID,
    db: Db,
    user: User,
    document_id: UUID | None = None,
    offset: Offset = 0,
    limit: Limit = 20,
) -> s.CheckPage:
    rights = visibility(db, org_id, user, lock=True)
    if document_id is not None:
        library.document(db, rights, document_id, edit=True)
    items = probes.available(db, rights, doc=document_id)
    return s.CheckPage(total=len(items), items=items[offset : offset + limit])


@router.get(checks + "/{check_id}")
def get_search_check(org_id: UUID, check_id: UUID, db: Db, user: User) -> s.SearchCheck:
    return probes.get(db, visibility(db, org_id, user, lock=True), check_id)


@router.post(checks, status_code=202, responses=accepted(CHECK_TRACKING))
def create_search_check(
    org_id: UUID,
    data: s.CheckInput,
    response: Response,
    db: Db,
    user: User,
    key: LibraryKey = None,
) -> s.SearchCheck:
    identity.limit("probe:" + str(user.id), 15)
    return track_check(
        response,
        org_id,
        library_requests.check(db, visibility(db, org_id, user, lock=True), data, key),
    )


@router.post(
    checks + "/{check_id}/runs", status_code=202, responses=accepted(CHECK_TRACKING)
)
def run_search_check(
    org_id: UUID,
    check_id: UUID,
    response: Response,
    db: Db,
    user: User,
    key: LibraryKey = None,
) -> s.SearchCheck:
    identity.limit("probe:" + str(user.id), 15)
    return track_check(
        response,
        org_id,
        library_requests.check(
            db, visibility(db, org_id, user, lock=True), check_id, key
        ),
    )


@router.delete(checks + "/{check_id}")
def delete_search_check(org_id: UUID, check_id: UUID, db: Db, user: User) -> s.Done:
    probes.remove(db, visibility(db, org_id, user, lock=True), check_id)
    return s.Done()


research = org + "/research/{run_id}"


@router.get(research)
def get_research(org_id: UUID, run_id: UUID, db: Db, user: User) -> s.ResearchRun:
    return research_store.read(db, org_id, user, run_id)


@router.post(research + "/cancel")
def cancel_research(org_id: UUID, run_id: UUID, db: Db, user: User) -> s.ResearchRun:
    return research_store.read(db, org_id, user, run_id, cancel=True)


tracking = accepted(
    "Poll until completed, partial, clarification, cancelled or failed. Only the requesting member can read the run."
)
tracking[202]["model"] = s.ResearchRun


@router.post(org + "/answers", response_model=s.Transcript, responses=tracking)
def ask(
    org_id: UUID,
    data: s.Ask,
    db: Db,
    user: User,
    key: Annotated[
        UUID | None,
        Header(
            alias="Idempotency-Key",
            description="Reuse this UUID to recover the same visible turn for this member and organization. A different question, conversation or selection conflicts. While the first request is running, retry later with this key.",
        ),
    ] = None,
) -> s.Transcript | Response:
    identity.limit("ask:" + str(user.id), 15)
    db.close()
    with Session(engine) as work:
        result = assistant.answer_question(work, org_id, user, data, key)
        if isinstance(result, s.ResearchRun):
            accepted_run = Response(
                result.model_dump_json(), status_code=202, media_type="application/json"
            )
            track(
                accepted_run,
                f"/api/v1/organizations/{org_id}/research/{result.journal.id}",
            )
            return accepted_run
        return result


@router.get(chats)
def list_conversations(
    org_id: UUID, db: Db, user: User, offset: Offset = 0, limit: Limit = 25
) -> list[s.Conversation]:
    return conversations.history(
        db, visibility(db, org_id, user, lock=True), offset, limit
    )


@router.get(chats + "/{conversation_id}")
def get_conversation(
    org_id: UUID, conversation_id: UUID, db: Db, user: User
) -> s.Transcript:
    return conversations.transcript(
        db, visibility(db, org_id, user, lock=True), conversation_id
    )


@router.delete(chats + "/{conversation_id}")
def delete_conversation(
    org_id: UUID, conversation_id: UUID, db: Db, user: User
) -> s.Done:
    visibility(db, org_id, user, lock=True)
    if not db.scalar(
        text("""DELETE FROM conversations WHERE org_id=:org AND id=:conversation
                   AND user_id=:user RETURNING id"""),
        {"org": org_id, "conversation": conversation_id, "user": user.id},
    ):
        raise Problem()
    return s.Done()


@router.put(org + "/providers/{purpose}")
def connect_provider(
    org_id: UUID, purpose: s.Purpose, data: s.Connection, db: Db, user: User
) -> s.Done:
    identity.authorize(db, user, org_id, "settings", lock=True)
    providers.save(db, org_id, purpose, data.provider, data.key)
    return s.Done()


@router.delete(org + "/providers/{purpose}")
def disconnect_provider(
    org_id: UUID, purpose: s.Purpose, provider: s.Name, db: Db, user: User
) -> s.Done:
    identity.authorize(db, user, org_id, "settings", lock=True)
    providers.remove(db, org_id, purpose, provider)
    return s.Done()


@router.post(org + "/providers/{purpose}/models")
def provider_models(
    org_id: UUID, purpose: s.Purpose, data: s.ProviderName, db: Db, user: User
) -> s.AvailableModels:
    return provider_checks.models(db, org_id, user, purpose, data.provider)


@router.post(org + "/providers/{purpose}/test")
def test_provider(
    org_id: UUID, purpose: s.Purpose, data: s.ModelSelection, db: Db, user: User
) -> s.Done:
    provider_checks.test(db, org_id, user, purpose, data)
    return s.Done()


@router.get(org + "/embeddings")
def organization_index(org_id: UUID, db: Db, user: User) -> s.OrganizationIndex:
    identity.authorize(db, user, org_id, "settings")
    return index_changes.settings(db, org_id)


@router.put(org + "/embeddings")
def change_index(
    org_id: UUID, data: s.IndexChange, db: Db, user: User
) -> s.OrganizationIndex:
    identity.authorize(db, user, org_id, "settings", lock=True)
    if data.reindex:
        identity.limit("reindex:" + str(org_id), 6)
    return index_changes.choose(db, org_id, user.id, data)


@router.delete(org + "/embeddings/job")
def cancel_index(org_id: UUID, db: Db, user: User) -> s.OrganizationIndex:
    identity.authorize(db, user, org_id, "settings", lock=True)
    index_changes.cancel(db, org_id)
    return index_changes.settings(db, org_id)


@router.get(org + "/capture")
def get_capture(org_id: UUID, db: Db, user: User) -> CaptureSettings:
    identity.authorize(db, user, org_id, "settings", lock=True)
    return review.settings(db, org_id)


@router.put(org + "/capture")
def set_capture(
    org_id: UUID, data: CaptureSettings, db: Db, user: User
) -> CaptureSettings:
    identity.authorize(db, user, org_id, "settings", lock=True)
    return review.configure(db, org_id, data)


recognitions = doc + "/versions/{version}/recognitions"


@router.post(
    recognitions,
    status_code=202,
    responses=accepted(
        "Private recognition. Poll while pending and review a ready result before applying it."
    ),
)
def start_recognition(
    org_id: UUID,
    document_id: UUID,
    version: VersionNumber,
    data: recognition.RecognitionRequest,
    key: Annotated[UUID, Header(alias="Idempotency-Key")],
    db: Db,
    user: User,
    response: Response,
) -> recognition.RecognitionReceipt:
    identity.limit("start-recognition:" + str(user.id), 15)
    result = recognition.start(
        db, visibility(db, org_id, user, lock=True), document_id, version, data, key
    )
    track(
        response,
        f"/api/v1/organizations/{org_id}/documents/{document_id}/versions/{version}/recognitions/{result.id}",
    )
    return result


@router.get(recognitions + "/{run_id}")
def compare_recognition(
    org_id: UUID,
    document_id: UUID,
    version: VersionNumber,
    run_id: UUID,
    db: Db,
    user: User,
    page: Annotated[int | None, Query(ge=1, le=300)] = None,
) -> recognition.RecognitionComparison:
    return recognition.compare(
        db, visibility(db, org_id, user, lock=True), document_id, version, run_id, page
    )


@router.put(recognitions + "/{run_id}/decision")
def decide_recognition(
    org_id: UUID,
    document_id: UUID,
    version: VersionNumber,
    run_id: UUID,
    data: recognition.RecognitionDecision,
    key: Annotated[UUID, Header(alias="Idempotency-Key")],
    db: Db,
    user: User,
) -> recognition.RecognitionReceipt:
    identity.limit("decide-recognition:" + str(user.id), 30)
    return recognition.decide(
        db,
        visibility(db, org_id, user, lock=True),
        document_id,
        version,
        run_id,
        data,
        key,
    )


@router.get(doc + "/versions/{version}/corrections")
def list_corrections(
    org_id: UUID,
    document_id: UUID,
    version: VersionNumber,
    db: Db,
    user: User,
    position: Annotated[int | None, Query(ge=1, le=1200)] = None,
    offset: Offset = 0,
    limit: Annotated[int, Query(ge=1, le=20)] = 20,
) -> corrections.CorrectionPage:
    return corrections.history(
        db,
        visibility(db, org_id, user, lock=True),
        document_id,
        version,
        position,
        offset,
        limit,
    )


@router.get(doc + "/versions/{version}/review")
def read_review(
    org_id: UUID,
    document_id: UUID,
    version: VersionNumber,
    db: Db,
    user: User,
    offset: Offset = 0,
    limit: Limit = 20,
) -> s.ReviewPage:
    return review.inspect(
        db, visibility(db, org_id, user, lock=True), document_id, version, offset, limit
    )


@router.post(doc + "/versions/{version}/review")
def submit_review(
    org_id: UUID,
    document_id: UUID,
    version: VersionNumber,
    data: s.ReviewAction,
    db: Db,
    user: User,
    key: DecisionKey = None,
) -> s.Document:
    identity.limit("review:" + str(user.id), 90)
    return document_requests.submit(
        db,
        visibility(db, org_id, user, lock=True),
        key,
        document_requests.Decision(document_id, version, data),
    ).document


PNG: dict[int | str, dict[str, object]] = {
    200: {"content": {"image/png": {"schema": {"type": "string", "format": "binary"}}}}
}
REGION_PNG: dict[int | str, dict[str, object]] = {
    200: {**PNG[200], "headers": COVERAGE_HEADER}
}


@router.get(
    recognitions + "/{run_id}/pages/{page}/original",
    response_class=Response,
    responses=REGION_PNG,
)
def recognition_original(
    org_id: UUID,
    document_id: UUID,
    version: VersionNumber,
    run_id: UUID,
    page: Annotated[int, Path(ge=1, le=300)],
    db: Db,
    user: User,
) -> Response:
    identity.limit("region:" + str(user.id), 60)
    data, excluded = recognition.original(
        db, user, org_id, document_id, version, run_id, page
    )
    return Response(
        content=data, media_type="image/png", headers=coverage_headers(excluded)
    )


@router.get(
    doc + "/versions/{version}/corrections/{revision}/region",
    response_class=Response,
    responses=REGION_PNG,
)
def correction_region(
    org_id: UUID,
    document_id: UUID,
    version: VersionNumber,
    revision: Annotated[int, Path(ge=2, le=2147483647)],
    db: Db,
    user: User,
) -> Response:
    identity.limit("region:" + str(user.id), 60)
    data, excluded = corrections.region(
        db, user, org_id, document_id, version, revision
    )
    return Response(
        content=data, media_type="image/png", headers=coverage_headers(excluded)
    )


@router.get(
    doc + "/versions/{version}/regions/{position}",
    response_class=Response,
    responses=REGION_PNG,
)
def show_region(
    org_id: UUID,
    document_id: UUID,
    version: VersionNumber,
    position: Annotated[int, Path(ge=1, le=1200)],
    db: Db,
    user: User,
    enhanced: Annotated[
        bool,
        Query(
            description="Render the recorded scan adjustments. Defaults to the unmodified region. Unavailable adjustments return 404."
        ),
    ] = False,
) -> Response:
    identity.limit("region:" + str(user.id), 60)
    data, excluded = review.preview(
        db, user, org_id, document_id, version, position, enhanced=enhanced
    )
    return Response(
        content=data, media_type="image/png", headers=coverage_headers(excluded)
    )


drafts = org + "/article-drafts"
draft = drafts + "/{draft_id}"
article = doc + "/versions/{version}/article"
ImageDigest = Annotated[str, Path(pattern=r"^[a-f0-9]{64}$")]
DraftNumber = Annotated[int, Query(ge=1, le=2147483647)]


@router.get(doc + "/article-link")
def document_reference(
    org_id: UUID, document_id: UUID, db: Db, user: User
) -> article_links.ArticleReference:
    return article_links.reference(
        db, visibility(db, org_id, user, lock=True), document_id
    )


@router.get(org + "/article-links/{reference}")
def resolve_reference(
    org_id: UUID,
    reference: UUID,
    db: Db,
    user: User,
    offset: Offset = 0,
    limit: Limit = 10,
) -> article_links.LinkedPassages:
    identity.limit("article-link:" + str(user.id), 90)
    return article_links.resolve(
        db, visibility(db, org_id, user, lock=True), reference, offset, limit
    )


@router.get(org + "/article-templates")
def list_article_templates(
    org_id: UUID, language: s.Language, db: Db, user: User
) -> list[article_templates.ArticleTemplate]:
    return article_templates.templates(
        visibility(db, org_id, user, lock=True), language
    )


@router.post(org + "/article-paste")
def parse_article_paste(
    org_id: UUID, data: article_paste.Clipboard, db: Db, user: User
) -> article_paste.PasteResult:
    identity.limit("paste:" + str(user.id), 30)
    visibility(db, org_id, user).require_contributor()
    db.close()
    converted = articles.convert_clipboard(data)
    with Session(engine) as check, check.begin():
        visibility(check, org_id, user, lock=True).require_contributor()
        return converted


@router.get(drafts)
def list_drafts(
    org_id: UUID, db: Db, user: User, offset: Offset = 0, limit: Limit = 25
) -> articles.DraftPage:
    return articles.listing(db, visibility(db, org_id, user, lock=True), offset, limit)


@router.post(drafts, status_code=201)
def create_draft(
    org_id: UUID,
    data: articles.ArticleStart,
    db: Db,
    user: User,
    key: Annotated[UUID | None, Header(alias="Idempotency-Key")] = None,
) -> articles.ArticleDraft:
    identity.limit("draft:" + str(user.id), 30)
    folders.destination(db, visibility(db, org_id, user), data, data.folder_id)
    db.close()
    blocks = articles.layout(data.markdown)
    with Session(engine) as write, write.begin():
        return articles.start(
            write,
            visibility(write, org_id, user, lock=True),
            data,
            blocks=blocks,
            key=key,
        )


@router.post(
    drafts + "/markdown",
    status_code=201,
    openapi_extra=editor_forms.contract(article_files.MarkdownFile),
)
def import_markdown(
    org_id: UUID,
    request: Request,
    body: Annotated[article_files.MarkdownUpload | SkipJsonSchema[StrictBytes], Body()],
    key: Annotated[UUID, Header(alias="Idempotency-Key")],
    db: Db,
    user: User,
) -> articles.ArticleDraft:
    identity.limit("draft:" + str(user.id), 30)
    data = (
        editor_forms.read(
            article_files.MarkdownFile,
            request.headers.get("content-type", ""),
            body,
            INLINE_SIZE,
        )
        if isinstance(body, bytes)
        else body
    )
    imported = article_files.parse(db, visibility(db, org_id, user), data)
    with Session(engine) as write, write.begin():
        return article_files.create(
            write, visibility(write, org_id, user, lock=True), data, imported, key
        )


@router.get(
    draft + "/markdown",
    response_class=Response,
    responses={
        200: {
            "content": {
                "text/markdown": {"schema": {"type": "string", "format": "binary"}}
            }
        }
    },
)
def export_markdown(
    org_id: UUID,
    draft_id: UUID,
    revision: Annotated[int, Query(ge=1, le=2147483647)],
    db: Db,
    user: User,
) -> Response:
    identity.limit("export:" + str(user.id), 30)
    snapshot, raw, _ = articles.prepare(
        db, visibility(db, org_id, user), draft_id, revision
    )
    with Session(engine) as check, check.begin():
        current = articles.read(
            check, visibility(check, org_id, user, lock=True), draft_id, revision
        )
        if current != snapshot:
            raise Problem("draft_outdated", 409)
        return Response(
            content=raw,
            media_type="text/markdown",
            headers={
                "Content-Disposition": "attachment; filename*=UTF-8''"
                + quote(current.title + ".md", safe="")
            },
        )


@router.get(draft)
def read_draft(
    org_id: UUID, draft_id: UUID, db: Db, user: User
) -> articles.ArticleDraft:
    return articles.read(db, visibility(db, org_id, user, lock=True), draft_id)


@router.put(draft)
def save_draft(
    org_id: UUID, draft_id: UUID, data: articles.DraftUpdate, db: Db, user: User
) -> articles.ArticleDraft:
    identity.limit("save:" + str(user.id), 120)
    snapshot = articles.read(db, visibility(db, org_id, user), draft_id)
    if data.revision > snapshot.revision:
        raise Problem("draft_conflict", 409)
    db.close()
    blocks = articles.layout(data.markdown, snapshot)
    with Session(engine) as write, write.begin():
        return articles.save(
            write, visibility(write, org_id, user, lock=True), draft_id, data, blocks
        )


@router.post(draft + "/comparison")
def compare_draft(
    org_id: UUID, draft_id: UUID, data: articles.DraftUpdate, db: Db, user: User
) -> draft_comparison.DraftComparison:
    identity.limit("save:" + str(user.id), 120)
    return draft_comparison.compare(
        db, visibility(db, org_id, user, lock=True), draft_id, data
    )


@router.get(draft + "/publication-comparison")
def compare_publication(
    org_id: UUID,
    draft_id: UUID,
    revision: Annotated[int, Query(ge=1, le=2147483647)],
    db: Db,
    user: User,
) -> draft_comparison.PublicationComparison:
    identity.limit("compare-publication:" + str(user.id), 60)
    snapshot = draft_comparison.before_publication(
        db, visibility(db, org_id, user, lock=True), draft_id, revision
    )
    db.close()
    result = draft_comparison.compare_publication(snapshot)
    with Session(engine) as check, check.begin():
        current = draft_comparison.before_publication(
            check, visibility(check, org_id, user, lock=True), draft_id, revision
        )
        if current != snapshot:
            raise Problem("draft_outdated", 409)
        return result


@router.post(draft + "/copies", status_code=201)
def copy_draft(
    org_id: UUID,
    draft_id: UUID,
    data: articles.DraftUpdate,
    db: Db,
    user: User,
    key: Annotated[UUID, Header(alias="Idempotency-Key")],
) -> articles.ArticleDraft:
    identity.limit("draft:" + str(user.id), 30)
    articles.read(db, visibility(db, org_id, user), draft_id)
    db.close()
    blocks = articles.layout(data.markdown)
    with Session(engine) as write, write.begin():
        return draft_comparison.copy(
            write,
            visibility(write, org_id, user, lock=True),
            draft_id,
            data,
            key,
            blocks,
        )


attachments = draft + "/attachments"
slot = attachments + "/{attachment_id}"
file_ref = org + "/article-attachments/{attachment_id}"


@router.post(attachments, status_code=201)
def declare_attachment(
    org_id: UUID,
    draft_id: UUID,
    data: article_attachments.Declaration,
    key: Annotated[UUID, Header(alias="Idempotency-Key")],
    db: Db,
    user: User,
) -> article_attachments.Status:
    identity.limit("reserve-attachment:" + str(user.id), 30)
    return article_attachments.declare(
        db, visibility(db, org_id, user, lock=True), draft_id, data, key
    )


@router.get(slot)
def attachment_status(
    org_id: UUID, draft_id: UUID, attachment_id: UUID, db: Db, user: User
) -> article_attachments.Status:
    identity.limit("attachment-status:" + str(user.id), 240)
    return article_attachments.status(
        db, visibility(db, org_id, user, lock=True), draft_id, attachment_id
    )


@router.put(
    slot + "/file",
    status_code=202,
    responses=accepted(
        "Private attachment status. Poll while pending or checking. Stop on ready, review or failed."
    ),
)
def upload_attachment(
    org_id: UUID,
    draft_id: UUID,
    attachment_id: UUID,
    revision: DraftNumber,
    response: Response,
    data: Annotated[
        bytes,
        Body(
            media_type="application/octet-stream",
            min_length=1,
            max_length=8388608,
            json_schema_extra={"format": "binary"},
        ),
    ],
    db: Db,
    user: User,
    key: EditorKey = None,
) -> article_attachments.Status:
    identity.limit("upload-attachment:" + str(user.id), 30)
    track(
        response,
        f"/api/v1/organizations/{org_id}/article-drafts/{draft_id}/attachments/{attachment_id}",
    )
    return article_attachments.receive(
        db,
        visibility(db, org_id, user, lock=True),
        draft_id,
        attachment_id,
        revision,
        data,
        key,
    )


@router.post(slot + "/approve")
def approve_attachment(
    org_id: UUID,
    draft_id: UUID,
    attachment_id: UUID,
    data: articles.DraftRevision,
    key: Annotated[UUID, Header(alias="Idempotency-Key")],
    db: Db,
    user: User,
) -> article_attachments.Status:
    identity.limit("approve-attachment:" + str(user.id), 30)
    return article_attachments.approve(
        db,
        visibility(db, org_id, user, lock=True),
        draft_id,
        attachment_id,
        data.revision,
        key,
    )


@router.delete(slot)
def remove_attachment(
    org_id: UUID,
    draft_id: UUID,
    attachment_id: UUID,
    revision: DraftNumber,
    db: Db,
    user: User,
) -> articles.ArticleDraft:
    identity.limit("remove-attachment:" + str(user.id), 30)
    return article_attachments.remove(
        db, visibility(db, org_id, user, lock=True), draft_id, attachment_id, revision
    )


@router.get(file_ref)
def preview_attachment(
    org_id: UUID,
    attachment_id: UUID,
    target: Annotated[article_attachments.Selection, Query()],
    db: Db,
    user: User,
) -> article_attachments.AttachmentPreview:
    identity.limit("preview-attachment:" + str(user.id), 90)
    return article_attachments.preview(
        db, visibility(db, org_id, user, lock=True), target, attachment_id
    )


@router.get(
    file_ref + "/file",
    response_class=Response,
    responses={
        200: {
            "content": {
                "application/octet-stream": {
                    "schema": {"type": "string", "format": "binary"}
                }
            }
        }
    },
)
def download_attachment(
    org_id: UUID,
    attachment_id: UUID,
    target: Annotated[article_attachments.Target, Query()],
    db: Db,
    user: User,
) -> Response:
    identity.limit("download-attachment:" + str(user.id), 30)
    item, raw = article_attachments.read(
        db,
        visibility(db, org_id, user, lock=True),
        target,
        attachment_id,
        original=True,
    )
    return Response(
        content=raw,
        media_type="application/octet-stream",
        headers={
            "Content-Disposition": "attachment; filename*=UTF-8''"
            + quote(item.filename, safe="")
        },
    )


reviews = org + "/article-reviews"
review_path = reviews + "/{review_id}"


@router.get(draft + "/reviewers")
def list_reviewers(
    org_id: UUID,
    draft_id: UUID,
    revision: DraftNumber,
    db: Db,
    user: User,
    name: Annotated[str, Query(max_length=96)] = "",
    offset: Offset = 0,
    limit: Limit = 20,
) -> maintenance.Candidates:
    return article_reviews.candidates(
        db,
        visibility(db, org_id, user, lock=True),
        draft_id,
        revision,
        name,
        offset,
        limit,
    )


@router.post(draft + "/reviews", status_code=201)
def request_review(
    org_id: UUID,
    draft_id: UUID,
    data: article_reviews.ReviewRequest,
    key: Annotated[UUID, Header(alias="Idempotency-Key")],
    db: Db,
    user: User,
) -> article_reviews.ReviewSummary:
    identity.limit("invite-review:" + str(user.id), 30)
    rights = visibility(db, org_id, user, lock=True)
    prior = article_reviews.replay(db, rights, draft_id, data, key)
    if prior:
        return prior
    article_reviews.eligible(db, rights, draft_id, data)
    snapshot, _, _ = articles.prepare(db, rights, draft_id, data.revision)
    with Session(engine) as write, write.begin():
        return article_reviews.invite(
            write, visibility(write, org_id, user, lock=True), snapshot, data, key
        )


@router.get(reviews)
def list_reviews(
    org_id: UUID,
    db: Db,
    user: User,
    view: article_reviews.View = "received",
    offset: Offset = 0,
    limit: Limit = 20,
) -> article_reviews.ReviewInbox:
    return article_reviews.listing(
        db, visibility(db, org_id, user, lock=True), view, offset, limit
    )


@router.get(review_path)
def read_article_review(
    org_id: UUID,
    review_id: UUID,
    db: Db,
    user: User,
    offset: Offset = 0,
    limit: Limit = 20,
) -> article_reviews.ReviewThread:
    return article_reviews.thread(
        db, visibility(db, org_id, user, lock=True), review_id, offset, limit
    )


@router.delete(review_path)
def close_article_review(
    org_id: UUID, review_id: UUID, revision: DraftNumber, db: Db, user: User
) -> s.Done:
    return article_reviews.close(
        db, visibility(db, org_id, user, lock=True), review_id, revision
    )


@router.get(review_path + "/images/{digest}", response_class=Response, responses=PNG)
def review_illustration(
    org_id: UUID, review_id: UUID, digest: ImageDigest, db: Db, user: User
) -> Response:
    identity.limit("illustration:" + str(user.id), 180)
    raw = article_reviews.image(
        db, visibility(db, org_id, user, lock=True), review_id, digest
    )
    return Response(content=raw, media_type="image/png")


@router.post(review_path + "/comments", status_code=201)
def comment_article(
    org_id: UUID,
    review_id: UUID,
    data: article_reviews.NewComment,
    key: Annotated[UUID, Header(alias="Idempotency-Key")],
    db: Db,
    user: User,
) -> article_reviews.ReviewComment:
    identity.limit("article-comment:" + str(user.id), 40)
    return article_reviews.comment(
        db, visibility(db, org_id, user, lock=True), review_id, data, key
    )


@router.delete(draft)
def discard_draft(
    org_id: UUID, draft_id: UUID, revision: DraftNumber, db: Db, user: User
) -> s.Done:
    articles.discard(db, visibility(db, org_id, user, lock=True), draft_id, revision)
    return s.Done()


@router.post(
    draft + "/images",
    status_code=201,
    openapi_extra=editor_forms.contract(articles.ImageFile),
)
def upload_illustration(
    org_id: UUID,
    draft_id: UUID,
    transport: Request,
    body: Annotated[articles.ArticleImage | SkipJsonSchema[StrictBytes], Body()],
    db: Db,
    user: User,
    key: EditorKey = None,
) -> articles.ImageReference:
    identity.limit("image:" + str(user.id), 24)
    data = (
        editor_forms.read(
            articles.ImageFile,
            transport.headers.get("content-type", ""),
            body,
            edition.IMAGE_BYTES,
        )
        if isinstance(body, bytes)
        else body
    )
    request = draft_actions.Illustration(draft_id, data, key)
    if existing := request.replay(db, visibility(db, org_id, user, lock=True)):
        return existing
    db.close()
    raw = articles.normalized(data)
    with Session(engine) as write, write.begin():
        rights = visibility(write, org_id, user, lock=True)
        return request.store(write, rights, raw)


@router.get(draft + "/images/{digest}", response_class=Response, responses=PNG)
def draft_illustration(
    org_id: UUID, draft_id: UUID, digest: ImageDigest, db: Db, user: User
) -> Response:
    identity.limit("illustration:" + str(user.id), 180)
    raw = articles.image(db, visibility(db, org_id, user, lock=True), draft_id, digest)
    return Response(content=raw, media_type="image/png")


@router.post(
    draft + "/publish",
    status_code=202,
    responses=accepted(DIAGNOSTIC_TRACKING),
)
def publish_article(
    org_id: UUID,
    draft_id: UUID,
    data: articles.DraftRevision,
    response: Response,
    db: Db,
    user: User,
    key: Annotated[UUID | None, Header(alias="Idempotency-Key")] = None,
) -> s.Document:
    identity.limit("upload:" + str(user.id), 30)
    rights = visibility(db, org_id, user, lock=True)
    job = article_publication.replay(db, rights, key, draft_id, data.revision)
    if job is None:
        snapshot, raw, blocks = articles.prepare(db, rights, draft_id, data.revision)
        with Session(engine) as write, write.begin():
            job = article_publication.submit(
                write,
                visibility(write, org_id, user, lock=True),
                key,
                snapshot,
                raw,
                blocks,
            )
    track_version(response, org_id, job.document.id, job.version)
    return job.document


@router.post(doc + "/draft")
def edit_article(
    org_id: UUID,
    document_id: UUID,
    data: s.RestoreVersion,
    db: Db,
    user: User,
    key: EditorKey = None,
) -> articles.ArticleDraft:
    identity.limit("draft:" + str(user.id), 30)
    return draft_actions.edit(
        db,
        visibility(db, org_id, user, lock=True),
        document_id,
        data.expected_latest,
        key,
    )


@router.get(article)
def read_article(
    org_id: UUID, document_id: UUID, version: VersionNumber, db: Db, user: User
) -> articles.ArticleSource:
    identity.limit("download:" + str(user.id), 60)
    data, _ = articles.published(
        db, visibility(db, org_id, user, lock=True), document_id, version
    )
    library.document(db, visibility(db, org_id, user), document_id)
    return data


@router.get(article + "/images/{digest}", response_class=Response, responses=PNG)
def article_illustration(
    org_id: UUID,
    document_id: UUID,
    version: VersionNumber,
    digest: ImageDigest,
    db: Db,
    user: User,
) -> Response:
    identity.limit("illustration:" + str(user.id), 180)
    _, images = articles.published(
        db, visibility(db, org_id, user, lock=True), document_id, version
    )
    library.document(db, visibility(db, org_id, user), document_id)
    if digest not in images:
        raise Problem()
    return Response(content=images[digest], media_type="image/png")


@router.get(org + "/maintenance")
def list_maintenance(
    org_id: UUID,
    db: Db,
    user: User,
    view: maintenance.View = "all",
    title: Annotated[str, Query(max_length=96)] = "",
    offset: Offset = 0,
    limit: Limit = 25,
) -> maintenance.PolicyPage:
    return maintenance.listing(
        db, visibility(db, org_id, user, lock=True), view, title, offset, limit
    )


policy = doc + "/maintenance"


@router.get(policy)
def read_maintenance(
    org_id: UUID, document_id: UUID, db: Db, user: User
) -> maintenance.Policy:
    return maintenance.details(
        db, visibility(db, org_id, user, lock=True), document_id
    )[0]


@router.get(policy + "/contributors")
def list_contributors(
    org_id: UUID,
    document_id: UUID,
    db: Db,
    user: User,
    name: Annotated[str, Query(max_length=96)] = "",
    offset: Offset = 0,
    limit: Limit = 25,
) -> maintenance.Candidates:
    return maintenance.candidates(
        db, visibility(db, org_id, user, lock=True), document_id, name, offset, limit
    )


@router.put(policy)
def schedule_maintenance(
    org_id: UUID,
    document_id: UUID,
    data: maintenance.Schedule,
    db: Db,
    user: User,
    key: DecisionKey = None,
) -> s.Done:
    identity.limit("schedule:" + str(user.id), 60)
    if data.renew:
        identity.limit("upload:" + str(user.id), 30)
    return document_requests.schedule(
        db, visibility(db, org_id, user, lock=True), key, document_id, data
    )


@router.post(policy + "/confirm")
def confirm_review(
    org_id: UUID,
    document_id: UUID,
    data: maintenance.ConfirmReview,
    db: Db,
    user: User,
    key: DecisionKey = None,
) -> maintenance.Policy:
    return document_requests.confirm(
        db, visibility(db, org_id, user, lock=True), key, document_id, data
    )


@router.post(policy + "/expire")
def expire_document(
    org_id: UUID,
    document_id: UUID,
    data: maintenance.PolicyRevision,
    db: Db,
    user: User,
    key: DecisionKey = None,
) -> maintenance.Policy:
    return document_requests.expire(
        db, visibility(db, org_id, user, lock=True), key, document_id, data
    )


@router.get(
    org + "/ingestion/capabilities",
    openapi_extra={
        "x-document-formats": [rule.model_dump(mode="json") for rule in RULES],
        "x-refused-extensions": list(REFUSED),
        "x-archive-formats": [rule.model_dump(mode="json") for rule in ARCHIVE_RULES],
    },
)
def ingestion_capabilities(
    org_id: UUID, db: Db, user: User
) -> capabilities.IngestionCapabilities:
    return capabilities.read(db, visibility(db, org_id, user, lock=True))


@router.get(org + "/ingestion", dependencies=[Depends(unique_scope)])
def ingestion_queue(
    org_id: UUID,
    db: Db,
    user: User,
    filters: Annotated[QueuePage, Query()],
) -> diagnostics.Queue:
    return diagnostics.queue(
        db,
        visibility(db, org_id, user, lock=True),
        filters,
        filters.title,
        filters.view,
        filters.offset,
        filters.limit,
    )


@router.get(doc + "/versions/{version}/pages")
def version_pages(
    org_id: UUID,
    document_id: UUID,
    version: VersionNumber,
    db: Db,
    user: User,
    offset: Offset = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
) -> page_jobs.Coverage:
    return page_jobs.report(
        db, visibility(db, org_id, user, lock=True), document_id, version, offset, limit
    )


@router.get(doc + "/versions/{version}/blocks")
def version_blocks(
    org_id: UUID,
    document_id: UUID,
    version: VersionNumber,
    db: Db,
    user: User,
    offset: Offset = 0,
    limit: Annotated[int, Query(ge=1, le=20)] = 10,
) -> provenance.BlockPage:
    return provenance.inspect(
        db, visibility(db, org_id, user, lock=True), document_id, version, offset, limit
    )


@router.get(doc + "/versions/{version}/diagnostic")
def version_diagnostic(
    org_id: UUID, document_id: UUID, version: VersionNumber, db: Db, user: User
) -> diagnostics.Diagnostic:
    return diagnostics.diagnose(
        db, visibility(db, org_id, user, lock=True), document_id, version
    )


router.include_router(evaluation_api.router)
