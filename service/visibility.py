"""One definition of selectable scopes, readable audiences and publication rights."""

from dataclasses import dataclass
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.orm import Session

from service import directory, identity
from service.errors import Problem
from service.schemas import Access, Scope, Selection

# Both NULL means an organization publication, selectable only in Global.
AUDIENCE = """d.org_id=:org AND (
    (d.team_id IS NULL AND d.branch_id IS NULL AND :common)
    OR d.team_id=ANY(CAST(:teams AS uuid[]))
    OR d.branch_id=ANY(CAST(:branches AS uuid[])))"""

EDITABLE = """COALESCE(((d.team_id IS NULL AND d.branch_id IS NULL AND :edit_common)
    OR d.team_id=ANY(CAST(:edit_teams AS uuid[]))
    OR d.branch_id=ANY(CAST(:edit_branches AS uuid[]))),false)"""

# Re-evaluate the deadline in every statement, including after slow model calls.
# PostgreSQL now() would freeze it at the start of the transaction.
CURRENT = "(d.expires_at IS NULL OR d.expires_at>clock_timestamp())"

VISIBLE = (
    AUDIENCE
    + " AND "
    + CURRENT
    + """
    AND d.archived=:archived AND (NOT :archived OR (d.archive_root IS NULL AND """
    + EDITABLE
    + """))
    AND (CAST(:selected_folders AS uuid[]) IS NULL OR d.folder_id=ANY(CAST(:selected_folders AS uuid[])))
    AND (CAST(:selected_docs AS uuid[]) IS NULL OR d.id=ANY(CAST(:selected_docs AS uuid[])))"""
)

# Every edge has the same audience by composite foreign key. Never start a
# traversal from an inaccessible or archived folder, even when it is empty.
FOLDER_SCOPE = (
    """WITH RECURSIVE tree(id) AS (
    SELECT d.id FROM folders d WHERE """
    + AUDIENCE
    + """
        AND d.id=:folder AND d.archive_root IS NULL
    UNION
    SELECT f.id FROM tree t JOIN folders f ON f.parent_id=t.id
        WHERE :include_subfolders AND f.org_id=:org AND f.archive_root IS NULL
) SELECT id FROM tree"""
)


@dataclass(frozen=True)
class Visibility:
    org: UUID
    user: UUID
    access: Access

    def require_contributor(self) -> None:
        grants = self.access.grants
        if not (grants.common or grants.teams or grants.branches):
            raise Problem("forbidden", 403)

    def can_edit(self, audience: Scope) -> bool:
        grants = self.access.grants
        if audience.team_id:
            return audience.team_id in grants.teams
        if audience.branch_id:
            return audience.branch_id in grants.branches
        return grants.common

    def filter(
        self,
        db: Session,
        scope: Scope,
        *,
        archived: bool = False,
        common_only: bool = False,
        audience_root_id: UUID | None = None,
    ) -> dict[str, object]:
        branches = {b.id for b in self.access.branches}
        teams = {t.id for t in self.access.teams}
        if common_only:
            if scope.team_id or scope.branch_id:
                raise Problem("invalid", 422)
            branches.clear()
            teams.clear()
        elif scope.team_id:
            if scope.team_id not in teams:
                raise Problem()
            teams = {scope.team_id}
            branches = set()
        elif scope.branch_id:
            if scope.branch_id not in branches:
                raise Problem()
            tree = directory.scopes(self.access.branches, self.access.teams)
            branches = {
                b
                for b in branches
                if b == scope.branch_id or scope.branch_id in tree[b]
            }
            teams = {t for t in teams if scope.branch_id in tree[t]}
        selected = scope.document_ids if isinstance(scope, Selection) else None
        params: dict[str, object] = {
            "org": self.org,
            "user": self.user,
            "common": not (scope.branch_id or scope.team_id),
            "teams": list(teams),
            "branches": list(branches),
            "selected_docs": selected,
            "selected_folders": None,
            "archived": archived,
            "edit_common": self.access.grants.common,
            "edit_teams": self.access.grants.teams,
            "edit_branches": self.access.grants.branches,
        }
        # A specific audience further narrows the chosen scope. Check this
        # before traversing a folder or validating any document identifiers.
        if audience_root_id is not None:
            root = db.execute(
                text(
                    "SELECT branch_id,team_id FROM folders d WHERE "
                    + AUDIENCE
                    + " AND d.id=:root AND d.root AND d.archive_root IS NULL"
                ),
                {**params, "root": audience_root_id},
            ).one_or_none()
            if root is None:
                raise Problem()
            params.update(
                common=not (root.team_id or root.branch_id),
                teams=[root.team_id] if root.team_id else [],
                branches=[root.branch_id] if root.branch_id else [],
            )
        if archived and isinstance(scope, Selection) and (scope.folder_id or selected):
            raise Problem("invalid", 422)
        if isinstance(scope, Selection) and scope.folder_id:
            folders = list(
                db.scalars(
                    text(FOLDER_SCOPE),
                    {
                        **params,
                        "folder": scope.folder_id,
                        "include_subfolders": scope.include_subfolders,
                    },
                )
            )
            if not folders:
                raise Problem()
            params["selected_folders"] = folders
        # Validate even the unranked members of the requested set. This gate
        # also covers abstentions, history previews and changes during inference.
        if selected is not None:
            count = db.scalar(
                text(
                    "SELECT count(*) FROM documents d WHERE d.published IS NOT NULL AND "
                    + VISIBLE
                ),
                params,
            )
            if count != len(selected):
                raise Problem()
        return params


def visibility(
    db: Session, org: UUID, actor: identity.Actor, *, lock: bool = False
) -> Visibility:
    identity.authorize(db, actor, org, "read", lock=lock)
    if not db.scalar(
        text("""SELECT 1 FROM sessions WHERE digest=:digest AND user_id=:user
                          AND selected=:org AND expires>clock_timestamp()"""),
        {"digest": actor.digest, "user": actor.id, "org": org},
    ):
        raise Problem()
    return Visibility(org, actor.id, directory.access(db, org, actor.id))
