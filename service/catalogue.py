"""Library search and facets over the same permission-checked set of publications."""

from datetime import date
from typing import Annotated, Literal
from uuid import UUID

from pydantic import Field, StringConstraints
from sqlalchemy import text
from sqlalchemy.orm import Session

from service import directory, folders, library, maintenance
from service import schemas as s
from service.blocks import FileType
from service.errors import Problem
from service.visibility import CURRENT, EDITABLE, VISIBLE, Visibility

Language = Annotated[str, StringConstraints(pattern=r"^[a-z]{2,3}(-[A-Z]{2})?$")]
Term = Annotated[
    str,
    StringConstraints(strip_whitespace=True, max_length=96, pattern=r"^[^\x00-\x1f]*$"),
]


class Filters(s.Selection):
    provenance: Literal["internal", "servicenow"] | None = None
    title: str = Field(default="", max_length=96)
    query: Term = ""
    published_only: bool = False
    common_only: bool = False
    audience_root_id: UUID | None = None
    archived: bool = False
    tag: s.Tag | None = None
    state: s.Stage | None = None
    file_type: FileType | Literal["article"] | None = None
    author_id: UUID | None = None
    steward_id: UUID | None = None
    language: Language | None = None
    date_from: date | None = None
    date_to: date | None = None
    due: bool = False
    attention: bool = False
    recent: bool = False
    offset: int = Field(default=0, ge=0, le=1_000_000)
    limit: int = Field(default=25, ge=1, le=100)

    def model_post_init(self, context: object) -> None:
        super().model_post_init(context)
        if self.date_from and self.date_to and self.date_from > self.date_to:
            raise ValueError("Invalid date interval")


class DocumentFilters(Filters):
    batch_ids: list[UUID] | None = Field(
        default=None,
        min_length=1,
        max_length=s.MAX_SELECTION,
        description=(
            "Repeat for up to 50 distinct items in the current library view, including "
            "pending items or editable archives. Mutually exclusive with document_ids. "
            "Any missing or filtered item returns 404 for the whole selection before pagination. "
            "This parameter does not grant access to chat or to group actions."
        ),
    )

    def model_post_init(self, context: object) -> None:
        super().model_post_init(context)
        if self.batch_ids is not None:
            if self.document_ids is not None:
                raise ValueError("Choose one selection")
            if len(set(self.batch_ids)) != len(self.batch_ids):
                raise ValueError("Duplicate document")


class FacetFilters(Filters):
    facet: Literal["tag", "language", "author", "steward", "file_type"]
    match: Term = ""


class FacetValue(s.Payload):
    value: str
    label: str
    count: int


class FacetPage(s.Payload):
    items: list[FacetValue]
    total: int


class DocumentLanguage(maintenance.PolicyRevision):
    language: Language | None


class DocumentAccess(s.Payload):
    audience_path: list[str]
    folder_path: list[str]
    read_via: list[UUID]
    write_via: Literal["role", "grant"] | None
    revision: int | None
    language: Language | None
    author: maintenance.Contributor | None
    steward: maintenance.Contributor | None


# A replacement may be waiting for approval. Its status explains what to
# do next, but searchable text, type, author and date still describe the
# published edition until cutover. Use the upload for a brand new document.
BASE = (
    """ FROM documents d JOIN versions v ON
    (v.org_id,v.document_id,v.number)=(d.org_id,d.id,d.latest)
    JOIN versions edition ON (edition.org_id,edition.document_id,edition.number)=
    (d.org_id,d.id,coalesce(d.published,d.latest)) WHERE """
    + VISIBLE
)
KIND = "CASE WHEN d.article THEN 'article' ELSE edition.format END"
SEARCH = """(strpos(search_fold(d.title),search_fold(:query))>0 OR
   d.title_words @@ plainto_tsquery('simple',search_fold(:query)) OR
   EXISTS (SELECT FROM passages p WHERE
       (p.org_id,p.document_id,p.version)=(d.org_id,d.id,d.published)
       AND p.words @@ plainto_tsquery('simple',search_fold(:query))))"""


def authorized_audiences(roster: maintenance.Roster, person: UUID) -> list[str]:
    return [
        "t" + str(team) if team else "b" + str(branch) if branch else "o"
        for (branch, team), people in roster.items()
        if person in people
    ]


def source(
    db: Session, rights: Visibility, f: Filters, roster: maintenance.Roster
) -> tuple[str, dict[str, object]]:
    params = rights.filter(
        db,
        f,
        archived=f.archived,
        common_only=f.common_only,
        audience_root_id=f.audience_root_id,
    )
    params.update(f.model_dump())
    clauses = [BASE]
    if f.provenance:
        clauses.append(
            "d.sn_connection IS NULL"
            if f.provenance == "internal"
            else "d.sn_connection IS NOT NULL"
        )
    if f.published_only:
        clauses.append("d.published IS NOT NULL")
    if f.title:
        clauses.append("strpos(lower(d.title),lower(:title))>0")
    if f.query:
        clauses.append(SEARCH)
    if f.state:
        clauses.append("v.state=:state")
    if f.tag:
        params["tag"] = f.tag.lower()
        clauses.append("d.tags @> ARRAY[CAST(:tag AS text)]")
    if f.file_type:
        clauses.append(KIND + "=:file_type")
    if f.language:
        clauses.append("d.language=:language")
    if f.date_from:
        clauses.append(
            "edition.created >= (CAST(:date_from AS date) AT TIME ZONE 'UTC')"
        )
    if f.date_to:
        clauses.append(
            "edition.created < ((CAST(:date_to AS date)+1) AT TIME ZONE 'UTC')"
        )
    if f.recent:
        clauses.append("d.updated>=statement_timestamp()-interval '30 days'")
    if f.attention:
        clauses.extend(
            [EDITABLE, "d.sn_connection IS NULL", "v.state IN ('review','failed')"]
        )
    if f.due:
        clauses.extend(
            [
                EDITABLE,
                "d.sn_connection IS NULL",
                "NOT d.archived",
                "d.review_at<=clock_timestamp()",
            ]
        )
    if f.steward_id:
        params["as_steward"] = authorized_audiences(roster, f.steward_id)
        clauses.append(
            "d.steward=:steward_id AND d.audience=ANY(CAST(:as_steward AS text[]))"
        )
    if f.author_id:
        params["as_author"] = authorized_audiences(roster, f.author_id)
        clauses.append(
            "edition.author=:author_id AND d.audience=ANY(CAST(:as_author AS text[]))"
        )
    return " AND ".join(clauses), params


def documents(db: Session, rights: Visibility, f: DocumentFilters) -> s.Library:
    roster = (
        maintenance.contributors(db, rights.org) if f.author_id or f.steward_id else {}
    )
    sql, params = source(db, rights, f, roster)
    if f.batch_ids is not None:
        # Keep the publication-only rule for document_ids. For management,
        # intersect the full catalogue view, including archive edit rights,
        # with the requested rows before counting, ordering or limiting.
        params["selected_docs"] = f.batch_ids
    total = db.scalar(text("SELECT count(*)" + sql), params)
    if f.batch_ids is not None and total != len(f.batch_ids):
        raise Problem()
    rows = db.execute(
        text(
            "SELECT "
            + library.FIELDS
            + ",edition.created AS edition_date,edition.format AS edition_format"
            + sql
            + " ORDER BY d.updated DESC,d.title,d.id LIMIT :limit OFFSET :offset"
        ),
        params,
    ).mappings()
    result = s.Library(items=[], total=total)
    for row in rows:
        meta = dict(row)
        created = meta.pop("edition_date")
        fmt = meta.pop("edition_format")
        doc = library.as_document(meta, rights)
        if doc.published is not None and doc.published != doc.latest.number:
            result.published_editions[doc.id] = s.PublishedEdition(
                number=doc.published, format=fmt, created=created
            )
        result.items.append(doc)
    if f.batch_ids is not None and len(result.items) != len(
        f.batch_ids[f.offset : f.offset + f.limit]
    ):
        # A deadline can pass between the two statements.
        raise Problem()
    return result


def choices(db: Session, rights: Visibility, f: FacetFilters) -> FacetPage:
    people = f.facet in ("author", "steward")
    roster = (
        maintenance.contributors(db, rights.org)
        if people or f.steward_id or f.author_id
        else {}
    )
    sql, params = source(db, rights, f, roster)
    if not people:
        field = {"language": "d.language", "tag": "unnest(d.tags)", "file_type": KIND}[
            f.facet
        ]
        terms = (
            " FROM (SELECT "
            + field
            + " AS value"
            + sql
            + ") terms WHERE value IS NOT NULL AND strpos(search_fold(value),search_fold(:match))>0"
        )
        total = db.scalar(text("SELECT count(DISTINCT value)" + terms), params)
        rows = db.execute(
            text(
                "SELECT value,value AS label,count(*) AS count"
                + terms
                + " GROUP BY value ORDER BY value LIMIT :limit OFFSET :offset"
            ),
            params,
        )
        return FacetPage(
            items=[FacetValue.model_validate(r) for r in rows.mappings()], total=total
        )
    field = "d.steward" if f.facet == "steward" else "edition.author"
    counts = db.execute(
        text(
            "SELECT d.branch_id,d.team_id,"
            + field
            + " AS person,count(*) AS n"
            + sql
            + " GROUP BY d.branch_id,d.team_id,"
            + field
        ),
        params,
    )
    # Aggregate only active contributors for each *current* audience. A
    # transfer or withdrawn delegation must also revoke lookup by old ID.
    items: dict[UUID, FacetValue] = {}
    for row in counts:
        person = roster.get((row.branch_id, row.team_id), {}).get(row.person)
        if person and f.match.casefold() in person.name.casefold():
            if person.id not in items:
                items[person.id] = FacetValue(
                    value=str(person.id), label=person.name, count=0
                )
            items[person.id].count += row.n
    ordered = sorted(items.values(), key=lambda i: (i.label.casefold(), i.value))
    return FacetPage(items=ordered[f.offset : f.offset + f.limit], total=len(ordered))


def access(db: Session, rights: Visibility, doc: UUID) -> DocumentAccess:
    item = library.document(db, rights, doc)
    row = db.execute(
        text(
            "SELECT d.folder_id,d.policy_revision,d.language,d.steward,edition.author"
            + BASE
            + " AND d.id=:doc"
        ),
        {**rights.filter(db, s.Scope()), "doc": doc},
    ).one_or_none()
    if not row:
        raise Problem()
    path = folders.trail(db, rights, s.Selection(folder_id=row.folder_id))
    tree = directory.scopes(rights.access.branches, rights.access.teams)
    teams = [
        team.id
        for team in rights.access.teams
        if item.team_id == team.id or item.branch_id in tree[team.id]
    ]
    via: Literal["role", "grant"] | None = None
    if item.editable:
        via = "grant"
        if (
            not (item.team_id or item.branch_id)
            and directory.members(db, rights.org, rights.user)[0].role != "member"
        ):
            via = "role"
    people = maintenance.contributors(db, rights.org).get(
        (item.branch_id, item.team_id), {}
    )
    return DocumentAccess(
        audience_path=path.audience_path,
        folder_path=[node.name for node in path.trail if not node.root],
        read_via=teams,
        write_via=via,
        revision=row.policy_revision if item.editable else None,
        language=row.language,
        author=people.get(row.author),
        steward=people.get(row.steward),
    )


def declare(
    db: Session, rights: Visibility, doc: UUID, data: DocumentLanguage
) -> DocumentAccess:
    library.document(db, rights, doc, edit=True)
    if not db.scalar(
        text(
            "UPDATE documents d SET language=:language,updated=now() WHERE d.org_id=:org AND d.id=:doc"
            " AND d.policy_revision=:revision AND " + CURRENT + " RETURNING id"
        ),
        {"doc": doc, "org": rights.org, **data.model_dump()},
    ):
        raise Problem("policy_conflict", 409)
    return access(db, rights, doc)
