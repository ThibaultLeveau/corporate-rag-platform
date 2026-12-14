"""One-use move proofs and scoped retry receipts, under the organization lock."""

import hashlib
import secrets
from datetime import datetime
from uuid import UUID

from pydantic import TypeAdapter
from sqlalchemy import text
from sqlalchemy.orm import Session

from service import schemas as s
from service.errors import Problem
from service.visibility import Visibility

SCOPES = TypeAdapter(list[s.Scope])


def digest(value: str) -> bytes:
    return hashlib.sha256(value.encode()).digest()


def authorize(
    db: Session, rights: Visibility, fingerprint: bytes, token: str | None
) -> tuple[str, datetime]:
    params = {"org": rights.org, "user": rights.user, "fingerprint": fingerprint}
    if token is not None:
        expiry = db.scalar(
            text("""DELETE FROM move_previews
          WHERE org_id=:org AND user_id=:user AND proof=:proof AND fingerprint=:fingerprint
            AND expires>clock_timestamp() RETURNING expires"""),
            {**params, "proof": digest(token)},
        )
        if expiry is None:
            raise Problem("preview_required", 409)
        return token, expiry
    token = secrets.token_hex(32)
    expiry = db.execute(
        text("""INSERT INTO move_previews(org_id,user_id,proof,fingerprint)
        VALUES(:org,:user,:proof,:fingerprint) RETURNING expires"""),
        {**params, "proof": digest(token)},
    ).scalar_one()
    return token, expiry


def remembered(
    db: Session, rights: Visibility, data: s.ConfirmMove, key: UUID, selection: bytes
) -> s.MoveImpact | None:
    row = db.execute(
        text("""SELECT fingerprint,selection,audiences,summary FROM move_confirmations
              WHERE org_id=:org AND user_id=:user AND request_id=:key"""),
        {"org": rights.org, "user": rights.user, "key": key},
    ).one_or_none()
    if not row:
        return None
    if row.fingerprint != digest(data.model_dump_json()):
        raise Problem("conflict", 409)
    # The caller has already rechecked the current contents and destination.
    # A previous success does not authorize even counts for a lost source.
    for scope in SCOPES.validate_python(row.audiences):
        rights.filter(db, scope)
        if not rights.can_edit(scope):
            raise Problem()
    if row.selection != selection:
        raise Problem()
    return s.MoveImpact.model_validate(
        {**row.summary, "confirmation": data.confirmation}
    )


def remember(
    db: Session,
    rights: Visibility,
    data: s.ConfirmMove,
    key: UUID,
    selection: bytes,
    sources: set[tuple[UUID | None, UUID | None]],
    summary: s.MoveImpact,
) -> None:
    scopes = [s.Scope(branch_id=b, team_id=t) for b, t in sources]
    db.execute(
        text("""INSERT INTO move_confirmations(
        org_id,user_id,request_id,fingerprint,selection,audiences,summary)
        VALUES(:org,:user,:key,:fingerprint,:selection,CAST(:audiences AS jsonb),CAST(:summary AS jsonb))"""),
        {
            "org": rights.org,
            "user": rights.user,
            "key": key,
            "fingerprint": digest(data.model_dump_json()),
            "selection": selection,
            "audiences": SCOPES.dump_json(scopes).decode(),
            "summary": summary.model_dump_json(exclude={"confirmation"}),
        },
    )
