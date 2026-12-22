"""Owner commands and read models for the built-in ServiceNow adapter."""

import secrets
from datetime import UTC, datetime, timedelta
from time import monotonic
from uuid import UUID, uuid4

from pydantic import TypeAdapter, ValidationError
from sqlalchemy import text
from sqlalchemy.orm import Session

from service import folders, identity
from service.errors import Problem
from service.servicenow import knowledge
from service.servicenow.links import CALLBACK
from service.servicenow.models import (
    Accounts,
    Activity,
    Channels,
    Command,
    Connector,
    MemberConnection,
    Report,
    SelectionOption,
    ServiceNowConnection,
    ServiceNowPolicy,
    ServiceNowSettings,
)
from service.servicenow.transport import Client, Row, keys, origins, seal
from service.visibility import Visibility, visibility


def get(db: Session, org: UUID, connection: UUID, revision: int | None = None) -> Row:
    row = (
        db.execute(
            text("SELECT * FROM sn_connections WHERE org_id=:org AND id=:id"),
            {"org": org, "id": connection},
        )
        .mappings()
        .one_or_none()
    )
    if not row:
        raise Problem()
    if revision is not None and row["revision"] != revision:
        raise Problem("sn_changed", 409)
    return dict(row)


def log(
    db: Session,
    row: Row,
    action: str,
    outcome: str = "ok",
    amount: int = 0,
    start: float | None = None,
) -> None:
    db.execute(
        text("""INSERT INTO sn_activity(org_id,connection_id,action,outcome,amount,milliseconds)
     VALUES(:org_id,:id,:action,:outcome,:amount,:ms)"""),
        {
            **row,
            "action": action,
            "outcome": outcome,
            "amount": amount,
            "ms": round((monotonic() - start) * 1000) if start else 0,
        },
    )


def view(db: Session, row: Row) -> ServiceNowConnection:
    activity = [
        Activity.model_validate(item)
        for item in db.execute(
            text("""SELECT id,created,action,outcome,amount,milliseconds
        FROM sn_activity WHERE org_id=:org_id AND connection_id=:id ORDER BY created DESC LIMIT 10"""),
            row,
        ).mappings()
    ]
    counts = (
        db.execute(
            text("""SELECT count(*) AS documents,count(d.published) AS published,
                count(*) FILTER(WHERE v.state='failed') AS failed
        FROM documents d JOIN versions v ON (d.org_id,d.id,d.latest)=(v.org_id,v.document_id,v.number)
        WHERE d.org_id=:org_id AND d.sn_connection=:id"""),
            row,
        )
        .mappings()
        .one()
    )
    public = {k: v for k, v in row.items() if k in ServiceNowConnection.model_fields}
    return ServiceNowConnection.model_validate(
        {**public, **counts, "activity": activity}
    )


def catalogue(db: Session, org: UUID) -> Connector:
    connections = [
        view(db, dict(r))
        for r in db.execute(
            text("SELECT * FROM sn_connections WHERE org_id=:org ORDER BY name,id"),
            {"org": org},
        ).mappings()
    ]
    return Connector(callback=CALLBACK, origins=origins(), connections=connections)


def accounts(db: Session, org: UUID, user: UUID) -> Accounts:
    return Accounts(
        items=[
            MemberConnection.model_validate(r)
            for r in db.execute(
                text("""
       SELECT c.id,c.name,l.user_id IS NOT NULL AS linked FROM sn_connections c LEFT JOIN sn_links l
       ON (c.org_id,c.id)=(l.org_id,l.connection_id) AND l.user_id=:user
       WHERE c.org_id=:org AND ('reader'=ANY(c.configured) OR l.user_id IS NOT NULL) ORDER BY c.name"""),
                {"org": org, "user": user},
            ).mappings()
        ]
    )


def validate_folders(db: Session, rights: Visibility, policy: ServiceNowPolicy) -> None:
    if policy.destination:
        dest = folders.folder(db, rights, policy.destination, read_only=True)
        if not dest.editable:
            raise Problem("forbidden", 403)
    for folder_id in set(policy.folders):
        folders.folder(db, rights, folder_id, read_only=True)


def save(
    db: Session,
    org: UUID,
    user: identity.Actor,
    data: ServiceNowSettings,
    connection: UUID | None = None,
) -> ServiceNowConnection:
    identity.authorize(db, user, org, "settings", lock=True)
    if data.credentials and data.origin not in origins():
        raise Problem("sn_origin", 422)
    validate_folders(db, visibility(db, org, user), data.policy)
    if connection:
        row = get(db, org, connection, data.revision)
        if row["origin"] != data.origin or row["environment"] != data.environment:
            raise Problem("sn_instance", 409)
        previous = ServiceNowPolicy.model_validate(row["policy"])
        reset = any(
            getattr(previous, k) != getattr(data.policy, k)
            for k in (
                "destination",
                "base",
                "categories",
                "languages",
                "files",
                "publication",
                "descendants",
                "events",
                "incremental",
            )
        )
    else:
        if (
            data.revision
            or (
                db.scalar(
                    text("SELECT count(*) FROM sn_connections WHERE org_id=:org"),
                    {"org": org},
                )
                or 0
            )
            >= 12
        ):
            raise Problem("sn_limit", 409)
        row = {
            "org_id": org,
            "id": uuid4(),
            "origin": data.origin,
            "environment": data.environment,
        }
        reset = False
    credentials = keys(row)
    for purpose, credential in data.credentials.items():
        credentials[purpose] = {
            "client_id": credential.client_id,
            "secret": credential.secret.get_secret_value(),
        }
    if len({c["client_id"] for c in credentials.values()}) != len(credentials):
        raise Problem("sn_identity", 409)
    values = {
        **row,
        "owner": user.id,
        "label": data.name,
        "settings": data.policy.model_dump_json(),
        "purposes": sorted(credentials),
        "sealed": seal(row, "credentials", credentials) if credentials else None,
        "reset": int(reset),
    }
    if connection:
        # Keep an independent direction running when configuring the other.
        stop_index = (
            reset or "index" in data.credentials or data.policy.mode == "search"
        )
        stop_search = (
            any(
                getattr(previous, k) != getattr(data.policy, k)
                for k in (
                    "profile",
                    "folders",
                    "internal",
                    "imported",
                    "generation",
                    "advanced_answers",
                    "transport",
                )
            )
            or "queue" in data.credentials
            or "dispatch" in data.credentials
            or data.policy.mode == "index"
        )
        if "reader" in data.credentials:
            db.execute(
                text("DELETE FROM sn_links WHERE org_id=:org_id AND connection_id=:id"),
                row,
            )
            stop_index = stop_search = True
        db.execute(
            text("DELETE FROM sn_states WHERE org_id=:org_id AND connection_id=:id"),
            row,
        )
        db.execute(
            text("""UPDATE sn_connections SET name=:label,policy=CAST(:settings AS jsonb),owner_id=:owner,
          revision=revision+1, credentials=:sealed,configured=:purposes,generation=generation+:reset,
          read_checked=CASE WHEN NOT :stop_index THEN read_checked END,
          return_checked=CASE WHEN NOT :stop_search THEN return_checked END,
          importing=importing AND NOT :stop_index,searching=searching AND NOT :stop_search,
          cursor_id='',checkpoint=NULL,cycle=gen_random_uuid(),sync_lease=NULL,poll_lease=NULL,
          next_sync=now(),next_poll=now(),sync_error=NULL,poll_error=NULL
          WHERE org_id=:org_id AND id=:id"""),
            {**values, "stop_index": stop_index, "stop_search": stop_search},
        )
    else:
        db.execute(
            text("""INSERT INTO sn_connections(org_id,id,owner_id,name,origin,environment,policy,credentials,configured)
            VALUES(:org_id,:id,:owner,:label,:origin,:environment,CAST(:settings AS jsonb),:sealed,:purposes)"""),
            values,
        )
    log(db, row, "rotate" if data.credentials else "save")
    return view(db, get(db, org, row["id"]))


def probe(row: Row, reading: bool) -> Report:
    challenge = secrets.token_urlsafe(24)
    client = Client(row, "index" if reading else "queue")
    result = client.call(
        "probe" if reading else "ping",
        challenge=challenge,
        files=client.policy.files if reading else False,
    )
    if result.get("challenge") != challenge or result.get("ready") is not True:
        raise Problem("sn_protocol", 502)
    if not reading:
        if client.policy.transport == "direct" and "dispatch" not in row["configured"]:
            raise Problem("sn_credentials", 409)
        if result.get("transport") != client.policy.transport:
            raise Problem("sn_network", 502)
        channels = Channels.model_validate(result.get("channels"))
        if (
            result.get("profile") != client.policy.profile
            or (client.policy.generation and not channels.answers)
            or (client.policy.advanced_answers and not channels.advanced_answers)
        ):
            raise Problem("sn_profile", 409)
        return Report(channels=channels)
    choices = TypeAdapter(list[SelectionOption])
    report = Report(
        bases=choices.validate_python(result.get("bases")),
        categories=choices.validate_python(result.get("categories")),
        events=result.get("events") is True,
    )
    if client.policy.base:
        if (
            not any(
                b.id == client.policy.base
                and b.publication == client.policy.publication
                for b in report.bases
            )
            or client.policy.events
            and not report.events
        ):
            raise Problem("sn_selection", 409)
        # A discovery call is independent of any previous in-flight window.
        client.row = {**client.row, "checkpoint": None}
        page = knowledge.inventory(client)
        if not page.items:
            raise Problem("sn_empty", 409)
        item = knowledge.article(client, page.items[0])
        knowledge.content(item)
        if client.policy.files:
            files = knowledge.attachments(item)
            if not files:
                raise Problem("sn_file", 409)
            knowledge.file_bytes(client, page.items[0], next(iter(files.values())))
        report.estimate = len(page.items) if page.complete else None
    return report


def command(
    db: Session, org: UUID, user: identity.Actor, connection: UUID, data: Command
) -> Report:
    action = data.action
    identity.authorize(db, user, org, "settings")
    row = get(db, org, connection, data.revision)
    start = monotonic()
    report = Report()
    policy = ServiceNowPolicy.model_validate(row["policy"])
    if action.startswith("test_"):
        identity.limit("sn-test:" + str(org), 15)
        try:
            report = probe(row, action == "test_index")
        except Problem as error:
            report.error = error.code
        except ValidationError:
            report.error = "sn_protocol"
    identity.authorize(db, user, org, "settings", lock=True)
    identity.require_active_session(db, user, org)
    row = get(db, org, connection, data.revision)
    now = datetime.now(UTC)
    changes: Row = {}
    if action == "simulate":
        validate_folders(db, visibility(db, org, user), policy)
        report.estimate = db.scalar(
            text(
                "SELECT count(*) FROM documents WHERE org_id=:org_id AND sn_connection=:id"
            ),
            row,
        )
        report.missing = (
            db.scalar(
                text("""SELECT count(*) FROM documents WHERE org_id=:org_id
            AND sn_connection=:id AND sn_generation=0"""),
                row,
            )
            or 0
        )
        if report.missing:
            report.confirmation = row["cycle"]
    elif action == "purge_missing":
        # The organization lock serializes us with page commits. A completed
        # rescan or a changed rule invalidates the simulated set.
        if (
            not data.confirm
            or data.confirm != row["cycle"]
            or row["cursor_id"]
            or row["sync_lease"]
        ):
            raise Problem("sn_confirm", 409)
        report.missing = (
            db.scalar(
                text("""WITH withdrawn AS (DELETE FROM documents WHERE org_id=:org_id
            AND sn_connection=:id AND sn_generation=0 RETURNING 1) SELECT count(*) FROM withdrawn"""),
                row,
            )
            or 0
        )
        if not report.missing:
            raise Problem("sn_confirm", 409)
        changes.update(
            cycle=uuid4(),
            sync_error=None
            if row["sync_error"] == "sn_incomplete"
            else row["sync_error"],
        )
    elif action == "purge":
        if data.confirm != connection:
            raise Problem("sn_confirm", 409)
        db.execute(
            text("DELETE FROM sn_connections WHERE org_id=:org_id AND id=:id"), row
        )
        if db.scalar(
            text("SELECT 1 FROM documents WHERE org_id=:org_id AND sn_connection=:id"),
            row,
        ):
            raise Problem("sn_purge", 409)
        return report
    elif action == "test_index":
        changes.update(
            read_checked=now if not report.error and policy.base else None,
            sync_error=report.error,
        )
    elif action == "test_search":
        changes.update(
            return_checked=now if not report.error else None, poll_error=report.error
        )
    elif action in ("enable_index", "enable_search"):
        validate_folders(db, visibility(db, org, user), policy)
        index = action == "enable_index"
        check = row["read_checked" if index else "return_checked"]
        if (
            not check
            or now - check > timedelta(minutes=30)
            or "reader" not in row["configured"]
            or row["origin"] not in origins()
        ):
            raise Problem("sn_test", 409)
        if index:
            if not policy.base or not policy.destination or policy.mode == "search":
                raise Problem("sn_selection", 409)
            changes.update(
                importing=True, suspended=False, next_sync=now, sync_error=None
            )
        else:
            if (
                not policy.folders
                or not (policy.internal or policy.imported)
                or policy.mode == "index"
            ):
                raise Problem("sn_selection", 409)
            changes.update(searching=True, next_poll=now, poll_error=None)
    elif action == "sync":
        if not row["importing"]:
            raise Problem("sn_test", 409)
        changes.update(next_sync=now, suspended=False, failures=0)
        if not row["cursor_id"]:
            changes.update(checkpoint=None)
    elif action in ("pause", "cancel"):
        changes.update(suspended=True, sync_lease=None)
        if action == "cancel":
            changes.update(cycle=uuid4(), cursor_id="", checkpoint=None)
    elif action == "stop_search":
        changes.update(searching=False, poll_lease=None)
    elif action in ("disable", "revoke"):
        changes.update(
            searching=False,
            importing=False,
            sync_lease=None,
            poll_lease=None,
            read_checked=None,
            return_checked=None,
        )
        db.execute(
            text("DELETE FROM sn_links WHERE org_id=:org_id AND connection_id=:id"), row
        )
        db.execute(
            text("DELETE FROM sn_states WHERE org_id=:org_id AND connection_id=:id"),
            row,
        )
        if action == "revoke":
            changes.update(credentials=None, configured=[])
    if changes:
        setters = ",".join(f"{key}=:{key}" for key in changes)
        db.execute(
            text(
                f"UPDATE sn_connections SET {setters},revision=revision+1 WHERE org_id=:org_id AND id=:id"
            ),
            {**row, **changes},
        )
    log(db, row, action, report.error or "ok", amount=report.missing, start=start)
    report.connection = view(db, get(db, org, connection))
    return report
