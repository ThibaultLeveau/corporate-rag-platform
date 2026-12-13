import os
import secrets
from typing import Annotated
from urllib.parse import urlsplit
from uuid import UUID

from fastapi import APIRouter, Depends, Request, Response
from fastapi.security import APIKeyCookie
from sqlalchemy import text
from sqlalchemy.orm import Session

from service import article_reviews, directory, generation, identity
from service import schemas as s
from service.db import database
from service.errors import Problem

origin = os.getenv("PUBLIC_ORIGIN", "http://127.0.0.1:8417")
parsed = urlsplit(origin)
if (
    not parsed.hostname
    or parsed.path
    or parsed.query
    or parsed.fragment
    or parsed.username
    or parsed.password
):
    raise RuntimeError("PUBLIC_ORIGIN must be an origin")
secure = parsed.scheme == "https"
if not secure and (
    os.getenv("ENVIRONMENT") == "production"
    or not origin.startswith(("http://127.0.0.1:", "http://localhost:"))
):
    raise RuntimeError("HTTPS required")
cookie_name = "__Host-corporate" if secure else "corporate"
cookie = APIKeyCookie(
    name=cookie_name,
    auto_error=False,
    description="Session + X-CSRF-Token for mutations",
)
Db = Annotated[Session, Depends(database, scope="function")]


def current(
    request: Request, db: Db, token: Annotated[str | None, Depends(cookie)]
) -> identity.Actor:
    actor = identity.identify(db, token or "")
    request.state.actor = actor.id
    if request.method != "GET" and not secrets.compare_digest(
        actor.csrf.encode(), request.headers.get("X-CSRF-Token", "").encode()
    ):
        raise Problem("csrf", 403)
    return actor


User = Annotated[identity.Actor, Depends(current)]
router = APIRouter(
    prefix="/api/v1",
    responses={
        status: {"model": s.Error}
        for status in (400, 401, 403, 404, 409, 413, 422, 424, 429, 502, 503)
    },
)
org = "/organizations/{org_id}"


def set_session(response: Response, session: tuple[str, s.Profile]) -> s.Profile:
    token, profile = session
    response.set_cookie(
        cookie_name,
        token,
        max_age=43200,
        secure=secure,
        httponly=True,
        samesite="strict",
        path="/",
    )
    return profile


def throttle(request: Request) -> None:
    identity.limit(
        "source:" + (request.client.host if request.client else "unknown"), 60
    )


@router.post("/session")
def login(data: s.Login, response: Response, db: Db, request: Request) -> s.Profile:
    throttle(request)
    return set_session(response, identity.start(db, identity.authenticate(db, data)))


@router.get("/session")
def session(db: Db, user: User) -> s.Profile:
    return identity.profile(db, user)


@router.delete("/session")
def logout(response: Response, db: Db, user: User) -> s.Done:
    db.execute(text("DELETE FROM sessions WHERE digest=:token"), {"token": user.digest})
    response.delete_cookie(cookie_name, secure=secure, httponly=True, samesite="strict")
    return s.Done()


@router.put("/password")
def password(
    data: s.ChangePassword, response: Response, db: Db, user: User
) -> s.Profile:
    identity.change_password(db, user, data)
    return set_session(response, identity.start(db, user.id, user.selected))


@router.get("/organizations")
def organizations(db: Db, user: User) -> list[s.PlatformOrg]:
    identity.operator(user)
    return identity.list_organizations(db)


@router.post("/organizations", status_code=201)
def create_organization(data: s.Organization, db: Db, user: User) -> s.Link:
    identity.operator(user)
    return identity.create_organization(db, data)


@router.post(org + "/owner-invitation")
def renew_owner_invitation(org_id: UUID, db: Db, user: User) -> s.Link:
    identity.operator(user)
    return identity.reissue(db, org_id)


@router.post(org + "/select")
def choose(org_id: UUID, db: Db, user: User) -> s.Profile:
    identity.select_organization(db, user, org_id)
    return identity.profile(db, user)


@router.put(org + "/preference")
def preference(org_id: UUID, data: s.Preference, db: Db, user: User) -> s.Profile:
    identity.authorize(db, user, org_id, "read", lock=True)
    db.execute(
        text(
            "UPDATE memberships SET preference=:language WHERE org_id=:org AND user_id=:user"
        ),
        {"language": data.language, "org": org_id, "user": user.id},
    )
    return identity.profile(db, user)


@router.get(org + "/access")
def access(org_id: UUID, db: Db, user: User) -> s.Access:
    identity.authorize(db, user, org_id, "read")
    return directory.access(db, org_id, user.id)


@router.get(org + "/directory")
def read_directory(org_id: UUID, db: Db, user: User) -> s.Directory:
    identity.authorize(db, user, org_id, "manage")
    result = directory.directory(db, org_id)
    identity.authorize(db, user, org_id, "manage")
    return result


@router.post(org + "/invitations", status_code=201)
def invite(org_id: UUID, data: s.Invite, db: Db, user: User) -> s.Link:
    identity.authorize(db, user, org_id, "manage", lock=True)
    return identity.invite(db, org_id, data)


@router.delete(org + "/invitations/{invitation_id}")
def revoke(org_id: UUID, invitation_id: UUID, db: Db, user: User) -> s.Done:
    identity.authorize(db, user, org_id, "manage", lock=True)
    if not db.scalar(
        text(
            "DELETE FROM invitations WHERE org_id=:org AND id=:id AND role <> 'owner' RETURNING id"
        ),
        {"org": org_id, "id": invitation_id},
    ):
        raise Problem()
    return s.Done()


@router.post("/invitations/preview")
def preview_invitation(
    data: s.InvitationToken, db: Db, request: Request
) -> s.Organization:
    throttle(request)
    result = (
        db.execute(
            text("""
        SELECT o.name,i.email FROM invitations i JOIN organizations o ON o.id=i.org_id
        WHERE i.digest=:digest AND expires>now()
    """),
            {"digest": identity.digest(data.token)},
        )
        .mappings()
        .one_or_none()
    )
    if not result:
        raise Problem("invalid_invitation", 400)
    return s.Organization.model_validate(result)


@router.post("/invitations/accept")
def accept(data: s.Accept, response: Response, db: Db, request: Request) -> s.Profile:
    throttle(request)
    return set_session(response, identity.start(db, *identity.accept(db, data)))


@router.put(org + "/members/{user_id}")
def update_member(
    org_id: UUID, user_id: UUID, data: s.MemberState, db: Db, user: User
) -> s.Done:
    role = identity.authorize(db, user, org_id, "manage", lock=True)
    directory.update_member(db, org_id, user_id, data, user.id, role)
    article_reviews.revoke(db, org_id, user_id)
    return s.Done()


@router.post(org + "/structure/{kind}", status_code=201)
def create_node(
    org_id: UUID, kind: directory.Kind, data: s.Node, db: Db, user: User
) -> s.NodeInfo:
    identity.authorize(db, user, org_id, "manage", lock=True)
    return directory.create_node(db, org_id, kind, data)


@router.post(org + "/structure/{kind}/{node_id}/preview")
def preview_move(
    org_id: UUID, kind: directory.Kind, node_id: UUID, data: s.Node, db: Db, user: User
) -> s.Preview:
    identity.authorize(db, user, org_id, "manage", lock=True)
    return directory.preview(db, org_id, kind, node_id, data)


@router.put(org + "/structure/{kind}/{node_id}")
def update_node(
    org_id: UUID,
    kind: directory.Kind,
    node_id: UUID,
    data: s.EditNode,
    db: Db,
    user: User,
) -> s.Done:
    identity.authorize(db, user, org_id, "manage", lock=True)
    directory.edit_node(db, org_id, kind, node_id, data)
    article_reviews.revoke(db, org_id)
    return s.Done()


@router.delete(org + "/structure/{kind}/{node_id}")
def delete_node(
    org_id: UUID, kind: directory.Kind, node_id: UUID, db: Db, user: User
) -> s.Done:
    identity.authorize(db, user, org_id, "manage", lock=True)
    directory.delete_node(db, org_id, kind, node_id)
    article_reviews.revoke(db, org_id)
    return s.Done()


@router.put(org + "/defaults")
def defaults(org_id: UUID, data: s.Defaults, db: Db, user: User) -> s.Profile:
    identity.authorize(db, user, org_id, "settings", lock=True)
    db.execute(
        text("UPDATE organizations SET language=:language,name=:name WHERE id=:org"),
        {"language": data.language, "name": data.name, "org": org_id},
    )
    return identity.profile(db, user)


@router.get(org + "/generation")
def generation_settings(org_id: UUID, db: Db, user: User) -> s.Settings:
    identity.authorize(db, user, org_id, "settings")
    return generation.settings(db, org_id)


@router.put(org + "/generation")
def configure(org_id: UUID, data: s.Generation, db: Db, user: User) -> s.Settings:
    identity.authorize(db, user, org_id, "settings", lock=True)
    return generation.configure(db, org_id, data)


@router.delete(org + "/generation/key")
def remove_key(org_id: UUID, db: Db, user: User) -> s.Settings:
    identity.authorize(db, user, org_id, "settings", lock=True)
    return generation.remove_key(db, org_id)


@router.post(org + "/generation/models")
def discover_models(org_id: UUID, db: Db, user: User) -> s.AvailableModels:
    identity.authorize(db, user, org_id, "settings", lock=True)
    identity.limit("models:" + str(org_id), 12)
    return generation.discover_models(db, org_id)


@router.post(org + "/generation/test")
def test_connection(org_id: UUID, db: Db, user: User) -> s.Done:
    identity.authorize(db, user, org_id, "settings", lock=True)
    identity.limit("provider:" + str(org_id), 6)
    generation.test_connection(db, org_id)
    return s.Done()
