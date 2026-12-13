from typing import Literal
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.orm import Session

from service.errors import Problem
from service.identity import digest
from service.schemas import (
    Access,
    Change,
    Directory,
    EditNode,
    Grants,
    Invitation,
    Member,
    MemberState,
    Node,
    NodeInfo,
    Preview,
    Role,
)

type Kind = Literal["branches", "teams"]


def nodes(db: Session, org: UUID, kind: Kind) -> list[NodeInfo]:
    query = (
        "SELECT id,name,parent_id FROM branches WHERE org_id=:org ORDER BY name,id"
        if kind == "branches"
        else "SELECT id,name,parent_id FROM teams WHERE org_id=:org ORDER BY name,id"
    )
    return [
        NodeInfo.model_validate(row)
        for row in db.execute(text(query), {"org": org}).mappings()
    ]


def members(db: Session, org: UUID, user: UUID | None = None) -> list[Member]:
    rows = db.execute(
        text("""
        SELECT u.id,u.name,u.email,m.role,m.active,
          ARRAY(SELECT team_id FROM assignments a WHERE a.org_id=:org AND a.user_id=u.id ORDER BY team_id) AS teams,
          json_build_object(
            'common', EXISTS(SELECT FROM grants g WHERE g.org_id=:org AND g.user_id=u.id AND branch_id IS NULL AND team_id IS NULL),
            'branches', ARRAY(SELECT branch_id FROM grants g WHERE g.org_id=:org AND g.user_id=u.id AND branch_id IS NOT NULL),
            'teams', ARRAY(SELECT team_id FROM grants g WHERE g.org_id=:org AND g.user_id=u.id AND team_id IS NOT NULL)
          ) AS grants
        FROM memberships m JOIN users u ON m.user_id=u.id
        WHERE m.org_id=:org AND (CAST(:user AS uuid) IS NULL OR u.id=:user) ORDER BY u.name,u.id
    """),
        {"org": org, "user": user},
    )
    return [Member.model_validate(row) for row in rows.mappings()]


def directory(db: Session, org: UUID) -> Directory:
    invitations = [
        Invitation.model_validate(row)
        for row in db.execute(
            text("""
        SELECT id,role,email,expires FROM invitations WHERE org_id=:org AND expires>now() ORDER BY email
    """),
            {"org": org},
        ).mappings()
    ]
    return Directory(
        branches=nodes(db, org, "branches"),
        teams=nodes(db, org, "teams"),
        members=members(db, org),
        invitations=invitations,
    )


def scopes(branches: list[NodeInfo], teams: list[NodeInfo]) -> dict[UUID, set[UUID]]:
    parents = {item.id: item.parent_id for item in branches}
    by_team: dict[UUID, set[UUID]] = {}
    for node in branches + teams:
        ancestors: set[UUID] = set()
        current = node.parent_id
        while current is not None:
            if current in ancestors or current == node.id:
                raise Problem("cycle", 409)
            if current not in parents:
                raise Problem()
            ancestors.add(current)
            current = parents[current]
        by_team[node.id] = ancestors
    return by_team


def readable(member: Member, tree: dict[UUID, set[UUID]]) -> set[UUID]:
    return (
        {item for team in member.teams for item in tree[team]}
        if member.active
        else set()
    )


def publication_grants(member: Member, allowed: set[UUID]) -> Grants:
    if not member.active:
        return Grants()
    return Grants(
        common=member.grants.common or member.role != "member",
        branches=[item for item in member.grants.branches if item in allowed],
        teams=[item for item in member.grants.teams if item in member.teams],
    )


def access(db: Session, org: UUID, user: UUID) -> Access:
    personal = members(db, org, user)
    if not personal or not personal[0].active:
        raise Problem()
    member = personal[0]
    branches = nodes(db, org, "branches")
    teams = [node for node in nodes(db, org, "teams") if node.id in member.teams]
    allowed = readable(member, scopes(branches, teams))
    return Access(
        branches=[node for node in branches if node.id in allowed],
        teams=teams,
        grants=publication_grants(member, allowed),
    )


def update_member(
    db: Session, org: UUID, target: UUID, data: MemberState, acting_id: UUID, role: Role
) -> None:
    existing = members(db, org, target)
    if not existing:
        raise Problem()
    old = existing[0]
    if (old.role == "owner" or data.role == "owner") and (
        old.role != data.role or role != "owner" or not data.active
    ):
        raise Problem("protected_owner", 403)
    if target == acting_id and (not data.active or data.role != old.role):
        raise Problem("self_change", 403)
    team_ids = {n.id for n in nodes(db, org, "teams")}
    branch_ids = {n.id for n in nodes(db, org, "branches")}
    if not (
        set(data.teams + data.grants.teams) <= team_ids
        and set(data.grants.branches) <= branch_ids
    ):
        raise Problem()
    params = {"org": org, "user": target}
    db.execute(
        text(
            "UPDATE memberships SET role=:role,active=:active WHERE org_id=:org AND user_id=:user"
        ),
        {**params, "role": data.role, "active": data.active},
    )
    db.execute(
        text("DELETE FROM assignments WHERE org_id=:org AND user_id=:user"), params
    )
    db.execute(text("DELETE FROM grants WHERE org_id=:org AND user_id=:user"), params)
    if data.teams:
        db.execute(
            text(
                "INSERT INTO assignments(org_id,user_id,team_id) VALUES (:org,:user,:team)"
            ),
            [{**params, "team": team} for team in set(data.teams)],
        )
    grants: list[tuple[UUID | None, UUID | None]] = [
        (branch, None) for branch in set(data.grants.branches)
    ]
    grants.extend((None, team) for team in set(data.grants.teams))
    if data.grants.common:
        grants.append((None, None))
    if grants:
        db.execute(
            text(
                "INSERT INTO grants(org_id,user_id,branch_id,team_id) VALUES (:org,:user,:branch,:team)"
            ),
            [{**params, "branch": branch, "team": team} for branch, team in grants],
        )


def validate_parent(db: Session, org: UUID, kind: Kind, parent: UUID | None) -> None:
    if kind == "teams" and parent is None:
        raise Problem("branch_required", 422)
    if parent and not db.scalar(
        text("SELECT 1 FROM branches WHERE org_id=:org AND id=:parent"),
        {"org": org, "parent": parent},
    ):
        raise Problem()


def create_node(db: Session, org: UUID, kind: Kind, data: Node) -> NodeInfo:
    validate_parent(db, org, kind, data.parent_id)
    query = (
        "INSERT INTO branches(org_id,name,parent_id) VALUES(:org,:name,:parent) RETURNING id"
        if kind == "branches"
        else "INSERT INTO teams(org_id,name,parent_id) VALUES(:org,:name,:parent) RETURNING id"
    )
    ident = db.execute(
        text(query), {"org": org, "name": data.name, "parent": data.parent_id}
    ).scalar_one()
    return NodeInfo(id=ident, name=data.name, parent_id=data.parent_id)


def preview(db: Session, org: UUID, kind: Kind, target: UUID, data: Node) -> Preview:
    validate_parent(db, org, kind, data.parent_id)
    branches = nodes(db, org, "branches")
    teams = nodes(db, org, "teams")
    current = next(
        (x for x in (branches if kind == "branches" else teams) if x.id == target), None
    )
    if not current:
        raise Problem()
    before = scopes(branches, teams)
    original = current.parent_id
    current.parent_id = data.parent_id
    after = scopes(branches, teams)
    names = {branch.id: branch.name for branch in branches}

    def path(branch: UUID) -> str:
        return " / ".join(
            [
                names[item]
                for item in sorted(before[branch], key=lambda item: len(before[item]))
            ]
            + [names[branch]]
        )

    changes: list[Change] = []
    for person in members(db, org):
        old = readable(person, before)
        new = readable(person, after)
        if old != new:
            changes.append(
                Change(
                    email=person.email,
                    lost=sorted(map(path, old - new)),
                    gained=sorted(map(path, new - old)),
                )
            )
    # A concurrent edit must not silently change the impact confirmed on screen.
    confirmation = (
        ""
        if original == data.parent_id
        else digest(f"{org}/{kind}/{target}/{original}/{data.parent_id}/{changes!r}")
    )
    return Preview(changes=changes, confirmation=confirmation)


def edit_node(db: Session, org: UUID, kind: Kind, target: UUID, data: EditNode) -> None:
    impact = preview(db, org, kind, target, data)
    if impact.confirmation and impact.confirmation != data.confirmation:
        raise Problem("preview_required", 409)
    query = (
        "UPDATE branches SET name=:name,parent_id=:parent WHERE org_id=:org AND id=:target"
        if kind == "branches"
        else "UPDATE teams SET name=:name,parent_id=:parent WHERE org_id=:org AND id=:target"
    )
    db.execute(
        text(query),
        {"org": org, "target": target, "parent": data.parent_id, "name": data.name},
    )


def delete_node(db: Session, org: UUID, kind: Kind, target: UUID) -> None:
    query = (
        "DELETE FROM branches WHERE org_id=:org AND id=:target RETURNING id"
        if kind == "branches"
        else "DELETE FROM teams WHERE org_id=:org AND id=:target RETURNING id"
    )
    if not db.scalar(text(query), {"org": org, "target": target}):
        raise Problem()
