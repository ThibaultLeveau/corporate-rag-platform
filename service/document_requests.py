"""Replay document submissions and review decisions under the organization lock, without retaining payloads."""

import hashlib
import json
from dataclasses import dataclass
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.orm import Session

from service import imports, library, maintenance, review, versioning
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


@dataclass(frozen=True)
class Decision:
    document: UUID
    version: int
    action: s.ReviewAction


type Submission = s.Publication | Replace | Restore | Retry | Decision


def decision_hash(
    doc: UUID, number: int, body: s.ReviewAction | maintenance.ConfirmReview
) -> bytes:
    return hashlib.sha256(f"{doc}/{number}/{body.model_dump_json()}".encode()).digest()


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
    if isinstance(request, Decision):
        return "review", decision_hash(
            request.document, request.version, request.action
        )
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
    if isinstance(request, Decision):
        return review.decide(
            db, rights, request.document, request.version, request.action
        )
    return library.retry(db, rights, request.document, expected_latest=request.expected)


@dataclass(frozen=True)
class Request:
    org: UUID
    actor: UUID
    operation: str
    key: UUID

    def previous(self, db: Session) -> tuple[UUID, int, bytes] | None:
        prior = db.execute(
            text("""SELECT r.document_id,r.version,r.fingerprint,d.first_visible
            FROM document_requests r
            LEFT JOIN documents d ON (d.org_id,d.id)=(r.org_id,r.document_id)
            WHERE r.org_id=:org AND r.user_id=:actor AND r.operation=:operation
              AND r.request_id=:key"""),
            vars(self),
        ).one_or_none()
        if prior is None:
            return None
        if prior.first_visible is None or prior.version < prior.first_visible:
            raise Problem()
        return prior.document_id, prior.version, prior.fingerprint

    def record(self, db: Session, doc: UUID, number: int, digest: bytes) -> None:
        db.execute(
            text("""INSERT INTO document_requests(org_id,user_id,operation,request_id,
            document_id,version,fingerprint)
            VALUES(:org,:actor,:operation,:key,:doc,:number,:digest)"""),
            {**vars(self), "doc": doc, "number": number, "digest": digest},
        )


def submit(
    db: Session, rights: Visibility, key: UUID | None, request: Submission
) -> Accepted:
    # visibility(lock=True) serializes the first write with replays, transfers
    # and access changes. The receipt and the job commit together.
    if key is None:
        document = execute(db, rights, request)
        return Accepted(document, document.latest.number)
    operation, digest = identify(request)
    receipt = Request(rights.org, rights.user, operation, key)
    if saved := receipt.previous(db):
        doc, number, previous = saved
        current = library.document(db, rights, doc)
        if not current.editable:
            raise Problem()
        if previous != digest:
            raise Problem("conflict", 409)
        return Accepted(current, number)
    document = execute(db, rights, request)
    receipt.record(db, document.id, document.latest.number, digest)
    return Accepted(document, document.latest.number)


def confirm(
    db: Session,
    rights: Visibility,
    key: UUID | None,
    doc: UUID,
    data: maintenance.ConfirmReview,
) -> maintenance.Policy:
    if key is None:
        return maintenance.confirm(db, rights, doc, data)
    receipt = Request(rights.org, rights.user, "confirm", key)
    digest = decision_hash(doc, data.expected_version, data)
    if saved := receipt.previous(db):
        ident, number, previous = saved
        # The previous steward may still be a contributor. Check responsibility
        # and the currently published edition before comparing the request.
        current, _ = maintenance.details(db, rights, ident)
        if not current.can_confirm or current.published != number:
            raise Problem()
        if previous != digest:
            raise Problem("conflict", 409)
        return current
    result = maintenance.confirm(db, rights, doc, data)
    receipt.record(db, doc, data.expected_version, digest)
    return result


def schedule(
    db: Session,
    rights: Visibility,
    key: UUID | None,
    doc: UUID,
    data: maintenance.Schedule,
) -> s.Done:
    if key is None:
        return maintenance.schedule(db, rights, doc, data)
    receipt = Request(rights.org, rights.user, "schedule", key)
    digest = hashlib.sha256(f"{doc}/{data.model_dump_json()}".encode()).digest()
    if saved := receipt.previous(db):
        ident, _, previous = saved
        maintenance.latest(db, rights, ident)
        if previous != digest:
            raise Problem("conflict", 409)
        return s.Done()
    result = maintenance.schedule(db, rights, doc, data)
    # A change in the embedding profile can create an additional version.
    receipt.record(db, doc, maintenance.latest(db, rights, doc), digest)
    return result


def expire(
    db: Session,
    rights: Visibility,
    key: UUID | None,
    doc: UUID,
    data: maintenance.PolicyRevision,
) -> maintenance.Policy:
    if key is None:
        return maintenance.expire(db, rights, doc, data.revision)
    receipt = Request(rights.org, rights.user, "expire", key)
    digest = hashlib.sha256(f"{doc}/{data.model_dump_json()}".encode()).digest()
    if saved := receipt.previous(db):
        ident, _, previous = saved
        current, _ = maintenance.details(db, rights, ident)
        if previous != digest:
            raise Problem("conflict", 409)
        if not current.expired:
            raise Problem("policy_conflict", 409)
        return current
    result = maintenance.expire(db, rights, doc, data.revision)
    receipt.record(db, doc, result.latest, digest)
    return result
