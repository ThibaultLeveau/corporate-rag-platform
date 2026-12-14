import hashlib
import secrets
from typing import Literal, TypeGuard
from uuid import UUID

from argon2 import PasswordHasher
from argon2.exceptions import VerificationError
from pydantic import BaseModel, SecretStr
from sqlalchemy import text
from sqlalchemy.orm import Session

from service.db import engine
from service.errors import Problem
from service.schemas import (
    Accept,
    ChangePassword,
    Invite,
    Link,
    Login,
    Membership,
    Organization,
    PlatformOrg,
    Profile,
    Role,
)

hasher = PasswordHasher()
dummy_hash = hasher.hash(secrets.token_urlsafe(24))


class Actor(BaseModel):
    id: UUID
    operator: bool
    digest: str
    csrf: str
    selected: UUID | None


def digest(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def limit(identity: str, maximum: int = 8) -> None:
    # Failed transactions must not undo the attempt counter.
    with engine.begin() as connection:
        connection.execute(text("DELETE FROM attempts WHERE until_at<=now()"))
        hits = connection.scalar(
            text("""
            INSERT INTO attempts(bucket,hits,until_at) VALUES (:id,1,now()+interval '1 minute')
            ON CONFLICT(bucket) DO UPDATE SET hits=attempts.hits+1 RETURNING hits
        """),
            {"id": digest(identity)},
        )
    if hits > maximum:
        raise Problem("rate_limit", 429)


def verify(encoded: str, password: SecretStr) -> None:
    try:
        hasher.verify(encoded, password.get_secret_value())
    except VerificationError:
        raise Problem("credentials", 401) from None


def authenticate(db: Session, data: Login) -> UUID:
    email = data.email.lower()
    limit("login:" + email)
    row = db.execute(
        text("SELECT id,password_hash FROM users WHERE email=:email FOR UPDATE"),
        {"email": email},
    ).one_or_none()
    verify(row.password_hash if row else dummy_hash, data.password)
    if row is None:
        raise Problem("credentials", 401)
    return UUID(str(row.id))


def change_password(db: Session, actor: Actor, data: ChangePassword) -> None:
    limit("password:" + str(actor.id))
    encoded = db.execute(
        text("SELECT password_hash FROM users WHERE id=:id FOR UPDATE"),
        {"id": actor.id},
    ).scalar_one()
    verify(encoded, data.current)
    db.execute(
        text("UPDATE users SET password_hash=:password WHERE id=:id"),
        {"password": hasher.hash(data.password.get_secret_value()), "id": actor.id},
    )
    db.execute(text("DELETE FROM sessions WHERE user_id=:id"), {"id": actor.id})


def identify(db: Session, token: str) -> Actor:
    row = (
        db.execute(
            text("""
        SELECT u.id,u.operator,s.digest,s.csrf,s.selected FROM sessions s
        JOIN users u ON u.id=s.user_id WHERE digest=:digest AND expires>now()
    """),
            {"digest": digest(token)},
        )
        .mappings()
        .one_or_none()
    )
    if not row:
        raise Problem("unauthorized", 401)
    return Actor.model_validate(row)


def start(
    db: Session, user_id: UUID, selected: UUID | None = None
) -> tuple[str, Profile]:
    token = secrets.token_urlsafe(32)
    db.execute(text("DELETE FROM sessions WHERE expires<=now()"))
    db.execute(
        text("""
        INSERT INTO sessions(digest,csrf,user_id,selected,expires) VALUES
        (:digest,:csrf,:user_id,:selected,now()+interval '12 hours')
    """),
        {
            "digest": digest(token),
            "csrf": secrets.token_urlsafe(32),
            "user_id": user_id,
            "selected": selected,
        },
    )
    return token, profile(db, identify(db, token))


def profile(db: Session, actor: Actor) -> Profile:
    user = db.execute(
        text("SELECT name,email FROM users WHERE id=:id"), {"id": actor.id}
    ).one()
    groups = [
        Membership.model_validate(row)
        for row in db.execute(
            text("""
        SELECT o.id,o.name,o.language,m.preference,m.role,o.sealed_key IS NOT NULL AS ready
        FROM organizations o JOIN memberships m ON m.org_id=o.id
        WHERE m.user_id=:user AND m.active ORDER BY o.name,o.id
    """),
            {"user": actor.id},
        ).mappings()
    ]
    selected = actor.selected
    if not any(group.id == selected for group in groups):
        selected = groups[0].id if groups else None
        select_organization(db, actor, selected)
    return Profile(
        id=actor.id,
        name=user.name,
        email=user.email,
        operator=actor.operator,
        selected=selected,
        csrf=actor.csrf,
        organizations=groups,
    )


def select_organization(db: Session, actor: Actor, org_id: UUID | None) -> None:
    if org_id is not None:
        authorize(db, actor, org_id, "select")
    db.execute(
        text("UPDATE sessions SET selected=:org WHERE digest=:digest"),
        {"digest": actor.digest, "org": org_id},
    )
    actor.selected = org_id


def operator(actor: Actor) -> None:
    if not actor.operator:
        raise Problem()


ACTIVE_SESSION = """SELECT 1 FROM sessions WHERE digest=:digest AND user_id=:user
                          AND selected=:org AND expires>clock_timestamp()"""


def valid_role(value: object) -> TypeGuard[Role]:
    return value in ("owner", "admin", "member")


def require_active_session(db: Session, actor: Actor, org: UUID) -> None:
    if not db.scalar(
        text(ACTIVE_SESSION),
        {"digest": actor.digest, "user": actor.id, "org": org},
    ):
        raise Problem()


def authorize(
    db: Session,
    actor: Actor,
    org_id: UUID,
    action: Literal["select", "read", "manage", "settings"],
    *,
    lock: bool = False,
) -> Role:
    if action != "select" and actor.selected != org_id:
        raise Problem()
    params = {"org": org_id, "user": actor.id}
    if lock:
        # Serialize membership and tree mutations, then recheck permissions.
        db.execute(
            text("SELECT id FROM organizations WHERE id=:org FOR UPDATE"), params
        )
    role = db.scalar(
        text(
            "SELECT role FROM memberships WHERE org_id=:org AND user_id=:user AND active"
        ),
        params,
    )
    if not valid_role(role):
        raise Problem()
    if (action == "settings" and role != "owner") or (
        action == "manage" and role == "member"
    ):
        raise Problem("forbidden", 403)
    return role


def list_organizations(db: Session) -> list[PlatformOrg]:
    return [
        PlatformOrg.model_validate(row)
        for row in db.execute(
            text("""
        SELECT o.id,o.name,coalesce(u.email,i.email) AS email,u.id IS NULL AS pending
        FROM organizations o LEFT JOIN memberships m ON m.org_id=o.id AND m.role='owner'
        LEFT JOIN users u ON u.id=m.user_id LEFT JOIN invitations i ON i.org_id=o.id AND i.role='owner'
        ORDER BY o.name,o.id
    """)
        ).mappings()
    ]


def create_organization(db: Session, data: Organization) -> Link:
    org_id = db.execute(
        text("INSERT INTO organizations(name) VALUES (:name) RETURNING id"),
        {"name": data.name},
    ).scalar_one()
    return issue_link(db, org_id, data.email, "owner")


def reissue(db: Session, org_id: UUID) -> Link:
    db.execute(
        text("SELECT id FROM organizations WHERE id=:org FOR UPDATE"), {"org": org_id}
    )
    email = db.scalar(
        text("SELECT email FROM invitations WHERE org_id=:org AND role='owner'"),
        {"org": org_id},
    )
    if not email:
        raise Problem()
    return issue_link(db, org_id, email, "owner")


def invite(db: Session, org_id: UUID, data: Invite) -> Link:
    if db.scalar(
        text("""
        SELECT 1 FROM memberships m JOIN users u ON u.id=m.user_id
        WHERE m.org_id=:org AND u.email=:email
    """),
        {"org": org_id, "email": data.email.lower()},
    ):
        raise Problem("already_member", 409)
    return issue_link(db, org_id, data.email, data.role)


def issue_link(db: Session, org_id: UUID, email: str, role: Role) -> Link:
    token = secrets.token_urlsafe(32)
    expires = db.execute(
        text("""
        INSERT INTO invitations(org_id,email,role,digest,expires)
        VALUES(:org,:email,:role,:digest,now()+interval '48 hours')
        ON CONFLICT(org_id,email) DO UPDATE SET id=gen_random_uuid(),role=excluded.role,
        digest=excluded.digest,expires=excluded.expires RETURNING expires
    """),
        {"org": org_id, "email": email.lower(), "role": role, "digest": digest(token)},
    ).scalar_one()
    return Link(token=token, org_id=org_id, expires=expires)


def accept(db: Session, data: Accept) -> tuple[UUID, UUID]:
    params = {"digest": digest(data.token)}
    # Take locks in the same order as reissue, then consume once.
    db.execute(
        text("""
        SELECT o.id FROM organizations o JOIN invitations i ON i.org_id=o.id
        WHERE i.digest=:digest FOR UPDATE OF o
    """),
        params,
    )
    invitation = db.execute(
        text("""
        DELETE FROM invitations WHERE digest=:digest AND expires>clock_timestamp()
        RETURNING org_id,email,role
    """),
        params,
    ).one_or_none()
    if not invitation:
        raise Problem("invalid_invitation", 400)
    existing = db.execute(
        text("SELECT id,password_hash FROM users WHERE email=:email FOR UPDATE"),
        {"email": invitation.email},
    ).one_or_none()
    if existing:
        limit("login:" + invitation.email)
        verify(existing.password_hash, data.password)
        user_id = existing.id
    else:
        user_id = db.execute(
            text("""
            INSERT INTO users(email,name,password_hash) VALUES (:email,:name,:hash) RETURNING id
        """),
            {
                "email": invitation.email,
                "name": data.name,
                "hash": hasher.hash(data.password.get_secret_value()),
            },
        ).scalar_one()
    db.execute(
        text("INSERT INTO memberships(org_id,user_id,role) VALUES (:org,:user,:role)"),
        {"org": invitation.org_id, "user": user_id, "role": invitation.role},
    )
    return user_id, invitation.org_id
