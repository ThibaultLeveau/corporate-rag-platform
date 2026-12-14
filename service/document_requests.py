"""Replay file submissions under the organization lock, without retaining payloads."""

import hashlib
import json
from dataclasses import dataclass
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.orm import Session

from service import imports, library, versioning
from service import schemas as s
from service.errors import Problem
from service.visibility import Visibility


@dataclass(frozen=True)
class Replace:
    document: UUID
    data: s.Upload


@dataclass(frozen=True)
class Restore:
    document: UUID
    version: int
    expected: int


@dataclass(frozen=True)
class Retry:
    document: UUID
    expected: int | None


type Submission = s.Publication | Replace | Restore | Retry


@dataclass(frozen=True)
class Accepted:
    document: s.Document
    version: int


def file_hash(data: s.Upload, document: UUID | None = None) -> bytes:
    # Normalize defaults and member order while avoiding a second JSON encoding
    # of the full file. Include the restriction, destination and supplied digest.
    metadata = data.model_dump(mode="json", exclude={"content"})
    header = json.dumps(
        [str(document), metadata], sort_keys=True, separators=(",", ":")
    )
    digest = hashlib.sha256(header.encode())
    digest.update(b"\0")
    digest.update(data.content.encode())
    return digest.digest()


def identify(request: Submission) -> tuple[str, bytes]:
    if isinstance(request, s.Publication):
        return "upload", file_hash(request)
    if isinstance(request, Replace):
        return "replace", file_hash(request.data, request.document)
    if isinstance(request, Restore):
        payload = f"{request.document}/{request.version}/{request.expected}"
        return "restore", hashlib.sha256(payload.encode()).digest()
    payload = f"{request.document}/{request.expected}"
    return "retry", hashlib.sha256(payload.encode()).digest()


def execute(db: Session, rights: Visibility, request: Submission) -> s.Document:
    if isinstance(request, s.Publication):
        return imports.direct(db, rights, request)
    if isinstance(request, Replace):
        return imports.direct(db, rights, request.data, request.document)
    if isinstance(request, Restore):
        return versioning.restore(
            db, rights, request.document, request.version, request.expected
        )
    return library.retry(db, rights, request.document, expected_latest=request.expected)


def submit(
    db: Session, rights: Visibility, key: UUID | None, request: Submission
) -> Accepted:
    # visibility(lock=True) serializes the first write with replays, transfers
    # and access changes. The receipt and the job commit together.
    if key is None:
        document = execute(db, rights, request)
        return Accepted(document, document.latest.number)
    operation, digest = identify(request)
    params = {
        "org": rights.org,
        "user": rights.user,
        "operation": operation,
        "key": key,
    }
    prior = db.execute(
        text("""SELECT r.document_id,r.version,r.fingerprint,d.first_visible
        FROM document_requests r
        LEFT JOIN documents d ON (d.org_id,d.id)=(r.org_id,r.document_id)
        WHERE r.org_id=:org AND r.user_id=:user AND r.operation=:operation
          AND r.request_id=:key"""),
        params,
    ).one_or_none()
    if prior is not None:
        if prior.first_visible is None or prior.version < prior.first_visible:
            raise Problem()
        current = library.document(db, rights, prior.document_id)
        if not current.editable:
            raise Problem()
        if prior.fingerprint != digest:
            raise Problem("conflict", 409)
        return Accepted(current, prior.version)

    document = execute(db, rights, request)
    db.execute(
        text("""INSERT INTO document_requests(org_id,user_id,operation,request_id,
        document_id,version,fingerprint)
        VALUES(:org,:user,:operation,:key,:doc,:number,:digest)"""),
        {
            **params,
            "doc": document.id,
            "number": document.latest.number,
            "digest": digest,
        },
    )
    return Accepted(document, document.latest.number)
