"""Resolve references on the server and render only independently checked findings."""

import re
from dataclasses import dataclass
from itertools import zip_longest
from uuid import UUID

from service import assistant, calculations, evidence, synthesis
from service import schemas as s
from service.blocks import Cell
from service.research_plan import Checkpoint, Finding, Review


@dataclass(frozen=True)
class Extract:
    source: s.ResearchSource
    body: str
    matches: tuple[str, ...] = ()
    cell: Cell | None = None


def provenance(source: s.ResearchSource, numbers: dict[UUID, int]) -> dict[str, object]:
    # Number publications within this call only. Neither mutable titles nor
    # database keys are evidence. The server resolves the actual links.
    if source.public:
        return {"public": source.public.model_dump()}
    assert source.document_id and source.version
    return {
        "public": None,
        "internal": {
            "document": numbers.setdefault(source.document_id, len(numbers) + 1),
            "version": source.version,
            "page": source.page,
            "section": source.section,
            "position": source.position,
        },
    }


def passages(extracts: list[Extract]) -> list[dict[str, object]]:
    numbers: dict[UUID, int] = {}
    return [
        {
            "source": i,
            "text": part.body,
            "references": part.matches,
            **provenance(part.source, numbers),
        }
        for i, part in enumerate(extracts, 1)
    ]


def excerpt(body: str, query: str, size: int) -> str:
    if len(body) <= size:
        return body
    words = set(re.findall(r"\w{4,}", query.casefold()))
    # Prefer the densest contiguous section, retaining the original bytes.
    return max(
        (body[i : i + size] for i in range(0, len(body), size // 2)),
        key=lambda part: len(words.intersection(re.findall(r"\w+", part.casefold()))),
    )


def resolve(
    action: int, question: str, extracts: list[Extract], response: assistant.Response
) -> list[Finding]:
    if response.support == "insufficient":
        return []
    findings = []
    for claim in response.claims[:4]:
        if not 1 <= claim.source <= len(extracts):
            continue
        passage = extracts[claim.source - 1]
        text, quote = evidence.source_text(passage.body, claim.text, claim.quote)
        if (
            not text
            or re.search(r"[\[\]\x00]|https?://", text)
            or (synthesis.UNKNOWN.search(text) and text not in quote)
        ):
            continue
        if not evidence.supported(
            text,
            quote,
            passage.body,
            references=passage.matches,
            cell=passage.cell,
            question=question,
        ):
            continue
        start = passage.body.index(quote)
        findings.append(
            Finding(
                action=action,
                source=passage.source,
                text=text,
                quote=quote,
                context=passage.body[max(start - 200, 0) : start + len(quote) + 200],
            )
        )
    return findings


def merge(state: Checkpoint, items: list[Finding]) -> None:
    for finding in items:
        # A single sentence can supply two different operands. Each claim
        # must pass its own label and quantity checks before reaching here.
        if not any(
            f.source == finding.source
            and f.quote == finding.quote
            and f.text == finding.text
            and f.action == finding.action
            for f in state.findings
        ):
            state.findings.append(finding)


def complementary(
    state: Checkpoint, candidates: dict[int, list[Extract]]
) -> list[tuple[int, Extract]]:
    """Interleave the first hits of every internal mission in plan order."""
    covered = {f.action for f in state.findings}
    represented = {f.source.document_id for f in state.findings}
    if len(represented) > 1 and covered.issuperset(candidates):
        return []
    pool: dict[UUID, tuple[int, Extract]] = {}
    # Keep the best rank but read a shared passage for a mission still
    # missing evidence. Only that mission's own extract is admissible.
    order = sorted(candidates, key=lambda i: (i in covered, i))
    for row in zip_longest(*(candidates[i] for i in order)):
        for index, part in zip(order, row, strict=True):
            if part and (pid := part.source.passage_id):
                current = pool.get(pid)
                if current is None or (current[0] in covered and index not in covered):
                    pool[pid] = (index, part)
    ranked = list(pool.values())
    selected = ranked[:8]
    documents = {p.source.document_id for _, p in selected}
    if len(documents) == 1:
        # A long publication can occupy every slot. Reserve the last slot
        # for the next distinct publication already found by a mission.
        for item in ranked[8:]:
            if item[1].source.document_id not in documents:
                selected[-1] = item
                return selected
    # The missing fact can also be another clause in the same record.
    if len(documents) == 1 and covered.issuperset(candidates):
        return []
    return selected


def review_input(state: Checkpoint, question: str) -> dict[str, object]:
    numbers: dict[UUID, int] = {}
    return {
        "question": question,
        "intent": state.intent,
        "missions": [
            {
                "action": i,
                "question": a.mission.question,
                "expected": a.mission.expected,
                "queries": [t.query for t in a.attempts],
            }
            for i, a in enumerate(state.journal.actions, 1)
        ],
        "findings": [
            {
                "number": i,
                "action": f.action,
                "claim": f.text,
                "quote": f.quote,
                "context": f.context,
                **provenance(f.source, numbers),
            }
            for i, f in enumerate(state.findings, 1)
        ],
    }


def apply_review(state: Checkpoint, review: Review) -> None:
    journal = state.journal
    state.decision = None
    state.calculation = review.calculation
    valid = set(review.supported)
    for i, f in enumerate(state.findings, 1):
        f.verified = i in valid
    # Keep conflict references attached to the checked findings after compaction.
    numbers = {
        i: j
        for j, i in enumerate(
            (i for i, f in enumerate(state.findings, 1) if f.verified), 1
        )
    }
    journal.conflicts = [
        s.Disagreement(left=numbers[x], right=numbers[y])
        for x, y in review.conflicts
        if x in numbers and y in numbers and x != y
    ]
    state.findings = [f for f in state.findings if f.verified]
    journal.findings = [
        s.CheckedClaim.model_validate(f.model_dump()) for f in state.findings
    ]
    disputed = {
        state.findings[i - 1].action
        for pair in journal.conflicts
        for i in (pair.left, pair.right)
    }
    for i, action in enumerate(journal.actions, 1):
        action.covered = i in review.covered and any(
            f.action == i for f in state.findings
        )
    state.pending.clear()
    journal.passes += 1
    state.reviewed = True
    count = len(state.findings)
    stagnant = journal.passes > 1 and count <= state.previous_count
    state.previous_count = count
    if stagnant or journal.passes > state.limits.refinements:
        return
    for follow in review.refine:
        if follow.action > len(journal.actions):
            continue
        action = journal.actions[follow.action - 1]
        if (
            action.public_topic
            or action.mission.priority != "essential"
            or (action.covered and follow.action not in disputed)
        ):
            continue
        if all(a.query.casefold() != follow.query.casefold() for a in action.attempts):
            state.pending[follow.action] = follow.query


def ready_to_decide(state: Checkpoint) -> bool:
    # Only a complete, verified internal investigation can support a decision.
    return bool(
        state.reviewed
        and not state.pending
        and not state.journal.conflicts
        and not state.journal.issues
        and not state.journal.assumption
        and state.intent != "lookup"
        and len(state.findings) >= (1 if state.intent == "decision" else 2)
        and all(f.verified and not f.source.public for f in state.findings)
        and all(
            a.covered
            for a in state.journal.actions
            if a.mission.priority == "essential"
        )
    )


def joint_decision(state: Checkpoint, proposal: str | None) -> bool:
    return bool(
        proposal
        and proposal.strip()
        and not re.search(r"[\d\[\]<>\x00\r\n]|https?://", proposal, re.IGNORECASE)
        and not evidence.identifiers(proposal)
        and not synthesis.UNKNOWN.search(proposal)
        and ready_to_decide(state)
    )


def compute(state: Checkpoint, question: str) -> calculations.Result | None:
    """Use exactly the verified internal evidence in displayed citation order."""
    numbers: dict[UUID, int] = {}
    claims = [
        (f.text, numbers.setdefault(f.source.passage_id, len(numbers) + 1))
        for f in sorted(state.findings, key=lambda f: f.action)
        if f.verified and f.source.passage_id and not f.source.public
    ]
    return calculations.compute(state.calculation, claims, question, state.lang)


def safe_note(value: str) -> str:
    return re.sub(r"[\[\]\0]", "", value)[:500]


def render(state: Checkpoint, question: str = "") -> tuple[str, list[s.ResearchSource]]:
    journal = state.journal
    fr = state.lang == "fr"
    if journal.clarification:
        return safe_note(journal.clarification), []
    # A lookup requests one detail. Context about the right record alone
    # is not an answer, even if a reviewer found that context accurate.
    missing_detail = (
        state.intent == "lookup"
        and not journal.conflicts
        and any(
            not a.covered and a.mission.priority == "essential" for a in journal.actions
        )
    )
    lines = []
    if journal.assumption:
        lines.append(
            ("Hypothèse · " if fr else "Assumption · ") + safe_note(journal.assumption)
        )
    sources: list[s.ResearchSource] = []
    seen: set[tuple[str, str]] = set()
    for public in (False, True):
        for f in sorted(state.findings, key=lambda f: f.action):
            if missing_detail or not f.verified or bool(f.source.public) != public:
                continue
            key = (
                f.text.casefold(),
                f.source.title if public else str(f.source.passage_id),
            )
            if key in seen:
                continue
            seen.add(key)
            if f.source not in sources:
                sources.append(f.source)
            marker = f"[{sources.index(f.source) + 1}]"
            prefix = ""
            if f.source.public:
                site = f.source.public
                prefix = (
                    ("Conseil public pour " if fr else "Public guidance for ")
                    + site.title
                    + " · "
                )
            lines.append(prefix + f.text + " " + marker)
    if not sources:
        lines.append(assistant.ABSTAIN[state.lang])
    elif not journal.conflicts and state.reviewed and not state.pending:
        confirmed = joint_decision(state, state.decision)
        result = compute(state, question)
        # For a decision the proposed operation and the conclusion are
        # checked together. Do not retain one when the other was rejected.
        if result and (state.intent != "decision" or confirmed):
            lines.append(result.equation)
        if state.decision and confirmed and (not state.calculation or result):
            markers = " ".join(f"[{n}]" for n in range(1, len(sources) + 1))
            lines.append(f"{state.decision.strip()} {markers}")
    if journal.conflicts:
        for conflict in journal.conflicts:
            x, y = conflict.left, conflict.right
            left, right = state.findings[x - 1], state.findings[y - 1]
            if left.source in sources and right.source in sources:
                lines.append(
                    ("Divergence à résoudre" if fr else "Unresolved conflict")
                    + f" [{sources.index(left.source) + 1}] ↔ [{sources.index(right.source) + 1}]"
                )
    if any(s.public for s in sources) and any(not s.public for s in sources):
        lines.append(
            "Les règles internes en vigueur priment."
            if fr
            else "Current internal rules take precedence."
        )
    if "web_unavailable" in journal.issues:
        lines.append(
            "Certaines sources publiques n’ont pas pu être consultées."
            if fr
            else "Some public sources could not be consulted."
        )
    if "budget" in journal.issues:
        lines.append("Budget atteint." if fr else "Budget reached.")
    if "verification_failed" in journal.issues:
        lines.append("Vérification incomplète." if fr else "Verification incomplete.")
    if state.intent == "decision" and sources and not state.decision:
        lines.append(
            "Je n’ai pas pu confirmer la décision à prendre."
            if fr
            else "I couldn’t confirm which action to take."
        )
    for action in journal.actions:
        if not action.covered and action.mission.priority == "essential":
            lines.append(
                ("Point ouvert · " if fr else "Open question · ")
                + safe_note(action.mission.question)
            )
    return "\n".join(lines), sources
