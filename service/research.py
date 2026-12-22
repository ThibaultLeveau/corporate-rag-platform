"""Bounded investigation with a checkpoint after every completed action and review."""

import asyncio
import json
import logging
from collections.abc import Callable, Mapping
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from threading import RLock
from time import monotonic
from uuid import UUID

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
    selection,
)
from service import research_evidence as evidence
from service import research_store as store
from service import schemas as s
from service.blocks import Cell
from service.db import engine
from service.errors import Problem
from service.evaluation_models import EvaluationOutput
from service.research_plan import (
    CHECK,
    CONCLUDE,
    EXTRACT,
    PLAN,
    RECONCILE,
    VERIFY_DECISION,
    VERIFY_DIRECT,
    DecisionCheck,
    Job,
    OutcomeCheck,
    Plan,
    Reconsideration,
    Review,
    search_hints,
)
from service.visibility import Visibility

log = logging.getLogger(__name__)


class Exhausted(Exception):
    pass


@dataclass
class PrivateRun:
    """A channel can own an expiring run without creating a web session or a chat."""

    authorize: Callable[[Session, Job], tuple[Visibility, float]]
    answer: str | None = None
    citations: list[UUID] = field(default_factory=list)


class Investigator:
    def __init__(self, job: Job, *, private: PrivateRun | None = None) -> None:
        self.private = private
        self.job = job
        self.state = job.checkpoint
        self.journal = self.state.journal
        self.limits = self.state.limits
        self.lock = RLock()
        # This optional first-pass pool never survives a lease or goes into
        # the journal. Only authorized, reference-filtered text can enter it.
        self.candidates: dict[int, list[evidence.Extract]] = {}

    def guard(self, db: Session, *, lock: bool = False) -> tuple[Visibility, float]:
        if self.private is None:
            return store.guard(db, self.job, lock=lock)
        return self.private.authorize(db, self.job)

    def checkpoint(self, calls: int = 0, tokens: int = 0) -> float:
        # All sibling agents share one budget. Persist the reservation before
        # I/O so an expired lease cannot refund an uncertain provider call.
        with self.lock, Session(engine) as db, db.begin():
            _, remaining = self.guard(db, lock=True)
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
            if self.private is None:
                store.save(db, self.job)
            return remaining

    def request(
        self, instruction: str, data: Mapping[str, object], limit: int
    ) -> tuple[str, int]:
        prompt = json.dumps(
            {"language": "French" if self.state.lang == "fr" else "English", **data},
            ensure_ascii=False,
        )
        return prompt, len((instruction + prompt).encode()) + limit + 128

    def model[T: BaseModel](
        self,
        instruction: str,
        data: Mapping[str, object],
        schema: type[T],
        limit: int = 1200,
    ) -> T:
        prompt, cost = self.request(instruction, data, limit)
        remaining = self.checkpoint(1, cost)
        token = generation.deadline.set(monotonic() + remaining)
        try:
            with Session(engine) as db:
                with self.lock:
                    self.guard(db)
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
            rights, _ = self.guard(db)
            history, _ = conversations.context(db, rights, self.job.query)
        data: dict[str, object] = {
            "question": self.job.query.question,
            "history": [
                {"question": t.question, "answer": t.answer[:1200]} for t in history
            ],
            "catalog": [] if self.private else list(research_web.PAGES),
        }
        if parts := retrieval.search_parts(self.job.query.question):
            data["search_hints"] = parts
        plan = self.model(PLAN, data, Plan)
        self.state.install(plan, self.job.query.question)
        self.checkpoint()

    def guard_search(self) -> None:
        with self.lock, Session(engine) as db:
            _, remaining = self.guard(db)
            if remaining <= 0:
                raise Exhausted

    @property
    def single_lookup(self) -> bool:
        return self.state.intent == "lookup" and len(self.journal.actions) == 1

    def search(
        self, query: str, original: str, initial: str, index: int
    ) -> list[evidence.Extract]:
        # A short query fits one encoder batch even with the smallest window.
        query = query[:420]
        # A single broad mission or a tie can otherwise suppress both
        # clause rankings that a direct search would have performed.
        alternatives = search_hints(
            original,
            split=self.state.intent == "decision"
            and original == self.job.query.question,
        )
        size = sum(len(t.encode()) for t in (query, *alternatives))
        remaining = self.checkpoint(1, 2 * size + 128)
        scoped = self.job.query.model_copy(update={"question": query})
        token = generation.deadline.set(monotonic() + remaining)
        try:
            with Session(engine) as db:
                with self.lock:
                    rights, _ = self.guard(db)
                if self.private:
                    hits = retrieval.search(
                        db,
                        rights,
                        scoped,
                        guard=self.guard_search,
                        alternatives=alternatives,
                    )
                else:
                    hits = retrieval.interactive(
                        db,
                        rights,
                        self.job.actor(),
                        scoped,
                        before_read=self.guard_search,
                        alternatives=alternatives,
                    )
                with self.lock:
                    current, _ = self.guard(db)
                    retrieval.verify(
                        db, current, scoped, {(p.document_id, p.version) for p in hits}
                    )
                    if self.job.evaluation_id and self.journal.passes == 0:
                        self.state.evaluation_ranks.setdefault(
                            index, [p.id for p in hits[:5]]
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
                    if self.single_lookup:
                        # The planner may paraphrase away the employee's exact
                        # reference. Never substitute its own record instead.
                        requested = retrieval.requested_references(
                            db, self.job.query.question
                        )
                        if len(requested) == 1:
                            if not set(codes).issubset(requested):
                                return []
                            codes = requested
                            scoped = self.job.query
                    matches = retrieval.reference_matches(
                        db, current, scoped, hits, codes
                    )
                    admitted = [p for p in hits if not codes or p.id in matches]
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
                        for p in retrieval.with_continuations(admitted)
                    ]
        finally:
            generation.deadline.reset(token)

    def retrieve(self, index: int, query: str) -> list[evidence.Extract]:
        action = self.journal.actions[index - 1]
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
            return self.search(query, original, action.mission.query, index)
        if self.private:
            raise Problem("sn_profile", 403)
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
            extracts = self.retrieve(index, query)
            with self.lock:
                for part in extracts:
                    src = part.source
                    if src.document_id and src.version:
                        self.state.used.add((src.document_id, src.version))
                    attempt.sources.append(src)
                if (
                    self.state.intent == "decision"
                    and not action.public_topic
                    and self.journal.passes == 0
                ):
                    self.candidates[index] = extracts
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
                subject = (
                    self.job.query.question if self.single_lookup else mission.question
                )
                findings = evidence.resolve(index, subject, extracts, response)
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

    def reconcile(self) -> None:
        """Recover evidence missed by agents reading their own missions alone."""
        if (
            self.journal.passes
            or len(self.candidates) != len(self.journal.actions)
            or not self.candidates
            or (
                len(self.candidates) == 1
                and not retrieval.search_parts(self.job.query.question)
            )
            or self.limits.calls - self.journal.calls < 4
        ):
            return
        pool = evidence.complementary(self.state, self.candidates)
        if not pool:
            return

        question = self.job.query.question
        data = {
            "question": question,
            "hints": retrieval.search_parts(question),
            "passages": evidence.passages([p for _, p in pool]),
        }
        # Keep room to check the existing evidence and the outcome. The
        # actual calls, including any extra findings, still pay in full.
        review = evidence.review_input(self.state, question)
        reserved = (
            self.request(CHECK, review, 1200)[1]
            + self.request(VERIFY_DECISION, review, 160)[1]
        )
        available = self.limits.tokens - self.journal.reserved_tokens - reserved
        selection_cost = self.request(selection.CHOOSE, data, 160)[1]
        if selection_cost > available:
            return
        chosen = self.model(selection.CHOOSE, data, selection.Selection, 160)
        known = {f.source.passage_id for f in self.state.findings}
        selected = [pool[i] for i in chosen.positions(len(pool))]
        missing = [item for item in selected if item[1].source.passage_id not in known]
        # A new passage for one mission must not prevent another mission
        # from reading a second fact in a record it shares with a third.
        served = {f.action for f in self.state.findings} | {i for i, _ in missing}
        missing.extend(item for item in selected if item[0] not in served)
        if not missing:
            return
        records = evidence.passages([p for _, p in missing])
        for record, (index, _) in zip(records, missing, strict=True):
            # A missing constraint may not mention the other subject at all.
            # Keep its own lookup next to it, separate from the source text.
            record["lookup"] = self.journal.actions[index - 1].mission.question
        extra = {
            "question": question,
            "passages": records,
        }
        if self.request(RECONCILE, extra, 900)[1] > available - selection_cost:
            return
        response = self.model(RECONCILE, extra, assistant.Response, 900)
        for claim in response.claims[:4]:
            if not 1 <= claim.source <= len(missing):
                continue
            index, passage = missing[claim.source - 1]
            mission = self.journal.actions[index - 1].mission
            # Resolve the original source index before checking this claim
            # against the mission which actually retrieved the passage.
            single = assistant.Response(
                support=response.support,
                claims=[claim.model_copy(update={"source": 1})],
            )
            evidence.merge(
                self.state, evidence.resolve(index, mission.question, [passage], single)
            )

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
        if self.candidates:
            # Sibling missions can finish in either order. Number the findings
            # in plan order before joint selection and independent review.
            self.state.findings.sort(key=lambda f: f.action)
            self.reconcile()
            self.state.findings.sort(key=lambda f: f.action)
            self.candidates.clear()
        review = self.model(
            CHECK, evidence.review_input(self.state, self.job.query.question), Review
        )
        evidence.apply_review(self.state, review)
        self.conclude(review.decision)
        self.checkpoint()

    def conclude(self, proposal: str | None) -> None:
        if not evidence.ready_to_decide(self.state):
            return
        data = evidence.review_input(self.state, self.job.query.question)
        # Planning questions are search aids. The final verifier must assess
        # the employee's request against the checked findings and their context.
        data.pop("missions")
        if self.state.calculation:
            calculated = evidence.compute(self.state, self.job.query.question)
            if not calculated:
                return
            data["calculation"] = self.state.calculation.model_dump() | {
                "result": calculated.value
            }
        if self.state.intent == "decision" and not evidence.joint_decision(
            self.state, proposal
        ):
            # A missing or unrenderable draft can leave a complete set of
            # findings without an outcome. Keep the independent final check.
            summary: dict[str, object] = {
                "question": self.job.query.question,
                "findings": [
                    {"claim": f.text, "quote": f.quote} for f in self.state.findings
                ],
            }
            if "calculation" in data:
                summary["calculation"] = data["calculation"]
            cost = self.request(CONCLUDE, summary, 160)[1] + max(
                self.request(instruction, data, 160)[1]
                for instruction in (VERIFY_DECISION, VERIFY_DIRECT)
            )
            if (
                self.limits.calls - self.journal.calls < 2
                or self.limits.tokens - self.journal.reserved_tokens < cost
            ):
                return
            result = self.model(CONCLUDE, summary, Reconsideration, 160)
            if result.direct:
                # A stated procedure may have been mistaken for a request
                # to make a decision. A real decision must never be waived.
                if not result.decision and not self.state.calculation:
                    data.pop("intent")
                    if self.model(VERIFY_DIRECT, data, DecisionCheck, 160).valid:
                        self.state.intent = "lookup"
                return
            proposal = result.decision
        # One proposed correction may change only the qualitative outcome.
        # It must pass an independent check against the same facts and math.
        for attempt in range(2):
            if not evidence.joint_decision(self.state, proposal):
                return
            data["decision"] = proposal
            if attempt and (
                self.journal.calls >= self.limits.calls
                or self.request(VERIFY_DECISION, data, 160)[1]
                > self.limits.tokens - self.journal.reserved_tokens
            ):
                return
            check = self.model(VERIFY_DECISION, data, OutcomeCheck, 160)
            if check.valid:
                if check.correction is None:
                    self.state.decision = proposal
                return
            if self.state.intent != "decision" or check.correction == proposal:
                return
            proposal = check.correction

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
            rights, _ = self.guard(db, lock=True)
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
            if self.private:
                if public or len(citations) > 8:
                    raise Problem("sn_profile", 403)
                self.private.answer = answer
                self.private.citations = citations
                return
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
                        "data": EvaluationOutput(
                            answer=answer,
                            citations=citations,
                            ranked=state.first_pass(),
                            mode="deep_think",
                            phase=journal.phase,
                            issues=journal.issues,
                        ).model_dump_json(),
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
                _, remaining = self.guard(db)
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
