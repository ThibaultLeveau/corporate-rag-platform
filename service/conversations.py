import json
from uuid import UUID, uuid4

from sqlalchemy import text
from sqlalchemy.orm import Session

from service import schemas as s
from service.errors import Problem
from service.retrieval import Dependency
from service.visibility import VISIBLE, Visibility

READABLE_TURNS = (
    """ FROM turns t WHERE t.org_id=:org AND t.conversation_id=:conversation
    AND NOT EXISTS (SELECT FROM dependencies dep WHERE
      dep.org_id=t.org_id AND dep.turn_id=t.id AND NOT EXISTS (
      SELECT FROM documents d WHERE """
    + VISIBLE
    + """
      AND d.id=dep.document_id AND d.published=dep.version))"""
)


def transcript(
    db: Session,
    rights: Visibility,
    conversation: UUID,
    *,
    preview: bool = False,
    through: UUID | None = None,
) -> s.Transcript:
    key = {"org": rights.org, "user": rights.user, "conversation": conversation}
    row = db.execute(
        text("""SELECT c.branch_id,c.team_id,c.updated,c.selected_count,c.folder_id,c.include_subfolders,
           ARRAY(SELECT s.document_id FROM conversation_documents s
                 WHERE (s.org_id,s.conversation_id)=(c.org_id,c.id)) AS document_ids
          FROM conversations c WHERE c.org_id=:org AND c.user_id=:user AND c.id=:conversation"""),
        key,
    ).one_or_none()
    if not row or len(row.document_ids) != row.selected_count:
        raise Problem()
    scope = s.Selection(
        branch_id=row.branch_id,
        team_id=row.team_id,
        folder_id=row.folder_id,
        include_subfolders=row.include_subfolders,
        document_ids=row.document_ids or None,
    )
    params = {**rights.filter(db, scope), **key}
    # A recovered turn can be older than the latest 100. Apply the same
    # dependency check to every visible turn up to that exact boundary.
    bound = ""
    if through is not None:
        bound = """ AND (t.created,t.id) <= (SELECT created,id FROM turns
            WHERE org_id=:org AND conversation_id=:conversation AND id=:through)"""
        params["through"] = through
    turns = [
        s.Turn.model_validate(item)
        for item in db.execute(
            text(
                """SELECT id,question,answer,abstained,citations,requested_mode,public_sources,
                    (SELECT checkpoint->'journal' FROM research_runs r WHERE r.org_id=t.org_id AND r.turn_id=t.id) AS research,
                    CASE WHEN EXISTS(SELECT FROM research_runs r WHERE r.org_id=t.org_id AND r.turn_id=t.id)
                         THEN 'deep_think' ELSE 'fast' END AS mode,
                    ARRAY(SELECT json_build_object('document_id',dep.document_id,'title',d.title,
                                      'version',dep.version,'excluded_pages',v.excluded_pages,'logical_parts',v.format IN ('docx','odt','rtf','doc','pages'))
                    FROM dependencies dep JOIN documents d ON (d.org_id,d.id)=(dep.org_id,dep.document_id)
                    JOIN versions v ON (v.org_id,v.document_id,v.number)=(dep.org_id,dep.document_id,dep.version)
                    WHERE dep.org_id=t.org_id AND dep.turn_id=t.id AND cardinality(v.excluded_pages)>0
                    ORDER BY d.title,d.id) AS partial_sources"""
                + READABLE_TURNS
                + bound
                + " ORDER BY created DESC,id DESC LIMIT :amount"
            ),
            {**params, "amount": 1 if preview else 100},
        ).mappings()
    ]
    if not turns:
        raise Problem()
    return s.Transcript(
        id=conversation,
        updated=row.updated,
        preview=turns[0].question[:100],
        **scope.model_dump(),
        turns=list(reversed(turns)),
    )


def history(
    db: Session, rights: Visibility, offset: int, limit: int
) -> list[s.Conversation]:
    # Skip inaccessible and fully redacted conversations before pagination.
    keys = db.execute(
        text("""SELECT id FROM conversations WHERE org_id=:org AND user_id=:user
                       ORDER BY updated DESC,id"""),
        {"org": rights.org, "user": rights.user},
    )
    results = []
    for key in keys:
        try:
            visible = transcript(db, rights, key.id, preview=True)
        except Problem:
            continue
        if offset:
            offset -= 1
            continue
        results.append(
            s.Conversation.model_validate(visible.model_dump(exclude={"turns"}))
        )
        if len(results) == limit:
            break
    return results


def context(
    db: Session, rights: Visibility, query: s.Ask
) -> tuple[list[s.Turn], set[Dependency]]:
    if query.conversation_id is None:
        return [], set()
    previous = transcript(db, rights, query.conversation_id)
    if (
        previous.branch_id,
        previous.team_id,
        previous.folder_id,
        previous.include_subfolders,
        previous.document_ids,
    ) != (
        query.branch_id,
        query.team_id,
        query.folder_id,
        query.include_subfolders,
        query.document_ids,
    ):
        raise Problem()
    turns = previous.turns[-3:]
    dependencies = db.execute(
        text("""SELECT DISTINCT document_id,version FROM dependencies
        WHERE org_id=:org AND turn_id=ANY(CAST(:ids AS uuid[]))"""),
        {"org": rights.org, "ids": [t.id for t in turns]},
    )
    return turns, {(r.document_id, r.version) for r in dependencies}


def record(
    db: Session,
    rights: Visibility,
    query: s.Ask,
    answer: str,
    citations: list[UUID],
    used: set[Dependency],
    *,
    public: list[s.PublicSource] | None = None,
    research_id: UUID | None = None,
) -> s.Transcript:
    conversation = query.conversation_id or uuid4()
    key = {"org": rights.org, "user": rights.user, "conversation": conversation}
    if not query.conversation_id:
        db.execute(
            text("""INSERT INTO conversations(org_id,id,user_id,branch_id,team_id,folder_id,include_subfolders,selected_count)
            VALUES (:org,:conversation,:user,:branch,:team,:folder,:subfolders,:selected)"""),
            {
                **key,
                "branch": query.branch_id,
                "team": query.team_id,
                "folder": query.folder_id,
                "subfolders": query.include_subfolders,
                "selected": len(query.document_ids or []),
            },
        )
        if query.document_ids:
            db.execute(
                text("""INSERT INTO conversation_documents(org_id,conversation_id,document_id)
                      VALUES (:org,:conversation,:doc)"""),
                [{**key, "doc": doc} for doc in query.document_ids],
            )
    elif not db.scalar(
        text("""UPDATE conversations SET updated=clock_timestamp()
        WHERE org_id=:org AND user_id=:user AND id=:conversation RETURNING id"""),
        key,
    ):
        raise Problem()
    turn = uuid4()
    db.execute(
        text("""INSERT INTO turns(org_id,id,conversation_id,question,answer,citations,abstained,requested_mode,public_sources)
              VALUES (:org,:turn,:conversation,:question,:answer,:citations,:abstained,:mode,CAST(:public AS jsonb))"""),
        {
            **key,
            "turn": turn,
            "question": query.question,
            "answer": answer,
            "citations": citations,
            "abstained": not citations and not public,
            "mode": query.mode,
            "public": json.dumps([p.model_dump() for p in public or []]),
        },
    )
    if used:
        db.execute(
            text("""INSERT INTO dependencies(org_id,turn_id,document_id,version)
             VALUES (:org,:turn,:doc,:version)"""),
            [
                {"org": rights.org, "turn": turn, "doc": doc, "version": version}
                for doc, version in used
            ],
        )
    if research_id and not db.scalar(
        text("""UPDATE research_runs SET turn_id=:turn,conversation_id=:conversation
                WHERE org_id=:org AND user_id=:user AND id=:run AND available IS NULL RETURNING id"""),
        {**key, "run": research_id, "turn": turn},
    ):
        raise Problem()
    result = transcript(db, rights, conversation)
    if result.turns[-1].id != turn:
        raise Problem()
    return result
