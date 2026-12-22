"""Session-bound authorization code exchange and live delegated proof."""

import base64
import hashlib
import os
import secrets
from datetime import UTC, datetime, timedelta
from time import monotonic
from urllib.parse import urlencode
from uuid import UUID

from pydantic import ValidationError
from sqlalchemy import text
from sqlalchemy.orm import Session

from service import identity
from service.errors import Problem
from service.servicenow import knowledge
from service.servicenow.models import Association, LinkResult
from service.servicenow.transport import Client, Row, keys, origins, seal, unseal

CALLBACK = os.getenv("PUBLIC_ORIGIN", "http://127.0.0.1:8417") + "/servicenow/callback"


def save_token(db: Session, row: Row, user: UUID, subject: str, data: Row) -> None:
    try:
        seconds = min(int(data["expires_in"]), 86400)
    except (KeyError, ValueError, TypeError):
        raise Problem("sn_protocol", 502) from None
    if seconds <= 30:
        raise Problem("sn_expired", 409)
    values = {
        "access_token": data["access_token"],
        "refresh_token": data.get("refresh_token"),
    }
    db.execute(
        text("""INSERT INTO sn_links(org_id,connection_id,user_id,subject,token,expires)
        VALUES(:org_id,:id,:user,:subject,:cipher,clock_timestamp()+:secs*interval '1 second')
        ON CONFLICT(org_id,connection_id,user_id) DO UPDATE SET token=excluded.token,expires=excluded.expires
        WHERE sn_links.subject=excluded.subject RETURNING user_id"""),
        {
            **row,
            "user": user,
            "subject": subject,
            "cipher": seal(row, f"reader/{user}/{subject}", values),
            "secs": seconds,
        },
    ).scalar_one()


def associate(
    db: Session, row: Row, actor: identity.Actor, request: Association
) -> LinkResult:
    p = {**row, "user": actor.id, "session": actor.digest}
    if request.action == "unlink":
        for table in ("sn_links", "sn_states"):
            db.execute(
                text(
                    f"DELETE FROM {table} WHERE org_id=:org_id AND connection_id=:id AND user_id=:user"
                ),
                p,
            )
        return LinkResult()
    if row["origin"] not in origins() or "reader" not in keys(row):
        raise Problem("sn_credentials", 409)
    if request.action == "start":
        state = secrets.token_urlsafe(32)
        verifier = secrets.token_urlsafe(48)
        digest = hashlib.sha256(verifier.encode()).digest()
        db.execute(
            text("""DELETE FROM sn_states WHERE expires<=clock_timestamp()
                     OR (org_id=:org_id AND connection_id=:id AND user_id=:user)"""),
            p,
        )
        db.execute(
            text(
                """INSERT INTO sn_states VALUES(:hash,:org_id,:id,:user,:session,:verifier,clock_timestamp()+interval '5 minutes')"""
            ),
            {
                **p,
                "hash": identity.digest(state),
                "verifier": seal(row, "pkce/" + actor.digest, {"value": verifier}),
            },
        )
        query = urlencode(
            {
                "client_id": keys(row)["reader"]["client_id"],
                "response_type": "code",
                "redirect_uri": CALLBACK,
                "state": state,
                "code_challenge_method": "S256",
                "code_challenge": base64.urlsafe_b64encode(digest).decode().rstrip("="),
            }
        )
        return LinkResult(url=row["origin"] + "/oauth_auth.do?" + query)
    if not request.state or not request.code:
        raise Problem("invalid", 422)
    value = db.scalar(
        text("""DELETE FROM sn_states WHERE state=:hash AND org_id=:org_id AND connection_id=:id
       AND user_id=:user AND session_hash=:session AND expires>clock_timestamp() RETURNING verifier"""),
        {**p, "hash": identity.digest(request.state.get_secret_value())},
    )
    if not value:
        raise Problem()
    client = Client(row, "reader")
    data = client.grant(
        {
            "grant_type": "authorization_code",
            "code": request.code.get_secret_value(),
            "redirect_uri": CALLBACK,
            "code_verifier": unseal(row, "pkce/" + actor.digest, value)["value"],
        }
    )
    subject = client.call("me")["context"]["subject"]
    identity.require_active_session(db, actor, row["org_id"])
    if not db.scalar(
        text(
            """SELECT 1 FROM sn_connections WHERE org_id=:org_id AND id=:id AND revision=:revision FOR UPDATE"""
        ),
        p,
    ):
        raise Problem("sn_changed", 409)
    if db.scalar(
        text("""SELECT 1 FROM sn_links WHERE org_id=:org_id AND connection_id=:id
           AND ((user_id=:user AND subject<>:subject) OR (subject=:subject AND user_id<>:user))"""),
        {**p, "subject": subject},
    ):
        raise Problem("sn_identity", 409)
    save_token(db, row, actor.id, subject, data)
    return LinkResult(linked=True)


def reader(db: Session, row: Row, user: UUID, budget: float = 8) -> Client:
    subject = row["subject"]
    client = Client(row, "reader", budget=budget)

    def decode(value: bytes) -> Row:
        return unseal(row, f"reader/{user}/{subject}", value)

    if row["expires"] <= datetime.now(UTC) + timedelta(seconds=30):
        current = db.execute(
            text("""SELECT token,expires FROM sn_links WHERE org_id=:org_id AND connection_id=:id
             AND user_id=:user AND subject=:subject FOR UPDATE"""),
            {**row, "user": user},
        ).one_or_none()
        if not current:
            raise Problem()
        token = decode(current.token)
        if current.expires <= datetime.now(UTC) + timedelta(seconds=30):
            if not token.get("refresh_token"):
                raise Problem("sn_expired", 409)
            renewed = client.grant(
                {"grant_type": "refresh_token", "refresh_token": token["refresh_token"]}
            )
            renewed.setdefault("refresh_token", token["refresh_token"])
            if client.call("me")["context"]["subject"] != subject:
                raise Problem("sn_identity", 403)
            save_token(db, row, user, subject, renewed)
            return client
    else:
        token = decode(row["token"])
    client.token = token["access_token"]
    return client


def allowed(
    db: Session, params: Row, local_filter: str, channel: UUID | None
) -> list[object]:
    if not origins():
        return []
    found = (
        db.execute(
            text("""SELECT c.*,l.token,l.subject,l.expires FROM sn_connections c JOIN sn_links l
         ON (l.org_id,l.connection_id)=(c.org_id,c.id)
         WHERE c.org_id=:org AND c.importing AND l.user_id=:user AND c.origin=ANY(CAST(:approved AS text[]))
         AND (CAST(:channel AS uuid) IS NULL OR c.id=:channel)
         AND c.last_sync>clock_timestamp()-interval '26 hours'"""),
            {**params, "approved": origins(), "channel": channel},
        )
        .mappings()
        .all()
    )
    deadline = monotonic() + 8
    permitted: list[object] = []
    for link in found:
        if channel and not link["policy"]["imported"]:
            continue
        docs = (
            db.execute(
                text(
                    "SELECT d.id,d.sn_source AS source FROM documents d WHERE "
                    + local_filter
                    + """
          AND d.sn_connection=:id AND d.sn_generation=:generation AND d.published IS NOT NULL
          AND (CAST(:proof_document AS uuid) IS NULL OR d.id=:proof_document)
          AND (CAST(:proof_passage AS uuid) IS NULL OR EXISTS (SELECT 1 FROM passages p
            WHERE (p.org_id,p.document_id,p.version)=(d.org_id,d.id,d.published) AND p.id=:proof_passage))
          AND (CAST(:selected_folders AS uuid[]) IS NULL OR d.folder_id=ANY(CAST(:selected_folders AS uuid[])))
          LIMIT 25"""
                ),
                {**params, **dict(link)},
            )
            .mappings()
            .all()
        )
        if not docs:
            continue
        try:
            client = reader(db, dict(link), params["user"], deadline - monotonic())
            permitted.extend(
                knowledge.proven(client, link["subject"], [dict(d) for d in docs])
            )
        except (Problem, ValidationError):
            db.info["sn_partial"] = True
    return permitted
