"""Serialize one request without holding an organization lock during inference."""

from dataclasses import dataclass
from uuid import UUID, uuid4

from sqlalchemy import text
from sqlalchemy.orm import Session

from service import conversations, identity
from service import schemas as s
from service.errors import Problem
from service.visibility import visibility


@dataclass(frozen=True)
class Reservation:
    org: UUID
    user: UUID
    key: UUID
    lease: UUID

    def params(self) -> dict[str, UUID]:
        return {
            "org": self.org,
            "user": self.user,
            "key": self.key,
            "lease": self.lease,
        }

    def release(self, db: Session) -> None:
        db.execute(
            text("""DELETE FROM answer_requests
          WHERE org_id=:org AND user_id=:user AND request_id=:key AND lease=:lease"""),
            self.params(),
        )

    def accept(self, db: Session, query: s.Ask, result: s.Transcript) -> None:
        # Fence a response that arrives after recovery, in the same transaction
        # as the turn and dependencies so even a new conversation rolls back.
        if not db.scalar(
            text("""UPDATE answer_requests
            SET conversation_id=:conversation, turn_id=:turn, started=:started, updated=:updated,
                lease=NULL, expires_at=NULL
            WHERE org_id=:org AND user_id=:user AND request_id=:key
              AND lease=:lease AND expires_at>clock_timestamp() RETURNING turn_id"""),
            {
                **self.params(),
                "conversation": result.id,
                "turn": result.turns[-1].id,
                "started": query.conversation_id is None,
                "updated": result.updated,
            },
        ):
            raise Problem("answer_in_progress", 409)


def reserve(
    db: Session, org: UUID, actor: identity.Actor, query: s.Ask, key: UUID
) -> s.Transcript | Reservation:
    rights = visibility(db, org, actor, lock=True)
    attempt = Reservation(org, actor.id, key, uuid4())
    # Only an expired reservation can be reused. A deleted turn leaves a
    # permanent empty receipt, distinct from an abandoned request.
    if db.scalar(
        text("""INSERT INTO answer_requests(org_id,user_id,request_id,lease,expires_at)
          VALUES (:org,:user,:key,:lease,clock_timestamp()+interval '2 minutes')
          ON CONFLICT(org_id,user_id,request_id) DO UPDATE
             SET lease=excluded.lease,expires_at=excluded.expires_at
             WHERE answer_requests.lease IS NOT NULL AND answer_requests.expires_at<=clock_timestamp()
          RETURNING lease"""),
        attempt.params(),
    ):
        rights.filter(db, query)
        return attempt
    row = db.execute(
        text("""SELECT conversation_id,turn_id,started,updated,lease FROM answer_requests
         WHERE org_id=:org AND user_id=:user AND request_id=:key"""),
        attempt.params(),
    ).one()
    if row.lease is not None:
        raise Problem("answer_in_progress", 409)
    if row.turn_id is None:
        raise Problem()
    result = conversations.transcript(
        db, rights, row.conversation_id, through=row.turn_id
    )
    turn = result.turns[-1]
    if turn.id != row.turn_id:
        # The conversation can still contain older readable turns.
        raise Problem()
    original = s.Ask(
        question=turn.question,
        mode=turn.requested_mode,
        conversation_id=None if row.started else result.id,
        team_id=result.team_id,
        branch_id=result.branch_id,
        folder_id=result.folder_id,
        include_subfolders=result.include_subfolders,
        document_ids=result.document_ids,
    )
    if original.model_dump() != query.model_dump():
        raise Problem("conflict", 409)
    result.updated = row.updated
    return result
