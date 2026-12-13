"""Audience-bound folders. Every mutation runs under the organization lock."""

from uuid import UUID

from sqlalchemy import text
from sqlalchemy.orm import Session

from service import schemas as s
from service.errors import Problem
from service.visibility import AUDIENCE, EDITABLE, Visibility

MAX_DEPTH = 12

FIELDS = (
    """d.id,d.root,d.parent_id,d.team_id,d.branch_id,d.archive_root IS NOT NULL AS archived,
      CASE WHEN NOT d.root THEN d.name
           WHEN d.team_id IS NOT NULL THEN (SELECT name FROM teams WHERE org_id=d.org_id AND id=d.team_id)
           WHEN d.branch_id IS NOT NULL THEN (SELECT name FROM branches WHERE org_id=d.org_id AND id=d.branch_id)
           ELSE (SELECT name FROM organizations WHERE id=d.org_id) END AS name,
      EXISTS(SELECT FROM folders f WHERE f.org_id=d.org_id AND f.parent_id=d.id AND f.archive_root IS NULL) AS has_children, """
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
    *,
    roots: bool = False,
    parent_id: UUID | None = None,
) -> s.FolderPage:
    if (roots and parent_id) or (archived and (parent_id or roots)):
        raise Problem("invalid", 422)
    selection = s.Selection(
        team_id=scope.team_id, branch_id=scope.branch_id, folder_id=parent_id
    )
    condition = LIST + " AND d.root=:roots"
    if parent_id:
        condition += " AND d.parent_id=:parent"
    params = {
        **rights.filter(db, selection),
        "roots": roots,
        "parent": parent_id,
        "archived": archived,
        "offset": offset,
        "limit": limit,
    }
    total = db.scalar(text("SELECT count(*)" + condition), params)
    rows = db.execute(
        text(
            "SELECT * FROM (SELECT "
            + FIELDS
            + condition
            + ") AS visible ORDER BY (root AND team_id IS NULL AND branch_id IS NULL) DESC,lower(name),id LIMIT :limit OFFSET :offset"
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
    read_only: bool = False,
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
    if not read_only:
        if not result.editable:
            raise Problem("forbidden", 403)
        if result.root and expected is None:
            raise Problem("audience_root", 409)
    return result


def trail(db: Session, rights: Visibility, selection: s.Selection) -> s.FolderPath:
    if not selection.folder_id:
        raise Problem("invalid", 422)
    rights.filter(db, selection)
    nodes = [folder(db, rights, selection.folder_id, read_only=True)]
    while parent := nodes[-1].parent_id:
        if len(nodes) > MAX_DEPTH:
            raise Problem("folder_depth", 409)
        nodes.append(folder(db, rights, parent, read_only=True))
    root = nodes[-1]
    hierarchy = {
        node.id: node for node in [*rights.access.branches, *rights.access.teams]
    }
    audience = root.team_id or root.branch_id
    names: list[str] = []
    while audience:
        node = hierarchy.get(audience)
        if not node or len(names) >= len(hierarchy):
            raise Problem()
        names.append(node.name)
        audience = node.parent_id
    organization = db.execute(
        text("SELECT name FROM organizations WHERE id=:org"), {"org": rights.org}
    ).scalar_one()
    return s.FolderPath(
        trail=nodes[::-1], audience_path=[organization, *reversed(names)]
    )


def destination(
    db: Session, rights: Visibility, scope: s.Scope, parent: UUID | None
) -> list[s.Folder]:
    rights.filter(db, scope)
    if not rights.can_edit(scope):
        raise Problem("forbidden", 403)
    path = []
    while parent is not None:
        node = folder(db, rights, parent, expected=scope)
        if node.root:
            break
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
