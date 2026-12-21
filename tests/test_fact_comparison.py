"""Verify the comparison and each attribution, including corrections."""

import json
from uuid import uuid4

import pytest

from service import assistant, comparison
from service.blocks import Cell
from service.schemas import Passage

QUESTION = (
    "Given the actual duration of the morning rehearsal at the conservatory, "
    "can the entire rehearsal fit in the reserved slot at the town hall?"
)
SLOT = "The town hall is reserved for 40 minutes."
DURATION = "The morning rehearsal takes 55 minutes."
OUTCOME = "No. The rehearsal is longer than the reserved slot."


def sources() -> list[Passage]:
    return [
        Passage(
            id=uuid4(),
            document_id=uuid4(),
            version=1,
            title="Schedule",
            body=text,
            page=None,
            section=None,
        )
        for text in (SLOT, DURATION)
    ]


def proposal(
    slot: str = SLOT, duration: str = DURATION, decision: str = OUTCOME
) -> dict[str, object]:
    return {
        "facts": [{"source": 2, "text": duration}, {"source": 1, "text": slot}],
        "decision": decision,
    }


def test_facts_follow_their_own_records_before_the_conclusion_is_accepted() -> None:
    docs = sources()
    calls = []

    def complete(instruction: str, prompt: str) -> str:
        calls.append(instruction)
        if len(calls) == 1:
            return '{"sources":[1,2]}'
        if len(calls) == 2:
            return json.dumps(proposal())
        data = json.loads(prompt)
        assert data["decision"] == OUTCOME
        assert data["numeric_order"] == {"first_relative_to_second": "less"}
        assert [(r["source"], r["text"], r["fact"]) for r in data["evidence"]] == [
            (1, SLOT, SLOT),
            (2, DURATION, DURATION),
        ]
        return '{"relation":"applicable","checks":[{"source":2,"correct":true},{"source":1,"correct":true}],"valid":true}'

    assert assistant.compose(QUESTION, "en", docs, {}, [], complete) == (
        f"{OUTCOME} {SLOT} [1] {DURATION} [2]",
        [p.id for p in docs],
    )
    assert len(calls) == 3


@pytest.mark.parametrize(
    ("left", "right", "order"),
    [
        ("12,50 kg", "12.5 kilogrammes", "equal"),
        ("-6 °C", "-9 °C", "greater"),
        ("9 h 30", "11:00", "earlier clock time"),
        ("3 hours", "200 min", "less"),
        ("75 minutes", "une heure", "greater"),
        ("1,5 heure", "5 400 secondes", "equal"),
        ("2 years", "24 mois", "equal"),
        ("1 day", "24 hours", None),
        ("1 month", "30 days", None),
        ("1 month", "60 seconds", None),
        ("Le départ est à 9 h.", "Arrivée prévue à 09:00.", "same clock time"),
        ("Départ à 17:05", "Arrival at 17:04", "later clock time"),
        ("09:00 UTC", "09:00 CET", None),
        ("1 h 30 min", "2 h 15 min", None),
        ("48 % environ", "48 %", None),
        ("30 € per hour", "50 € per day", None),
        ("Rate per hour: 30 €", "Fee per day: 50 €", None),
        ("10 per cent", "13 %", "less"),
        ("10 km/h", "11 km", None),
        ("East: 10 kg, west: 10 kg", "20 kg", None),
        ("9:00 and 09:00", "09:00", None),
        ("less than 10 kg", "10 kg", None),
        ("15 kg", "au moins 15 kg", None),
        ("5 %", "6 percentage points", None),
        ("1.234 kg", "2 kg", None),
        ("15 seats", "20 tickets", None),
        ("12 kg to 14 kg", "15 kg", None),
    ],
)
def test_order_requires_a_single_unambiguous_common_unit(
    left: str, right: str, order: str | None
) -> None:
    assert comparison.numeric_order([left, right]) == order
    assert comparison.numeric_order([left, right, right]) is None


@pytest.mark.parametrize(
    ("source", "incorrect"),
    [
        (
            "The reservation lasts < 40 minutes.",
            "The reservation lasts at most 40 minutes.",
        ),
        (
            "Durée de réservation : au moins 40 minutes.",
            "Réservation de moins de 40 minutes.",
        ),
        ("Slot HR-61: 40 minutes. Slot HR-62: 90 minutes.", "Slot HR-61: 90 minutes."),
        ("Train ST-39 à 09:00. Train ST-58 à 12:00.", "Train ST-39 à 12:00."),
        (
            "The reservation lasts no more than 40 minutes.",
            "The reservation lasts more than 40 minutes.",
        ),
        ("Réservation de 40 minutes au maximum.", "Réservation de plus de 40 minutes."),
    ],
)
def test_fact_cannot_change_an_explicit_bound_or_reassign_a_measurement(
    source: str, incorrect: str
) -> None:
    docs = sources()
    docs[0].body = source

    def reply(instruction: str, prompt: str) -> str:
        if instruction.startswith(comparison.AUDIT):
            return '{"valid":true,"relation":"applicable","checks":[{"source":1,"correct":true},{"source":2,"correct":true}]}'
        return json.dumps(proposal(slot=incorrect))

    assert (
        comparison.resolve(
            QUESTION, "en", docs, [{"text": p.body} for p in docs], {}, reply
        )
        is None
    )


@pytest.mark.parametrize("rule_source", [1, 2])
@pytest.mark.parametrize(
    ("limit", "satisfied"),
    [
        ("<", False),
        ("au plus", True),
        ("more than", False),
        ("at least", True),
        ("not less than", True),
    ],
)
def test_boundary_applies_to_the_observation_even_when_sources_are_reversed(
    rule_source: int,
    limit: str,
    satisfied: bool,
) -> None:
    docs = sources()
    rule = docs[rule_source - 1]
    observation = docs[2 - rule_source]
    rule.body = f"Reservation: {limit} 1 hour."
    observation.body = "Week 3 · Rehearsal (minutes)\n60"
    observation.location = Cell(
        address="B4", label="Week 3", heading="Rehearsal (minutes)", value="60"
    )
    duration = "The rehearsal in Week 3 lasts 60 minutes."
    question = "Does the week 3 rehearsal meet the reservation's duration requirement?"
    decision = "Yes." if satisfied else "No."
    calls = []

    def reply(instruction: str, prompt: str) -> str:
        calls.append(instruction)
        if len(calls) == 1:
            left, right = (
                (rule.body, duration) if rule_source == 1 else (duration, rule.body)
            )
            return json.dumps(proposal(left, right, decision))
        data = json.loads(prompt)
        assert data["boundary_check"] == {
            "rule_source": rule_source,
            "value_source": 3 - rule_source,
            "satisfied": satisfied,
        }
        assert "numeric_order" not in data
        assert data["evidence"][2 - rule_source]["fact"] == duration
        return '{"valid":true,"relation":"applicable","checks":[{"source":1,"correct":true},{"source":2,"correct":true}]}'

    result = comparison.resolve(
        question, "en", docs, [{"text": p.body} for p in docs], {}, reply
    )
    assert (
        result and result[0].startswith(decision) and result[1] == [p.id for p in docs]
    )
    assert len(calls) == 2


def test_values_stay_with_their_technical_entry_across_languages() -> None:
    docs = sources()
    docs[0].body = "Départ ST-41 à 11 h 15. Départ ST-48 à 10 h 00."
    claim = "Train ST-41 leaves at 11:15."
    assert comparison.attributed(claim, docs[0])
    assert not comparison.attributed("Train ST-41 leaves at 10:00.", docs[0])


@pytest.mark.parametrize("relation", ["comparison", "missing", None])
def test_omitted_rate_period_cannot_supply_a_numeric_order(
    relation: str | None,
) -> None:
    docs = sources()
    docs[0].body = "Studio: €40 per hour."
    docs[1].body = "Gallery: €55 per day."
    request = "Can we compare the hourly charges for the studio and gallery directly?"
    decision = "No. The billing periods differ."
    calls = []

    def reply(instruction: str, prompt: str) -> str:
        calls.append(instruction)
        if len(calls) == 1:
            return json.dumps(proposal("Studio: €40.", "Gallery: €55.", decision))
        data = json.loads(prompt)
        assert "numeric_order" not in data and "boundary_check" not in data
        assert "relation" in instruction
        return json.dumps(
            {
                "relation": relation,
                "valid": True,
                "checks": [{"source": i, "correct": True} for i in (1, 2)],
            }
        )

    result = comparison.resolve(
        request, "en", docs, [{"text": p.body} for p in docs], {}, reply
    )
    assert len(calls) == 2
    assert bool(result) == (relation == "comparison")


@pytest.mark.parametrize(
    "draft",
    [
        proposal(SLOT.replace("40", "55"), DURATION.replace("55", "40")),
        proposal(SLOT.replace("minutes", "hours")),
        proposal("The town hall is reserved for 40 minutes. [2]"),
        proposal(decision=" "),
        {"facts": [{"source": 1, "text": SLOT}], "decision": OUTCOME},
        {"facts": [{"source": n, "text": SLOT} for n in (1, 1)], "decision": OUTCOME},
        {"facts": [{"source": n, "text": SLOT} for n in (0, 3)], "decision": OUTCOME},
    ],
)
def test_invalid_fact_mapping_cannot_receive_an_overall_approval(
    draft: dict[str, object],
) -> None:
    responses = iter([{"sources": [1, 2]}, draft])
    assert assistant.compose(
        QUESTION, "en", sources(), {}, [], lambda *_: json.dumps(next(responses))
    ) == (assistant.ABSTAIN["en"], [])


@pytest.mark.parametrize("repeat_mistake", [True, False])
def test_scenario_quantity_cannot_be_attributed_to_a_publication(
    repeat_mistake: bool,
) -> None:
    docs = sources()
    request = QUESTION + " Assume the booking starts after a 7 minute break."
    calls: list[str] = []
    mistake = proposal(slot=SLOT + " A 7 minute break precedes it.")

    def complete(instruction: str, prompt: str) -> str:
        calls.append(instruction)
        assert "precedes it" not in prompt
        if len(calls) == 1:
            return '{"sources":[1,2]}'
        if len(calls) == 2:
            return json.dumps(mistake)
        if len(calls) == 3:
            assert instruction.startswith("Answer in English")
            return json.dumps(mistake if repeat_mistake else proposal())
        assert instruction.startswith(comparison.AUDIT)
        return '{"relation":"applicable","checks":[{"source":1,"correct":true},{"source":2,"correct":true}],"valid":true}'

    answer, ids = assistant.compose(request, "en", docs, {}, [], complete)
    if repeat_mistake:
        assert (answer, ids) == (assistant.ABSTAIN["en"], [])
        assert len(calls) == 3
    else:
        assert "7" not in answer and ids == [p.id for p in docs]
        assert len(calls) == 4


def test_single_selection_keeps_only_a_distinct_complementary_leader() -> None:
    first, second = sources()
    first.body = "The morning rehearsal lasts 55 minutes."
    second.body = "The chamber booking allows 40 minutes."
    parts = ["morning rehearsal", "chamber booking"]
    assert comparison.complementary(parts, first, second)
    assert comparison.complementary(parts[::-1], first, second)
    assert not comparison.complementary(parts, first, first)
    second.body = "Booking closes Friday."
    assert not comparison.complementary(parts, first, second)
    second.body = "Morning rehearsal and chamber booking."
    assert not comparison.complementary(parts, first, second)


def test_shared_identifier_requires_consistent_matches_and_numbers() -> None:
    docs = sources()
    question = "For CON-72, " + QUESTION
    for p in docs:
        p.body = "CON-72 " + p.body
    matches = {p.id: ["con-72"] for p in docs}
    outputs = iter(
        [
            {"sources": [1, 2]},
            proposal(),
            {
                "valid": True,
                "relation": "applicable",
                "checks": [{"source": i, "correct": True} for i in (1, 2)],
            },
        ]
    )
    answer, ids = assistant.compose(
        question, "en", docs, matches, [], lambda *_: json.dumps(next(outputs))
    )
    assert OUTCOME in answer and ids == [p.id for p in docs]
    matches[docs[1].id] = ["con-73"]
    assert (
        comparison.shortlist(question, docs, [{}, {}], matches, lambda *_: "") is None
    )


def test_entries_in_one_publication_are_renumbered_with_their_own_ids() -> None:
    slot, duration = sources()
    duration.document_id = slot.document_id
    unrelated = sources()[0]
    unrelated.body = "The dance studio is free on Fridays."
    calls = []

    def complete(instruction: str, prompt: str) -> str:
        calls.append(instruction)
        if len(calls) == 1:
            return '{"sources":[3,1]}'
        data = json.loads(prompt)
        assert unrelated.body not in prompt
        if len(calls) == 2:
            assert [(r["source"], r["text"]) for r in data["passages"]] == [
                (1, DURATION),
                (2, SLOT),
            ]
            return json.dumps({"answer": OUTCOME, "sources": [1, 2]})
        assert data["evidence"] == [DURATION, SLOT]
        return '{"valid":true}'

    assert assistant.compose(
        QUESTION, "en", [slot, unrelated, duration], {}, [], complete
    ) == (f"{OUTCOME} [1] [2]", [duration.id, slot.id])
    assert len(calls) == 3


@pytest.mark.parametrize("difference", [15, 25])
def test_recompute_claimed_difference_from_both_publications(difference: int) -> None:
    docs = sources()
    decision = f"The rehearsal exceeds the slot by {difference} minutes."
    replies = iter(
        [
            {"sources": [1, 2]},
            proposal(decision=decision),
            {
                "valid": True,
                "relation": "applicable",
                "checks": [{"source": i, "correct": True} for i in (1, 2)],
                "calculations": [
                    {
                        "left": "55 minutes",
                        "operation": "subtract",
                        "right": "40 minutes",
                    }
                ],
            },
        ]
    )
    answer, ids = assistant.compose(
        QUESTION + " By how much?",
        "en",
        docs,
        {},
        [],
        lambda *_: json.dumps(next(replies)),
    )
    if difference == 15:
        assert answer.startswith(decision) and ids == [p.id for p in docs]
    else:
        assert (answer, ids) == (assistant.ABSTAIN["en"], [])


@pytest.mark.parametrize("use_calculation", [True, False])
def test_decision_cannot_borrow_a_measurement_from_an_unrelated_booking(
    use_calculation: bool,
) -> None:
    docs = sources()
    docs[1].body += " The evening rehearsal takes 70 minutes."
    decision = (
        "The rehearsal exceeds the slot by 30 minutes."
        if use_calculation
        else "No. The morning rehearsal needs 70 minutes."
    )
    operation = {"left": "70 minutes", "operation": "subtract", "right": "40 minutes"}
    replies = iter(
        [
            {"sources": [1, 2]},
            proposal(decision=decision),
            {
                "valid": True,
                "relation": "applicable",
                "checks": [{"source": i, "correct": True} for i in (1, 2)],
                "calculations": [operation] if use_calculation else [],
            },
        ]
    )
    assert assistant.compose(
        QUESTION + " By how much?",
        "en",
        docs,
        {},
        [],
        lambda *_: json.dumps(next(replies)),
    ) == (assistant.ABSTAIN["en"], [])


@pytest.mark.parametrize("relation", [None, "missing", "applicable"])
def test_correct_measurements_do_not_prove_a_rule_governs_the_case(
    relation: str | None,
) -> None:
    docs = sources()
    checks = [{"source": i, "correct": True} for i in (1, 2)]
    review: dict[str, object] = {"valid": True, "checks": checks}
    if relation:
        review["relation"] = relation
    replies = iter([{"sources": [1, 2]}, proposal(), review])
    result = assistant.compose(
        QUESTION, "en", docs, {}, [], lambda *_: json.dumps(next(replies))
    )
    if relation == "applicable":
        assert result[1] == [p.id for p in docs]
    else:
        assert result == (assistant.ABSTAIN["en"], [])


def test_comparison_preserves_subject_order_when_second_subject_ranks_first() -> None:
    docs = sources()
    docs[0].body = "Le réseau central de chauffage nécessite 920 euros."
    docs[1].body = "Le forage géothermique coûte 870 euros."
    question = (
        "Pour les travaux de cet hiver, le forage géothermique est-il plus cher "
        "que le réseau central de chauffage de notre résidence ?"
    )
    decision = "Non, le forage est moins cher."
    records = [docs[1], docs[0]]

    def complete(instruction: str, prompt: str) -> str:
        data = json.loads(prompt)
        if "passages" in data:
            return '{"sources":[1,2]}'
        assert [p["text"] for p in data["evidence"]] == [p.body for p in records]
        if "decision" not in data:
            return json.dumps(proposal(records[0].body, records[1].body, decision))
        assert data["numeric_order"]["first_relative_to_second"] == "less"
        return json.dumps(
            {
                "relation": "comparison",
                "valid": True,
                "checks": [{"source": i, "correct": True} for i in (1, 2)],
            }
        )

    answer, ids = assistant.compose(question, "fr", docs, {}, [], complete)
    assert ids == [p.id for p in records]
    assert answer == f"{decision} {records[0].body} [1] {records[1].body} [2]"


@pytest.mark.parametrize(
    ("unit_price", "count", "valid"),
    [("6 euros", "18", True), ("6", "18", False), ("6 euros", "19", False)],
)
def test_employee_count_can_multiply_only_the_cited_unit_price(
    unit_price: str, count: str, valid: bool
) -> None:
    docs = sources()
    docs[0].body = "Standard admission costs 6 euros per person."
    docs[1].body = "The maximum party size is 25 people."
    outcome = "Yes, the group can enter for 108 euros."
    replies = iter(
        [
            {"sources": [1, 2]},
            proposal(docs[0].body, docs[1].body, outcome),
            {
                "valid": True,
                "relation": "applicable",
                "checks": [{"source": i, "correct": True} for i in (1, 2)],
                "calculations": [
                    {"left": unit_price, "operation": "multiply", "right": count}
                ],
            },
        ]
    )
    result, cited = assistant.compose(
        "Given the standard admission price and the maximum party size at the museum, "
        "can 18 people enter together for less than 130 euros?",
        "en",
        docs,
        {},
        [],
        lambda *_: json.dumps(next(replies)),
    )
    if valid:
        assert result.startswith(outcome) and cited == [p.id for p in docs]
    else:
        assert (result, cited) == (assistant.ABSTAIN["en"], [])
