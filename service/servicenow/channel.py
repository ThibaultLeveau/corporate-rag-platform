"""Private retrieval and one-use display. Neither step accepts a browser identity."""

from datetime import UTC, datetime, timedelta
from time import monotonic
from uuid import UUID, uuid4

from pydantic import ValidationError
from sqlalchemy import text
from sqlalchemy.orm import Session

from service import (
    assistant,
    directory,
    generation,
    identity,
    library,
    research,
    research_plan,
    retrieval,
)
from service import schemas as s
from service.api import origin
from service.db import engine
from service.errors import Problem
from service.servicenow import links, store
from service.servicenow.models import ServiceNowPolicy, Ticket
from service.servicenow.transport import Client, Row, seal, unseal
from service.visibility import Visibility


def authorize(
    db: Session, row: Row, ticket: Ticket, *, verify: bool = False
) -> Visibility:
    now = datetime.now(UTC)
    if ticket.deadline <= now or ticket.deadline > now + timedelta(seconds=65):
        raise Problem("sn_deadline", 409)
    current = (
        db.execute(
            text("""SELECT c.*,l.user_id,l.token,l.subject,l.expires FROM sn_connections c JOIN sn_links l
          ON (c.org_id,c.id)=(l.org_id,l.connection_id)
          WHERE c.org_id=:org_id AND c.id=:id AND c.searching AND c.revision=:revision AND l.subject=:subject
          AND (l.expires>clock_timestamp() OR :renew)"""),
            {**row, "subject": ticket.subject, "renew": verify},
        )
        .mappings()
        .one_or_none()
    )
    if not current:
        raise Problem("sn_identity", 403)
    policy = ServiceNowPolicy.model_validate(current["policy"])
    if (
        ticket.profile != policy.profile
        or not policy.folders
        or (ticket.action == "answer" and not policy.generation)
        or (ticket.mode != "fast" and not policy.advanced_answers)
    ):
        raise Problem("sn_profile", 403)
    user = current["user_id"]
    access = directory.access(db, row["org_id"], user)
    if verify:
        client = links.reader(db, dict(current), user)
        if client.call("me")["context"]["subject"] != ticket.subject:
            raise Problem("sn_identity", 403)
    return Visibility(
        row["org_id"], user, access, row["id"], tuple(policy.folders), policy.internal
    )


def live(ticket: Ticket, client: Client) -> None:
    status = client.call(
        "progress",
        id=ticket.id,
        subject=ticket.subject,
        binding=ticket.binding,
        lease=ticket.lease,
    )
    if status.get("active") is not True:
        raise Problem("sn_cancelled", 409)


def investigate(
    row: Row,
    ticket: Ticket,
    rights: Visibility,
    settings: s.Settings,
    expiry: float,
    client: Client,
) -> Row:
    assert ticket.question and settings.model and settings.provider
    limits = research_plan.Limits.configured()
    limits.web = False
    limits.concurrency = 1
    expiry = min(expiry, monotonic() + limits.seconds)
    journal = s.ResearchJournal(id=UUID(ticket.id))
    state = research_plan.Checkpoint(
        journal=journal,
        limits=limits,
        lang=ticket.locale,
        history=[],
        used=set(),
        provider=settings.provider,
        model=settings.model,
    )
    job = research_plan.Job(
        org=rights.org,
        user=rights.user,
        id=journal.id,
        lease=uuid4(),
        session_hash="",
        query=s.Ask(question=ticket.question, mode="deep_think"),
        checkpoint=state,
    )

    def guard(db: Session, current: research_plan.Job) -> tuple[Visibility, float]:
        live(ticket, client)
        if authorize(db, row, ticket, verify=True) != rights:
            raise Problem()
        retrieval.verify(db, rights, current.query, current.checkpoint.used)
        configured = generation.settings(db, rights.org)
        if not configured.configured or (configured.provider, configured.model) != (
            settings.provider,
            settings.model,
        ):
            raise Problem("provider_changed", 409)
        return rights, expiry - monotonic()

    run = research.PrivateRun(authorize=guard)
    research.Investigator(job, private=run).execute()
    if not run.answer:
        raise Problem("provider_failed", 502)
    return {
        "mode": "deep_think",
        "ids": [str(i) for i in dict.fromkeys(run.citations)],
        "answer": run.answer,
        "used": [(str(k), v) for k, v in job.checkpoint.used],
        "partial": job.checkpoint.journal.phase == "partial",
    }


def lookup(db: Session, row: Row, ticket: Ticket, rights: Visibility) -> Row:
    if ticket.action != "answer":
        return fast(db, row, ticket, rights)
    assert ticket.question
    settings = generation.settings(db, rights.org)
    if not settings.configured or not settings.provider or not settings.model:
        raise Problem("generation_missing", 409)
    # The request, claim and generation budgets all bound the same call.
    seconds = min(
        15 if row["policy"].get("transport") == "direct" else 42,
        (ticket.deadline - datetime.now(UTC)).total_seconds() - 4,
    )
    if seconds <= 0:
        raise Problem("sn_deadline", 409)
    expiry = monotonic() + seconds
    client = Client(row, "queue", budget=seconds + 3)
    token = generation.deadline.set(expiry)
    try:
        live(ticket, client)
        mode = (
            research_plan.route(db, rights.org, ticket.question)
            if ticket.mode == "auto"
            else ticket.mode
        )
        if mode == "deep_think":
            return investigate(row, ticket, rights, settings, expiry, client)
        return fast(db, row, ticket, rights, client)
    finally:
        generation.deadline.reset(token)


def fast(
    db: Session,
    row: Row,
    ticket: Ticket,
    rights: Visibility,
    client: Client | None = None,
) -> Row:
    assert ticket.question
    query = s.Search(question=ticket.question)
    used: set[retrieval.Dependency] = set()

    def guard() -> None:
        if authorize(db, row, ticket) != rights:
            raise Problem()
        retrieval.verify(db, rights, query, used)

    hits = retrieval.search(
        db, rights, query, guard=guard, for_answer=ticket.action == "answer"
    )
    answer = None
    if ticket.action == "answer":
        if not generation.settings(db, rights.org).configured:
            raise Problem("generation_missing", 409)
        passages, _, matches = retrieval.answer_sources(db, rights, query, hits)
        used.update((p.document_id, p.version) for p in passages)

        def complete(instruction: str, prompt: str) -> str:
            assert client
            live(ticket, client)
            guard()
            return generation.complete(db, rights.org, instruction, prompt)

        answer, ids = assistant.compose(
            ticket.question, ticket.locale, passages, matches, [], complete
        )
        if len(ids) > 8:
            raise Problem("sn_budget", 409)
        chosen = {p.id: p for p in passages}
        hits = [chosen[i] for i in dict.fromkeys(ids)]
    else:
        hits = hits[: ticket.limit]
    used.update((p.document_id, p.version) for p in hits)
    guard()
    return {
        "mode": "fast" if ticket.action == "answer" else None,
        "ids": [str(p.id) for p in hits],
        "answer": answer,
        "used": [(str(k), v) for k, v in used],
        "partial": bool(db.info.get("sn_partial")),
    }


def result(hit: s.Passage, index: int) -> Row:
    source = hit.servicenow
    return {
        "rank": index,
        "title": hit.title,
        "reference": source.number if source else None,
        "source": "servicenow" if source else "internal",
        "version": source.revision if source else str(hit.version),
        "excerpt": hit.body[:900],
        "section": hit.section,
        "page": hit.page,
        "location": hit.location.model_dump(mode="json") if hit.location else None,
        "citation_id": str(hit.id),
        "open_url": origin + "/#citation=" + str(hit.id),
    }


def execute(row: Row, ticket: Ticket) -> Row:
    with Session(engine) as db:
        rights = authorize(db, row, ticket, verify=True)
        params = {
            **row,
            "request": ticket.id,
            "user": rights.user,
            "subject": ticket.subject,
            "binding": ticket.binding,
            "reference": ticket.reference,
            "deadline": ticket.deadline,
        }
        if ticket.action == "feedback":
            ok = db.scalar(
                text("""SELECT 1 FROM sn_receipts WHERE org_id=:org_id AND connection_id=:id AND user_id=:user
                AND subject=:subject AND binding=:binding AND token=:reference AND revision=:revision AND consumed
                AND expires>clock_timestamp()"""),
                params,
            )
            if not ok:
                raise Problem()
            store.log(db, row, "feedback", ticket.reason or "missing")
            db.execute(
                text(
                    "DELETE FROM sn_receipts WHERE org_id=:org_id AND connection_id=:id AND token=:reference"
                ),
                params,
            )
            db.commit()
            return {"status": "ok"}
        if ticket.action == "display":
            receipt = db.execute(
                text("""UPDATE sn_receipts SET consumed=true,evidence=NULL,
                    expires=clock_timestamp()+interval '5 minutes'
                FROM (SELECT request_id AS original,evidence AS evidence_copy FROM sn_receipts
                  WHERE org_id=:org_id AND connection_id=:id AND token=:reference) prior
                WHERE org_id=:org_id AND connection_id=:id AND request_id=prior.original AND user_id=:user
                AND subject=:subject AND binding=:binding AND token=:reference AND revision=:revision
                AND NOT consumed AND expires>clock_timestamp()
                RETURNING prior.original,prior.evidence_copy"""),
                params,
            ).one_or_none()
            if not receipt or not receipt.evidence_copy:
                raise Problem()
            data = unseal(
                row, "receipt/" + receipt.original, bytes.fromhex(receipt.evidence_copy)
            )
            hits = [library.citation(db, rights, UUID(i)) for i in data["ids"]]
            if authorize(db, row, ticket) != rights:
                raise Problem()
            retrieval.verify(
                db, rights, s.Scope(), {(UUID(k), v) for k, v in data["used"]}
            )
            db.commit()
            return {
                "status": "partial"
                if data["partial"]
                else "ok"
                if hits
                else "abstained"
                if data["answer"]
                else "empty",
                "results": [result(p, i) for i, p in enumerate(hits, 1)],
                "answer": data["answer"],
                "mode": data.get("mode"),
            }
        identity.limit("sn-search:" + str(rights.user), 20)
        # Reserve the request before inference. A retry may recover an existing
        # handle but must never trigger a second billable call.
        token = db.scalar(
            text("""INSERT INTO sn_receipts(org_id,connection_id,request_id,user_id,subject,binding,revision,expires)
             VALUES(:org_id,:id,:request,:user,:subject,:binding,:revision,:deadline)
             ON CONFLICT DO NOTHING RETURNING token"""),
            params,
        )
        if not token:
            prior = db.scalar(
                text("""SELECT token FROM sn_receipts WHERE org_id=:org_id AND connection_id=:id
              AND user_id=:user AND request_id=:request AND binding=:binding AND subject=:subject AND revision=:revision
              AND NOT consumed AND evidence IS NOT NULL AND expires>clock_timestamp()"""),
                params,
            )
            if not prior:
                raise Problem("sn_replayed", 409)
            return {"status": "ready", "reference": str(prior)}
        db.commit()
        data = lookup(db, row, ticket, rights)
        payload = seal(row, "receipt/" + ticket.id, data)
        if not db.scalar(
            text("""UPDATE sn_receipts SET evidence=to_jsonb(CAST(:payload AS text)),
              expires=least(expires,clock_timestamp()+interval '30 seconds')
              WHERE org_id=:org_id AND connection_id=:id AND request_id=:request AND token=:token
              AND expires>clock_timestamp() RETURNING 1"""),
            {**params, "payload": payload.hex(), "token": token},
        ):
            raise Problem("sn_deadline", 409)
        db.commit()
        return {"status": "ready", "reference": str(token)}


def poll(row: Row, start: float, request_id: str | None = None) -> None:
    client = Client(row, "queue", budget=64)
    claim = client.call("claim", id=request_id) if request_id else client.call("claim")
    if request_id and (
        not claim.get("ticket") or claim["ticket"].get("id") != request_id
    ):
        raise Problem("sn_replayed", 409)
    error = None
    ticket = None
    amount = 0
    if claim.get("ticket") is not None:
        ticket = Ticket.model_validate(claim["ticket"])
        try:
            output = execute(row, ticket)
            amount = len(output.get("results", []))
        except (Problem, ValidationError) as failure:
            error = failure.code if isinstance(failure, Problem) else "sn_protocol"
            output = {"status": "error", "code": error}
        if (
            client.call(
                "deliver",
                id=ticket.id,
                lease=ticket.lease,
                binding=ticket.binding,
                subject=ticket.subject,
                payload=output,
            ).get("accepted")
            is not True
        ):
            raise Problem("sn_delivery", 502)
    with Session(engine) as db, db.begin():
        ok = db.scalar(
            text("""UPDATE sn_connections SET last_poll=clock_timestamp(),poll_error=:error,
            poll_lease=NULL,idle=:skip,next_poll=clock_timestamp()+:delay*interval '1 second'
            WHERE org_id=:org_id AND id=:id AND revision=:revision
            AND poll_lease IS NOT DISTINCT FROM :poll_lease RETURNING 1"""),
            {
                **row,
                "skip": 0 if ticket else min(5, row["idle"] + 1),
                "delay": 0 if ticket else min(10, 2 ** row["idle"]),
                "error": error,
            },
        )
        if ok and ticket:
            store.log(db, row, ticket.action, error or "ok", amount, start)
