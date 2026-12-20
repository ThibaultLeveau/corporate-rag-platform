"""Bounded investigation with a checkpoint after every completed action and review."""

import asyncio
import json
import logging
from concurrent.futures import ThreadPoolExecutor, as_completed
from threading import RLock
from time import monotonic

from pydantic import BaseModel, ValidationError
from sqlalchemy import text
from sqlalchemy.orm import Session

from service import (
    assistant,
    conversations,
    generation,
    library,
    research_web,
    retrieval,
)
from service import research_evidence as evidence
from service import research_store as store
from service import schemas as s
from service.blocks import Cell
from service.db import engine
from service.errors import Problem
from service.research_plan import (
    CHECK,
    EXTRACT,
    PLAN,
    VERIFY_DECISION,
    DecisionCheck,
    Job,
    Plan,
    Review,
)

log = logging.getLogger(__name__)


class Exhausted(Exception):
    pass


class Investigator:
    def __init__(self, job: Job) -> None:
        self.job = job
        self.state = job.checkpoint
        self.journal = self.state.journal
        self.limits = self.state.limits
        self.lock = RLock()

    def checkpoint(self, calls: int = 0, tokens: int = 0) -> float:
        # All sibling agents share one budget. Persist the reservation before
        # I/O so an expired lease cannot refund an uncertain provider call.
        with self.lock, Session(engine) as db, db.begin():
            _, remaining = store.guard(db, self.job, lock=True)
            journal = self.journal
            if (
                remaining <= 0
                or journal.calls + calls > self.limits.calls
                or journal.reserved_tokens + tokens > self.limits.tokens
            ):
                raise Exhausted
            journal.calls += calls
            journal.reserved_tokens += tokens
            journal.active = sum(
                bool(a.attempts and a.attempts[-1].state in ("searching", "reading"))
                for a in journal.actions
            )
            store.save(db, self.job)
            return remaining

    def model[T: BaseModel](
        self,
        instruction: str,
        data: dict[str, object],
        schema: type[T],
        limit: int = 1200,
    ) -> T:
        prompt = json.dumps(
            {"language": "French" if self.state.lang == "fr" else "English", **data},
            ensure_ascii=False,
        )
        remaining = self.checkpoint(
            1, len((instruction + prompt).encode()) + limit + 128
        )
        token = generation.deadline.set(monotonic() + remaining)
        try:
            with Session(engine) as db:
                with self.lock:
                    store.guard(db, self.job)
                raw = generation.complete(
                    db, self.job.org, instruction, prompt, max_tokens=limit
                )
            return schema.model_validate_json(
                raw.strip().removeprefix("```json").removesuffix("```")
            )
        except ValidationError:
            raise Problem("provider_failed", 502) from None
        finally:
            generation.deadline.reset(token)

    def plan(self) -> None:
        self.journal.phase = "planning"
        with Session(engine) as db:
            rights, _ = store.guard(db, self.job)
            history, _ = conversations.context(db, rights, self.job.query)
        data: dict[str, object] = {
            "question": self.job.query.question,
            "history": [
                {"question": t.question, "answer": t.answer[:1200]} for t in history
            ],
            "catalog": list(research_web.PAGES),
        }
        if parts := retrieval.search_parts(self.job.query.question):
            data["search_hints"] = parts
        plan = self.model(PLAN, data, Plan)
        self.state.install(plan, self.job.query.question)
        self.checkpoint()

    def guard_search(self) -> None:
        with self.lock, Session(engine) as db:
            _, remaining = store.guard(db, self.job)
            if remaining <= 0:
                raise Exhausted

    def search(self, query: str, original: str, initial: str) -> list[evidence.Extract]:
        # A short query fits one encoder batch even with the smallest window.
        query = query[:420]
        original = original[:420]
        alternatives: tuple[str, ...] = (original,)
        # A single broad mission or a tie can otherwise suppress both
        # clause rankings that a direct search would have performed.
        if self.state.intent == "decision" and original == self.job.query.question:
            alternatives += tuple(retrieval.search_parts(original))
        size = sum(len(t.encode()) for t in (query, *alternatives))
        remaining = self.checkpoint(1, 2 * size + 128)
        scoped = self.job.query.model_copy(update={"question": query})
        token = generation.deadline.set(monotonic() + remaining)
        try:
            with Session(engine) as db:
                with self.lock:
                    rights, _ = store.guard(db, self.job)
                hits = retrieval.interactive(
                    db,
                    rights,
                    self.job.actor(),
                    scoped,
                    before_read=self.guard_search,
                    alternatives=alternatives,
                )
                with self.lock:
                    current, _ = store.guard(db, self.job)
                    retrieval.verify(
                        db, current, scoped, {(p.document_id, p.version) for p in hits}
                    )
                    hits = retrieval.neighbors(db, current, scoped, hits, 5)
                    codes = retrieval.requested_references(db, query)
                    # A refinement may add words to a standalone short code
                    # or drop a technical identifier. Keep the original gate
                    # and reject substitutions for this mission.
                    if query != initial and (
                        required := retrieval.requested_references(db, initial)
                    ):
                        if not set(codes).issubset(required):
                            return []
                        codes = required
                        scoped = scoped.model_copy(update={"question": initial})
                    matches = retrieval.reference_matches(
                        db, current, scoped, hits, codes
                    )
                    return [
                        evidence.Extract(
                            s.ResearchSource(
                                passage_id=p.id,
                                document_id=p.document_id,
                                title=p.title,
                                version=p.version,
                                page=p.page,
                                section=p.section,
                                position=p.position,
                            ),
                            evidence.excerpt(p.body, query, 1400),
                            tuple(matches.get(p.id, [])),
                            p.location if isinstance(p.location, Cell) else None,
                        )
                        for p in hits
                        if not codes or p.id in matches
                    ]
        finally:
            generation.deadline.reset(token)

    def retrieve(self, action: s.ResearchAction, query: str) -> list[evidence.Extract]:
        if not action.public_topic:
            # A planner can paraphrase away the one term that identifies a row.
            # Retrieve the original clause alongside the planned lookup.
            original = self.job.query.question
            peers = [
                a.mission.query + " " + a.mission.question
                for a in self.journal.actions
                if a is not action and not a.public_topic
            ]
            if peers:
                mission = action.mission
                part = retrieval.mission_probe(
                    original,
                    mission.query + " " + mission.question,
                    peers=peers,
                    decision=self.state.intent == "decision",
                )
                # When a decision cannot be attributed to one side, retain
                # the employee's whole scenario alongside the planned query.
                if part:
                    original = part
                elif self.state.intent != "decision":
                    original = mission.question
            return self.search(query, original, action.mission.query)
        topic = action.public_topic
        remaining = self.checkpoint(1)
        source, body = asyncio.run(research_web.fetch(topic, remaining))
        return [
            evidence.Extract(
                s.ResearchSource(title=source.title, public=source),
                evidence.excerpt(body, topic, 6000),
            )
        ]

    def investigate(self, index: int) -> None:
        with self.lock:
            action = self.journal.actions[index - 1]
            query = self.state.pending[index]
            mission = action.mission
            prerequisites = [
                f.quote[:180]
                for f in self.state.findings
                if f.action in mission.depends_on
            ][:3]
            if prerequisites:
                query = query[:230] + " " + " ".join(prerequisites)[:180]
            attempt = s.Attempt(query=query, state="searching")
            action.attempts.append(attempt)
        try:
            extracts = self.retrieve(action, query)
            with self.lock:
                for part in extracts:
                    src = part.source
                    if src.document_id and src.version:
                        self.state.used.add((src.document_id, src.version))
                    attempt.sources.append(src)
                attempt.state = "reading"
                self.checkpoint()
            if extracts:
                # The public agent never receives private questions, identifiers,
                # history, related findings or document metadata.
                response = self.model(
                    EXTRACT,
                    {
                        "question": mission.question,
                        **(
                            {
                                "request": self.job.query.question,
                                "intent": self.state.intent,
                            }
                            if not action.public_topic
                            else {}
                        ),
                        "expected": mission.expected,
                        "prerequisites": prerequisites,
                        "passages": evidence.passages(extracts),
                    },
                    assistant.Response,
                    900,
                )
                findings = evidence.resolve(index, mission.question, extracts, response)
                with self.lock:
                    evidence.merge(self.state, findings)
            with self.lock:
                attempt.state = "done"
        except Problem as exc:
            with self.lock:
                attempt.state = "error"
                attempt.error = exc.code
                if exc.code != "web_unavailable":
                    self.checkpoint()
                    raise
                self.state.issue(exc.code)
        with self.lock:
            self.state.completed.add(index)
            del self.state.pending[index]
            self.checkpoint()

    def run_pass(self) -> None:
        self.journal.phase = "searching"
        self.state.reviewed = False
        while self.state.pending:
            ready = [
                i
                for i in self.state.pending
                if all(
                    j in self.state.completed and j not in self.state.pending
                    for j in self.journal.actions[i - 1].mission.depends_on
                )
            ]
            ready.sort(
                key=lambda i: (
                    self.journal.actions[i - 1].mission.priority != "essential"
                )
            )
            if not ready:
                raise Problem("provider_failed", 502)
            with ThreadPoolExecutor(max_workers=self.limits.concurrency) as pool:
                futures = [
                    pool.submit(self.investigate, i)
                    for i in ready[: self.limits.concurrency]
                ]
                for future in as_completed(futures):
                    future.result()
        self.journal.phase = "checking"
        self.checkpoint()
        review = self.model(
            CHECK, evidence.review_input(self.state, self.job.query.question), Review
        )
        evidence.apply_review(self.state, review)
        if evidence.joint_decision(self.state, review.decision):
            data = evidence.review_input(self.state, self.job.query.question)
            data["decision"] = review.decision
            if self.model(VERIFY_DECISION, data, DecisionCheck, 160).valid:
                self.state.decision = review.decision
        self.checkpoint()

    def finish(self) -> None:
        state = self.state
        journal = self.journal
        store.stop_actions(journal)
        if journal.clarification:
            journal.phase = "clarification"
        elif (
            journal.conflicts
            or (state.intent == "decision" and not state.decision)
            or any(
                not a.covered and a.mission.priority == "essential"
                for a in journal.actions
            )
            or any(
                x in journal.issues
                for x in ("budget", "web_unavailable", "verification_failed")
            )
        ):
            journal.phase = "partial"
        else:
            journal.phase = "completed"
        answer, sources = evidence.render(state, self.job.query.question)
        if not journal.actions and not journal.clarification:
            answer += (
                "\n"
                + ("Point ouvert · " if state.lang == "fr" else "Open question · ")
                + evidence.safe_note(self.job.query.question)
            )
        citations = [src.passage_id for src in sources if src.passage_id]
        public = [src.public for src in sources if src.public]
        with Session(engine) as db, db.begin():
            rights, _ = store.guard(db, self.job, lock=True)
            # Check every referenced ID against the scoped active passages,
            # including exact quotes. Never resolve a model-proposed URL.
            ids = [
                f.source.passage_id
                for f in state.findings
                if f.verified and f.source.passage_id
            ]
            if ids:
                rows = db.execute(
                    text(
                        "SELECT p.id,p.body,d.title"
                        + library.ACTIVE
                        + " AND p.id=ANY(CAST(:ids AS uuid[]))"
                    ),
                    {**rights.filter(db, self.job.query), "ids": ids},
                )
                active = {r.id: (r.body, r.title) for r in rows}
                for f in state.findings:
                    pid = f.source.passage_id
                    if (
                        f.verified
                        and pid
                        and (
                            pid not in active
                            or f.quote not in active[pid][0]
                            or f.source.title != active[pid][1]
                        )
                    ):
                        raise Problem()
            state.findings.clear()
            store.save(db, self.job, finish=True)
            if self.job.evaluation_id:
                db.execute(
                    text(
                        "UPDATE research_runs SET evaluation_output=CAST(:data AS jsonb) WHERE "
                        + store.OWN
                        + " AND evaluation_id=:evaluation"
                    ),
                    {
                        **self.job.params(),
                        "evaluation": self.job.evaluation_id,
                        "data": json.dumps(
                            {
                                "answer": answer,
                                "citations": [str(c) for c in citations],
                                "mode": "deep_think",
                                "phase": journal.phase,
                                "issues": journal.issues,
                            }
                        ),
                    },
                )
            else:
                conversations.record(
                    db,
                    rights,
                    self.job.query,
                    answer,
                    citations,
                    state.used,
                    public=public,
                    research_id=self.job.id,
                )
        log.info("research=%s outcome=%s", self.job.id, journal.phase)

    def execute(self) -> None:
        try:
            self.checkpoint()
            if self.journal.retries > self.limits.retries:
                self.state.issue("verification_failed")
            else:
                if not self.state.planned:
                    self.plan()
                while not self.journal.clarification and (
                    self.state.pending or not self.state.reviewed
                ):
                    self.run_pass()
        except Exhausted:
            self.state.issue("budget")
        except Problem as exc:
            if exc.code not in (
                "provider_failed",
                "provider_limit",
                "rate_limit",
                "embedding_failed",
            ):
                raise
            with Session(engine) as db:
                _, remaining = store.guard(db, self.job)
            if remaining <= 0:
                self.state.issue("budget")
            elif self.journal.retries >= self.limits.retries and any(
                f.verified for f in self.state.findings
            ):
                self.state.issue("verification_failed")
            else:
                raise
        self.finish()


def process() -> bool:
    job = store.claim()
    if not job:
        return False
    try:
        Investigator(job).execute()
    except Exception as exc:  # noqa: BLE001 - never log provider messages or questions
        store.failed(job, exc.code if isinstance(exc, Problem) else "interrupted")
    return True
