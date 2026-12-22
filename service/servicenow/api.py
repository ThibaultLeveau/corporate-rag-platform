"""Browser operations use the existing revocable session and CSRF policy."""

import secrets
from time import monotonic
from typing import Annotated
from uuid import UUID

from fastapi import Depends, Request
from fastapi.security import HTTPBasic, HTTPBasicCredentials
from sqlalchemy import text

from service import identity
from service.api import Db, User, org
from service.errors import Problem
from service.knowledge_api import router
from service.schemas import Done
from service.servicenow import channel, links, store, transport
from service.servicenow import models as m

__all__ = ["router"]

base = org + "/integrations/servicenow"
instance = base + "/{connection_id}"


@router.get(org + "/integrations")
def integrations(org_id: UUID, db: Db, user: User) -> m.Connector:
    identity.authorize(db, user, org_id, "settings")
    return store.catalogue(db, org_id)


@router.post(base, status_code=201)
def install_servicenow(
    org_id: UUID, data: m.ServiceNowSettings, db: Db, user: User
) -> m.ServiceNowConnection:
    return store.save(db, org_id, user, data)


@router.put(instance)
def update_servicenow(
    org_id: UUID, connection_id: UUID, data: m.ServiceNowSettings, db: Db, user: User
) -> m.ServiceNowConnection:
    return store.save(db, org_id, user, data, connection_id)


@router.post(instance + "/actions")
def manage_servicenow(
    org_id: UUID, connection_id: UUID, data: m.Command, db: Db, user: User
) -> m.Report:
    return store.command(db, org_id, user, connection_id, data)


@router.get(base + "/accounts")
def servicenow_accounts(org_id: UUID, db: Db, user: User) -> m.Accounts:
    identity.authorize(db, user, org_id, "read")
    return store.accounts(db, org_id, user.id)


@router.post(instance + "/identity")
def link_servicenow(
    org_id: UUID, connection_id: UUID, data: m.Association, db: Db, user: User
) -> m.LinkResult:
    identity.authorize(db, user, org_id, "read")
    identity.limit("sn-link:" + str(user.id), 12)
    return links.associate(db, store.get(db, org_id, connection_id), user, data)


dispatch_profile = HTTPBasic(auto_error=False, scheme_name="ServiceNowDispatch")


@router.post("/integrations/servicenow/dispatch")
def dispatch_servicenow(
    data: m.Dispatch,
    db: Db,
    request: Request,
    profile: Annotated[HTTPBasicCredentials | None, Depends(dispatch_profile)],
) -> Done:
    """Wake a single committed job. Resolve its author over the authenticated return route."""
    identity.limit(
        "sn-direct:" + (request.client.host if request.client else "unknown"), 120
    )
    if not profile:
        raise Problem("unauthorized", 401)
    row = (
        db.execute(
            text("""SELECT * FROM sn_connections WHERE id=:installation AND searching
         AND policy->>'transport'='direct' AND origin=ANY(CAST(:approved AS text[]))"""),
            {"installation": data.installation, "approved": transport.origins()},
        )
        .mappings()
        .one_or_none()
    )
    cred = transport.keys(dict(row)).get("dispatch") if row else None
    if (
        not row
        or not cred
        or not secrets.compare_digest(
            profile.username.encode(), cred["client_id"].encode()
        )
        or not secrets.compare_digest(
            profile.password.encode(), cred["secret"].encode()
        )
    ):
        raise Problem("unauthorized", 401)
    db.close()
    channel.poll(dict(row), monotonic(), data.request_id)
    return Done()
