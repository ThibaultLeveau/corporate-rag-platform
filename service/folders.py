"""Audience-bound folders. Every mutation runs under the organization lock."""

from uuid import UUID

from sqlalchemy import text
from sqlalchemy.orm import Session

from service import schemas as s
from service.errors import Problem
from service.visibility import AUDIENCE, EDITABLE, Visibility

MAX_DEPTH = 12

FIELDS = (
    """d.id,d.name,d.parent_id,d.team_id,d.branch_id,d.archive_root IS NOT NULL AS archived, """
    + EDITABLE
    + " AS editable"
)
LIST = (
    " FROM folders d WHERE "
    + AUDIENCE
    + """ AND (
  (NOT :archived AND d.archive_root IS NULL)
  OR (:archived AND d.archive_root=d.id AND """
    + EDITABLE
    + """))"""
)


def folders(
    db: Session,
    rights: Visibility,
    scope: s.Scope,
    archived: bool,
    offset: int,
    limit: int,
) -> s.FolderPage:
    params = {
        **rights.filter(db, scope),
        "archived": archived,
        "offset": offset,
        "limit": limit,
    }
    total = db.scalar(text("SELECT count(*)" + LIST), params)
    rows = db.execute(
        text(
            "SELECT "
            + FIELDS
            + LIST
            + " ORDER BY lower(d.name),d.id LIMIT :limit OFFSET :offset"
        ),
        params,
    ).mappings()
    return s.FolderPage(total=total, items=[s.Folder.model_validate(r) for r in rows])


def folder(
    db: Session,
    rights: Visibility,
    ident: UUID,
    *,
    archived: bool = False,
    expected: s.Scope | None = None,
) -> s.Folder:
    row = (
        db.execute(
            text("SELECT " + FIELDS + LIST + " AND d.id=:id"),
            {**rights.filter(db, s.Scope()), "id": ident, "archived": archived},
        )
        .mappings()
        .one_or_none()
    )
    if not row:
        raise Problem()
    result = s.Folder.model_validate(row)
    if expected and (result.branch_id, result.team_id) != (
        expected.branch_id,
        expected.team_id,
    ):
        raise Problem()
    if not result.editable:
        raise Problem("forbidden", 403)
    return result


def destination(
    db: Session, rights: Visibility, scope: s.Scope, parent: UUID | None
) -> list[s.Folder]:
    rights.filter(db, scope)
    if not rights.can_edit(scope):
        raise Problem("forbidden", 403)
    path = []
    while parent is not None:
        node = folder(db, rights, parent, expected=scope)
        path.append(node)
        if len(path) > MAX_DEPTH:
            raise Problem("folder_depth", 409)
        parent = node.parent_id
    return path


def create(db: Session, rights: Visibility, data: s.FolderInput) -> s.Folder:
    if len(destination(db, rights, data, data.parent_id)) >= MAX_DEPTH:
        raise Problem("folder_depth", 409)
    ident = db.execute(
        text("""INSERT INTO folders(org_id,parent_id,branch_id,team_id,name)
            VALUES (:org,:parent_id,:branch_id,:team_id,:name) RETURNING id"""),
        {**data.model_dump(), "org": rights.org},
    ).scalar_one()
    return folder(db, rights, ident)


def rename(db: Session, rights: Visibility, ident: UUID, name: str) -> s.Folder:
    folder(db, rights, ident)
    db.execute(
        text("UPDATE folders SET name=:name WHERE org_id=:org AND id=:id"),
        {"org": rights.org, "id": ident, "name": name},
    )
    return folder(db, rights, ident)


def delete(db: Session, rights: Visibility, ident: UUID) -> None:
    folder(db, rights, ident)
    params = {"org": rights.org, "id": ident}
    if db.scalar(
        text("""SELECT EXISTS(SELECT FROM folders WHERE org_id=:org AND parent_id=:id)
                OR EXISTS(SELECT FROM documents WHERE org_id=:org AND folder_id=:id)"""),
        params,
    ):
        raise Problem("in_use", 409)
    db.execute(text("DELETE FROM folders WHERE org_id=:org AND id=:id"), params)
