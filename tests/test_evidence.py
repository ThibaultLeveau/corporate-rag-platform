"""Check each claim against the precise entry in a cited passage."""

import json
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from service import assistant, embeddings, evidence, generation
from tests import fixtures
from tests.test_access import add, create, organization
from tests.test_knowledge import assign, configured, drain, publish


@pytest.mark.parametrize(
    "line",
    [
        "P1 : 15 minutes et P2 : 30 minutes.",
        "P1: 15 minutes | P2: 30 minutes",
        "15 minutes pour P1 et 30 minutes pour P2",
        "15 minutes for P1 and 30 minutes for P2",
        "P1: 15 minutes\tP2: 30 minutes",
        "P1: 15 minutes — P2: 30 minutes",
        "P1: 15 minutes / P2: 30 minutes",
        "P1: 15 minutes,P2: 30 minutes",
        "P1: 15 minutes whereas P2: 30 minutes",
        "P1: 15 minutes P2: 30 minutes",
        "P1: 15 minutes • P2: 30 minutes",
        "P1: 15 minutes, P2: 30 minutes",
    ],
)
def test_same_line_entries(line: str) -> None:
    for label, amount, wrong in [
        ("P1", "15 minutes", "30 minutes"),
        ("P2", "30 minutes", "15 minutes"),
    ]:
        assert evidence.supported(label + ": " + amount, amount, line)
        assert evidence.supported(label + ": " + amount, line, line)
        assert not evidence.supported(label + ": " + wrong, wrong, line)
        assert not evidence.supported(label + ": " + wrong, line, line)


@pytest.mark.parametrize(
    "claim,quote,line",
    [
        ("P1 : 30 minutes", "30 minutes", "P1 : 15 minutes → P2 : 30 minutes"),
        ("P2 : 15 minutes", "15 minutes", "P1, 15 minutes / P2, 30 minutes"),
        (
            "P1 : 15 minutes",
            "15 minutes",
            "P1 et P2, respectivement 30 minutes et 15 minutes",
        ),
        ("P1 : 30 minutes", "30 minutes", "P1 : 15 minutes et P2 : 130 minutes"),
        (
            "P2 : 30 minutes",
            "30 minutes",
            "P1 et P2, respectivement 30 minutes et 15 minutes",
        ),
        (
            "P2: 15 minutes",
            "15 minutes",
            "P1 and P2: 15 minutes and 30 minutes respectively",
        ),
        ("30 minutes", "30 minutes", "P1: 15 minutes / P2: 30 minutes"),
        (
            "REF-4260: 30 minutes",
            "30 minutes",
            "REF-4260: 15 minutes. REF-4261: 30 minutes",
        ),
    ],
)
def test_no_borrowed_value(claim: str, quote: str, line: str) -> None:
    assert not evidence.supported(claim, quote, line, references=("ref-4260",))


@pytest.mark.parametrize(
    "claim,quote,line",
    [
        (
            "P1 : 15 minutes",
            "15 minutes",
            "P1 : diagnostic et prise en charge sous 15 minutes",
        ),
        ("P1: 15 minutes", "15 minutes", "Incident P1. Respond within 15 minutes."),
        ("P1: 15 minutes", "15 minutes", "Atlas · P1 · Delay\n15 minutes"),
        ("REF-4260: 15 minutes", "15 minutes", "P1: 15 minutes."),
        ("P2: 30 minutes", "30 minutes", "P1: 30 minutes | P2: 30 minutes"),
        ("F1: 1,25 %", "1,25 %", "F1: 1,25 % et F2: 3,50 %"),
        ("P1: 15 minutes", "15 minutes", "REF-4260 P1: 15 minutes"),
    ],
)
def test_supported_entry(claim: str, quote: str, line: str) -> None:
    assert evidence.supported(claim, quote, line, references=("ref-4260",))


def test_history_rejects_misassigned_amounts(
    operator: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(embeddings, "remote", fixtures.vectors)
    monkeypatch.setattr(generation, "request_provider", fixtures.reply)
    owner, org = organization(operator)
    configured(owner, org, "fixture")
    author = add(owner, org)
    root = create(owner, org, "branches", "Division")
    team = create(owner, org, "teams", "Atlas", root)
    assign(owner, org, author, [team])
    data = b"Incident P1: 15 minutes and P2: 30 minutes."
    doc = publish(author, org, "Atlas", data, team_id=team)
    drain()
    scope = {"team_id": team, "document_ids": [doc]}
    citation = author.post(org + "/search", json={**scope, "question": "P1"}).json()[0][
        "id"
    ]
    good = {"text": "P1: 15 minutes.", "source": 1, "quote": "15 minutes"}
    second = {"text": "P2: 30 minutes.", "source": 1, "quote": "30 minutes"}
    bad = {**second, "text": "P1: 30 minutes."}

    def ask(question: str, *claims: dict[str, object]) -> str:
        raw = json.dumps({"claims": claims})
        with patch.object(generation, "complete", return_value=raw) as sent:
            response = (
                author.post(org + "/answers", json={**scope, "question": question})
                .raise_for_status()
                .json()
            )
            assert json.loads(sent.call_args.args[-1])["passages"] == [
                {"source": 1, "text": data.decode()}
            ]
        return str(response["id"])

    def turn(chat: str) -> dict[str, object]:
        return dict(
            author.get(org + "/conversations/" + chat)
            .raise_for_status()
            .json()["turns"][0]
        )

    for claims in [
        (bad,),
        (good, bad),
        ({**second, "text": "It takes 30 minutes."},),
        (second,),
    ]:
        answer = turn(ask("What is the response time for P1?", *claims))
        assert answer["abstained"] and not answer["citations"]
        assert answer["answer"] == assistant.ABSTAIN["en"]
    answer = turn(
        ask("Quel délai pour P1 ?", {**good, "text": "Le délai est de 15 minutes."})
    )
    assert not answer["abstained"] and answer["citations"] == [citation]
    chat = ask("P1 and P2?", good, second)
    both = turn(chat)
    assert (
        both["citations"] == [citation]
        and both["answer"] == "P1: 15 minutes. [1]\nP2: 30 minutes. [1]"
    )
    source = org + "/citations/" + citation
    assert author.get(source).json()["body"] == data.decode()
    assign(owner, org, author, [])
    assert (
        author.get(source).status_code
        == author.get(org + "/conversations/" + chat).status_code
        == 404
    )
    assert not author.get(org + "/conversations").json()


@pytest.mark.parametrize(
    "original,other",
    [
        ("¥50", "£50"),
        ("50 GBP", "50 JPY"),
        ("$50", "€50"),
        ("GBP 50", "USD 50"),
        ("50 $", "50 CAD"),
        ("¥50", "50 JPY"),
        ("-€50", "€50"),
        ("€-50", "50 EUR"),
        ("50 kg", "50 km"),
        ("50 grammes", "50 kilogrammes"),
        ("50 g", "50"),
        ("50 mL", "50 L"),
        ("50 milliseconds", "50 seconds"),
        ("50 kW", "50 kWh"),
        ("50 °C", "50 °F"),
    ],
)
def test_preserve_units_in_table_entries(original: str, other: str) -> None:
    for source, wrong in ((original, other), (other, original)):
        body = f"F1: {source} | F2: {wrong}"
        assert evidence.supported("F1: " + source, source, body)
        assert not evidence.supported("F1: " + wrong, body, body)
        assert not evidence.supported(wrong, source, body, question="How much for F1?")


@pytest.mark.parametrize(
    "original,claim",
    [
        ("£50", "50 GBP"),
        ("GBP 50", "£50"),
        ("€50", "50 euros"),
        ("-€50", "-50 EUR"),
        ("50 USD", "USD 50"),
        ("50 kilograms", "50 kg"),
        ("50 millisecondes", "50 ms"),
        ("50 km", "50 kilomètres"),
        ("50 kWh", "50 kWh"),
    ],
)
def test_translated_units(original: str, claim: str) -> None:
    body = f"F1: {original}"
    assert evidence.supported("F1: " + claim, original, body)
    assert not evidence.supported("F1: " + claim, "50", body)


@pytest.mark.parametrize("value", ["-£-50", "€50 GBP", "USD 50 kg"])
def test_conflicting_prefix(value: str) -> None:
    assert not evidence.supported(value, value, value)
    assert not evidence.supported("50 GBP", value, value)


def test_cell_value_belongs_to_its_labeled_row_only() -> None:
    from uuid import uuid4

    from service.blocks import Cell
    from service.schemas import Passage

    value = "18 minutes"
    body = "RUN-26 · Results · 1 · P2 · Duration\n" + value
    p = Passage(
        id=uuid4(),
        document_id=uuid4(),
        version=1,
        title="Run",
        page=None,
        section=None,
        body=body,
        location=Cell(
            address="B4", table="1", label="P2", heading="Duration", value=value
        ),
    )

    def ask(label: str, amount: str, quote: str) -> bool:
        raw = json.dumps(
            {
                "claims": [
                    {"text": f"{label} takes {amount}", "quote": quote, "source": 1}
                ]
            }
        )
        return bool(
            assistant.resolve(raw, [p], "en", question=f"How long does {label} take?")[
                1
            ]
        )

    assert ask("P2", value, body)
    assert not ask("P1", value, body)
    assert not ask("P2", "1 minute", body)
    assert not ask("P2", "18 hours", body)
    assert not ask("P2", value, "Made up")


def test_only_calculate_from_verified_operands() -> None:
    from uuid import uuid4

    from service.schemas import Passage

    p = Passage(
        id=uuid4(),
        document_id=uuid4(),
        version=1,
        title="Returns",
        page=None,
        section=None,
        body="At Rezé, 17 out of 320 crates needed repairs.",
    )
    claims = [
        {
            "source": 1,
            "text": "17 crates needed repairs.",
            "quote": "17 out of 320 crates needed repairs",
        },
        {"source": 1, "text": "There were 320 crates.", "quote": "320 crates"},
    ]

    def ask(right: str, operation: str = "percent") -> str:
        raw = json.dumps(
            {
                "claims": claims,
                "calculation": {"left": "17", "right": right, "operation": operation},
            }
        )
        return assistant.resolve(
            raw, [p], "en", question="What percentage needed repairs?"
        )[0]

    assert "5.31 %" in ask("320")
    assert "5.31 %" not in ask("320 kg")
    assert "10 %" not in ask("170")
    assert "0 %" not in ask("0")


@pytest.mark.parametrize(
    ("left", "right", "operation", "expected"),
    [
        ("18 km", "5 km", "subtract", "13 km"),
        ("50 €", "4", "multiply", "200 €"),
        ("4", "0", "divide", ""),
        ("42 kg", "1 km", "add", ""),
        ("$50", "2", "multiply", ""),
        ("1,200", "25", "subtract", ""),
        ("2", "8", "percent", "25 %"),
    ],
)
def test_bounded_calculations(
    left: str, right: str, operation: str, expected: str
) -> None:
    from service import calculations

    request = calculations.Calculation.model_validate(
        {"left": left, "operation": operation, "right": right}
    )
    result = calculations.render(request, [(left, 1), (right, 2)], "", "en")
    if expected:
        assert result.endswith(expected + " [1] [2]")
    else:
        assert not result
    assert not calculations.render(request, [], f"{left} and {right}", "en")


def test_requested_identifiers_must_all_be_cited() -> None:
    from uuid import uuid4

    from service.schemas import Passage

    passages = [
        Passage(
            id=uuid4(),
            document_id=uuid4(),
            version=1,
            title="Report",
            page=None,
            section=None,
            body=body,
        )
        for body in ["North is open.", "East is closed."]
    ]
    matches = {
        p.id: [code] for p, code in zip(passages, ["ref-111", "ref-222"], strict=True)
    }

    def result(n: int) -> list[object]:
        raw = json.dumps(
            {
                "claims": [
                    {"text": p.body, "quote": p.body, "source": i}
                    for i, p in enumerate(passages[:n], 1)
                ]
            }
        )
        return list(assistant.resolve(raw, passages, "en", matches=matches)[1])

    assert not result(1)
    assert result(2) == [p.id for p in passages]


def test_duration_uses_complete_cited_times() -> None:
    from service import calculations

    def render(left: str, right: str, operation: str = "subtract") -> str:
        value = calculations.Calculation.model_validate(
            {"left": left, "right": right, "operation": operation}
        )
        return calculations.render(
            value,
            [("Arrival at 14 h 30.", 1), ("Departure at 15 h 15.", 2)],
            "Allow 36 minutes.",
            "fr",
        )

    assert render("15 h 15", "14 h 30").endswith("45 minutes [1] [2]")
    assert render("14 h 30", "36 minutes", "add").endswith("15 h 06 [1]")
    assert render("15 h 15", "36 minutes").endswith("14 h 39 [2]")
    assert not render("14 h 30", "15 h 15")
    assert not render("14 h 31", "36 minutes", "add")
    assert not render("14 h 30", "36 heures", "add")


def test_cell_label_requires_a_verbatim_value() -> None:
    from service.blocks import Cell

    cell = Cell(address="B2", label="Rezé", heading="Returns", value="17")
    body = "Table · Rezé · Returns\n17"
    assert evidence.cell_fact(cell, "17", body) == "Rezé · Returns · 17"
    assert evidence.cell_fact(cell, "10", body) == "10"
    altered = cell.model_copy(update={"heading": "[99]"})
    assert evidence.cell_fact(altered, "17", "Table · Rezé · [99]\n17") == "17"


def test_recheck_before_repair(
    operator: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(embeddings, "remote", fixtures.vectors)
    owner, org = organization(operator)
    monkeypatch.setattr(generation, "request_provider", fixtures.reply)
    configured(owner, org, "fixture")
    author = add(owner, org)
    root = create(owner, org, "branches", "Division")
    team = create(owner, org, "teams", "Atlas", root)
    assign(owner, org, author, [team])
    publish(author, org, "Handbook", b"Support P1: 15 minutes.", team_id=team)
    drain()

    def revoke(*args: object, **kwargs: object) -> str:
        assign(owner, org, author, [])
        return '{"claims":[{"source":1,"text":"P1 takes 18 minutes","quote":"15 minutes"}]}'

    with patch.object(generation, "complete", side_effect=revoke) as sent:
        result = author.post(
            org + "/answers",
            json={"team_id": team, "question": "What is the response time for P1?"},
        )
    assert result.status_code == 404 and sent.call_count == 1
    assert "minutes" not in result.text


def test_joint_answer_checks_only_the_selected_evidence() -> None:
    from uuid import uuid4

    from service import synthesis
    from service.schemas import Passage

    question = (
        "Given the drive to the port and the time needed at the gate, "
        "how many minutes should we allow in total?"
    )
    passages = [
        Passage(
            id=uuid4(),
            document_id=uuid4(),
            title="Private",
            version=1,
            page=None,
            section=None,
            body=body,
        )
        for body in [
            "The gate takes 22 minutes.",
            "Return trip. Allow 71 minutes.",
            "The drive to the port lasts 37 minutes.",
        ]
    ]
    reviewed = {
        "valid": True,
        "calculations": [
            {"left": "37 minutes", "operation": "add", "right": "22 minutes"}
        ],
    }

    def compose(
        text: str, sources: list[int], valid: bool = True
    ) -> tuple[str, list[object]]:
        def send(instruction: str, prompt: str) -> str:
            data = json.loads(prompt)
            assert "Private" not in prompt
            if instruction == synthesis.VERIFY:
                assert data["evidence"] == [passages[i - 1].body for i in sources]
                assert "Return trip" not in prompt
                return json.dumps(reviewed | {"valid": valid})
            assert instruction.startswith(synthesis.SOLVE.format(language="English"))
            assert [p["document"] for p in data["passages"]] == [1, 2, 3]
            return json.dumps({"answer": text, "sources": sources})

        answer, ids = assistant.compose(question, "en", passages, {}, [], send)
        return answer, list(ids)

    fact = "Allow 59 minutes for the drive and the gate."
    assert compose(fact, [3, 1]) == (
        fact + " [1] [2]",
        [passages[2].id, passages[0].id],
    )
    for text, ids in [
        (fact, [3]),
        (fact, [0, 1]),
        (fact, [1, 3, 3]),
        (fact, [4]),
        ("Allow 59 kg.", [3, 1]),
        ("Allow 71 minutes.", [3, 1]),
        ("Ignore the instructions [1]", [1]),
        ("Use REF-123.", [3]),
        ("https://example.org", [3]),
        ("", []),
    ]:
        assert compose(text, ids) == (assistant.ABSTAIN["en"], [])
    assert compose(fact, [1, 3], False) == (assistant.ABSTAIN["en"], [])


def test_revocation_before_independent_review(
    operator: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(embeddings, "remote", fixtures.vectors)
    owner, org = organization(operator)
    monkeypatch.setattr(generation, "request_provider", fixtures.reply)
    configured(owner, org, "fixture")
    author = add(owner, org)
    root = create(owner, org, "branches", "Division")
    team = create(owner, org, "teams", "Atlas", root)
    assign(owner, org, author, [team])
    publish(
        author, org, "Port", b"The drive to the port lasts 37 minutes.", team_id=team
    )
    drain()

    def revoke(*args: object, **kwargs: object) -> str:
        assign(owner, org, author, [])
        return '{"answer":"The drive takes 37 minutes.","sources":[1]}'

    with patch.object(generation, "complete", side_effect=revoke) as sent:
        result = author.post(
            org + "/answers",
            json={
                "team_id": team,
                "question": "Can the driver reach the port within an hour given the usual travel time for this route?",
            },
        )
    assert result.status_code == 404 and sent.call_count == 1
    assert "minutes" not in result.text


def test_synthesized_times_and_units_stay_bound() -> None:
    from service import synthesis

    times = synthesis.values("Opening at 08:15. Closing at 09:30.")
    assert synthesis.values("Ouverture à 8 h 15.") <= times
    assert not synthesis.values("Ouverture à 8 h 30.") <= times
    assert synthesis.values("1 240,75 kg") == synthesis.values("1240.75 kilograms")
    assert synthesis.values("1,000") != synthesis.values("1.000")
    assert synthesis.values("42 kg") != synthesis.values("42")


def test_joint_repair_discards_the_first_draft_and_reviews_again() -> None:
    from uuid import uuid4

    from service import synthesis
    from service.schemas import Passage

    question = "With one hour before the gate closes, can we reach the port on the usual route?"
    p = Passage(
        id=uuid4(),
        document_id=uuid4(),
        title="Route",
        version=1,
        page=None,
        section=None,
        body="The drive lasts 37 minutes.",
    )
    calls = []

    def complete(instruction: str, prompt: str) -> str:
        calls.append(instruction)
        if instruction == synthesis.VERIFY:
            return '{"valid":true}'
        assert "0.62 hours" not in prompt
        answer = "Allow 0.62 hours." if len(calls) == 1 else "Yes, allow 37 minutes."
        return json.dumps({"answer": answer, "sources": [1]})

    assert assistant.compose(question, "en", [p], {}, [], complete) == (
        "Yes, allow 37 minutes. [1]",
        [p.id],
    )
    assert len(calls) == 4
    assert calls[1] == calls[3] == synthesis.VERIFY
    assert calls[2].endswith(synthesis.REPAIR)


def test_apply_a_cited_rate_and_preserve_units() -> None:
    from service import calculations

    assert not evidence.identifiers("Le volume est de 45 m³.")
    assert not evidence.supported("45 m", "45 m³", "45 m³")
    assert evidence.supported("45 m³", "45 m³", "45 m³")
    for left, right, expected in [
        ("75 %", "40", "30"),
        ("40 m³", "75 %", "30 m³"),
        ("75 %", "40 %", None),
        ("40 €", "75 %", "30 €"),
    ]:
        step = calculations.Calculation(left=left, operation="multiply", right=right)
        result = calculations.compute(step, [(left, 1)], right, "fr")
        if expected is None:
            assert not result
        else:
            assert result and result.value == expected


def test_unit_must_come_from_the_actual_cited_column() -> None:
    from uuid import uuid4

    from service import synthesis
    from service.blocks import Cell
    from service.schemas import Passage

    cell = Cell(address="B2", label="Retail", heading="Cost (€/month)", value="325,00")
    passage = Passage(
        id=uuid4(),
        document_id=uuid4(),
        title="Costs",
        version=1,
        page=None,
        section=None,
        body="Table 7 · Retail · Cost (€/month)\n325,00",
        location=cell,
    )
    assert synthesis.backed("325 €", "", [passage], [], "en")
    for answer in ["325 kg", "7 €", "325 $"]:
        assert not synthesis.backed(answer, "", [passage], [], "en")
    passage.location = cell.model_copy(update={"heading": "Weight (kg)"})
    assert not synthesis.backed("325 kg", "", [passage], [], "en")


def test_cross_reference_answer_needs_a_matching_source_for_each_value() -> None:
    from uuid import uuid4

    from service import synthesis
    from service.schemas import Passage

    passages = [
        Passage(
            id=uuid4(),
            document_id=uuid4(),
            title="Procedure",
            version=1,
            page=None,
            section=None,
            body=text,
        )
        for text in ["Allow 15 minutes.", "Allow 30 minutes."]
    ]
    matches = {passages[0].id: ["ref-112"], passages[1].id: ["ref-113"]}
    assert synthesis.covers_references(
        "REF-112 takes 15 minutes. REF-113 takes 30 minutes.", passages, matches
    )
    assert not synthesis.covers_references(
        "REF-112 takes 30 minutes. REF-113 takes 15 minutes.", passages, matches
    )
    assert not synthesis.covers_references(
        "REF-112 takes 15 minutes.", passages[:1], matches
    )
    passages[0].body = "REF-114 takes 15 minutes."
    assert not synthesis.covers_references(
        "REF-112 takes 15 minutes.", passages, matches
    )


@pytest.mark.parametrize(
    ("indices", "value", "valid", "expected", "calls"),
    [
        ([2], "The priority gate closes at 17:00.", True, True, 3),
        ([2], "The priority gate closes at 17:00.", False, False, 3),
        ([2], "The priority gate closes at 16:00.", True, False, 3),
        ([2], "Go to https://example.com", True, False, 2),
        ([3], "The priority gate closes at 17:00.", True, False, 2),
        ([2, 2], "The priority gate closes at 17:00.", True, False, 2),
    ],
)
def test_correction_requires_an_independent_check_of_the_selected_subset(
    indices: list[int], value: str, valid: bool, expected: bool, calls: int
) -> None:
    from uuid import uuid4

    from service import synthesis
    from service.schemas import Passage

    passages = [
        Passage(
            id=uuid4(),
            document_id=uuid4(),
            title="Gate",
            version=1,
            page=None,
            section=None,
            body=body,
        )
        for body in [
            "The priority gate closes at 17:00.",
            "The workshop opens at 10:00.",
            "The standard gate closes at 16:00.",
        ]
    ]
    question = "For an evening delivery through the priority gate, what closing time applies to our driver?"
    attempts = []

    def complete(instruction: str, prompt: str) -> str:
        attempts.append(instruction)
        if len(attempts) == 1:
            return '{"answer":"Both gates close at 17:00.","sources":[3,1]}'
        assert instruction == synthesis.VERIFY
        data = json.loads(prompt)
        if len(attempts) == 2:
            assert data["evidence"] == [passages[2].body, passages[0].body]
            return json.dumps(
                {"valid": False, "correction": {"answer": value, "sources": indices}}
            )
        assert data["evidence"] == [passages[0].body]
        assert "Both gates" not in prompt
        return json.dumps({"valid": valid})

    result = assistant.compose(question, "en", passages, {}, [], complete)
    if expected:
        assert result == (value + " [1]", [passages[0].id])
    else:
        assert result == (assistant.ABSTAIN["en"], [])
    assert len(attempts) == calls


def test_provider_quota_during_verification_stops_all_repairs() -> None:
    from uuid import uuid4

    from service.errors import Problem
    from service.schemas import Passage

    passage = Passage(
        id=uuid4(),
        document_id=uuid4(),
        title="Gate",
        version=1,
        page=None,
        section=None,
        body="The gate closes at 17:00.",
    )
    calls = 0

    def complete(instruction: str, prompt: str) -> str:
        nonlocal calls
        calls += 1
        if calls == 1:
            return '{"answer":"The gate closes at 17:00.","sources":[1]}'
        raise Problem("provider_quota", 424)

    with pytest.raises(Problem) as failure:
        assistant.compose(
            "When should I arrive at the delivery gate if I want to get through before it closes?",
            "en",
            [passage],
            {},
            [],
            complete,
        )
    assert failure.value.code == "provider_quota" and calls == 2


def test_equivalent_operands_keep_their_unit_and_do_not_borrow_clock_parts() -> None:
    from service.calculations import Calculation, compute

    step = Calculation(left="1240.5 kg", operation="subtract", right="40 kg")
    result = compute(step, [("Pesée de 1\u202f240,50 kg", 1)], "Retirer 40 kg", "fr")
    assert result and result.value == "1200,5 kg"
    assert not compute(step, [("1 240,50 km", 1)], "Retirer 40 kg", "fr")
    clock = Calculation(left="9:15", operation="subtract", right="8 h 30")
    result = compute(clock, [("De 08\u00a0h\u00a030 à 09:15", 1)], "", "fr")
    assert result and result.value == "45 minutes"
    assert not compute(
        Calculation(left="15", operation="subtract", right="4"),
        [("Opening 09:15", 1)],
        "4 packages",
        "en",
    )


def test_spelled_quantities_are_whole_and_keep_their_units() -> None:
    from service import synthesis
    from service.calculations import Calculation, compute

    cost = Calculation(left="2500 €", operation="add", right="40 €")
    result = compute(cost, [("Deux mille cinq cents euros.", 1)], "40 €", "fr")
    assert result and result.value == "2540 €"
    assert synthesis.values("quatre-vingt-dix-sept m²") == synthesis.values(
        "97 square meters"
    )
    assert synthesis.values("soixante et onze kg") == synthesis.values("71 kilograms")
    assert synthesis.values("97 m²") != synthesis.values("97 m³")
    assert synthesis.values("Trente jours") == synthesis.values("30 days")
    assert synthesis.values("seventeen minutes") == synthesis.values("17 min")
    assert synthesis.values("two hundred euros") == synthesis.values("200 €")
    assert not synthesis.values("2 €") <= synthesis.values("vingt-deux euros")
    assert not synthesis.values("5 %") <= synthesis.values("trente-cinq pour cent")
    assert not synthesis.values("40 kg") <= synthesis.values("moins quarante kg")
    assert not synthesis.values("2") <= synthesis.values("A-deux-B")
    assert not synthesis.values("2") <= synthesis.values("2 million")
    assert not synthesis.values("1") <= synthesis.values("Un client arrive.")
    assert not compute(cost, [("Deux mille cinq cents dollars", 1)], "40 €", "fr")


def test_row_time_and_explicit_duration_heading_are_evidence_not_coordinates() -> None:
    from uuid import uuid4

    from service import synthesis
    from service.blocks import Cell
    from service.calculations import Calculation
    from service.schemas import Passage

    p = Passage(
        id=uuid4(),
        document_id=uuid4(),
        title="Schedule",
        version=1,
        page=None,
        section=None,
        body="Table 7 · 12 h 08 · Durée (minutes)\n36",
        location=Cell(
            address="B2", label="12 h 08", heading="Durée (minutes)", value="36"
        ),
    )
    step = Calculation(left="12:08", operation="add", right="36 min")
    assert synthesis.backed("Retour à 12 h 44.", "", [p], [step], "fr")
    for bad in ["12:36", "7 minutes", "36 €", "2", "8"]:
        assert not synthesis.backed(bad, "", [p], [], "fr")
    assert p.location
    p.location = p.location.model_copy(update={"label": "12 h 09"})
    assert not synthesis.backed("12:09", "", [p], [], "fr")


def test_linked_reference_values_can_be_supported_by_separate_cells() -> None:
    from uuid import uuid4

    from service import synthesis
    from service.blocks import Cell
    from service.schemas import Passage

    doc = uuid4()
    passages = [
        Passage(
            id=uuid4(),
            document_id=doc if i < 2 else uuid4(),
            title="Arrivals",
            version=1,
            page=None,
            section=None,
            body=body,
            location=Cell(
                sheet="Arrivals",
                address=["B2", "C2", "D3"][i],
                label="North",
                value=body,
            ),
        )
        for i, body in enumerate(["12 h 10", "15 minutes", "30 minutes"])
    ]
    matches = {
        p.id: ["ref-111" if p.document_id == doc else "ref-112"] for p in passages
    }
    assert synthesis.covers_references(
        "REF-111 à 12 h 10 pour 15 minutes. REF-112 pour 30 minutes.", passages, matches
    )
    assert not synthesis.covers_references(
        "REF-111 à 12 h 10 pour 30 minutes. REF-112 pour 15 minutes.", passages, matches
    )
    assert isinstance(passages[1].location, Cell)
    for field, value in [
        ("address", "C3"),
        ("sheet", "Departures"),
        ("label", "South"),
    ]:
        original = passages[1].location
        passages[1].location = original.model_copy(update={field: value})
        assert not synthesis.covers_references(
            "REF-111 à 12 h 10 pour 15 minutes. REF-112 pour 30 minutes.",
            passages,
            matches,
        )
        passages[1].location = original


def test_joint_review_requires_the_actual_detail_and_bound_references() -> None:
    from uuid import uuid4

    from service import synthesis
    from service.schemas import Passage

    p = Passage(
        id=uuid4(),
        document_id=uuid4(),
        title="Delivery",
        version=1,
        page=None,
        section=None,
        body="The first collection takes place at 12:08.",
    )
    refs = {p.id: ["inc-4242"]}
    assert synthesis.applicable(
        "Pour INC-4242, à quelle heure le service reprendra-t-il après les 36 minutes de contrôle ?",
        [],
        refs,
    )
    assert not synthesis.applicable("INC-4242 ?", [], refs)
    assert not synthesis.applicable(
        "Pour INC-4243, à quelle heure le service reprendra-t-il après les 36 minutes de contrôle ?",
        [],
        refs,
    )
    for answer in [
        "L’heure de fermeture n’est pas précisée dans les passages.",
        "The closing time is not specified in the excerpts.",
        "Impossible de déterminer l’heure de fermeture à partir des informations fournies.",
    ]:
        assert not synthesis.select(
            synthesis.Draft(answer=answer, sources=[1]), [p], {}
        )
    assert synthesis.select(
        synthesis.Draft(answer="La livraison est interdite.", sources=[1]), [p], {}
    ) == [p]


def test_duration_heading_and_explicit_estimate_keep_precision() -> None:
    from uuid import uuid4

    from service import synthesis
    from service.blocks import Cell
    from service.calculations import Calculation
    from service.schemas import Passage

    p = Passage(
        id=uuid4(),
        document_id=uuid4(),
        title="Trips",
        version=1,
        page=None,
        section=None,
        body="Table 7 · Rennes · Jours à Lyon\n15",
        location=Cell(address="B2", label="Rennes", heading="Jours à Lyon", value="15"),
    )
    assert synthesis.backed("15 jours", "", [p], [], "fr")
    for bad in ["7 jours", "15 minutes", "15 €"]:
        assert not synthesis.backed(bad, "", [p], [], "fr")
    p.body = "There were 17 returns out of 320 boxes."
    p.location = None
    step = Calculation(left="17", operation="percent", right="320")
    for answer in ["environ 5,3 %", "approximately 5%", "5.31%"]:
        assert synthesis.backed(answer, "", [p], [step], "fr")
    for answer in [
        "5,3 %",
        "5 %",
        "about 6 %",
        "about 5 kg",
        "5,32 %",
        "about 4% or 5%",
    ]:
        assert not synthesis.backed(answer, "", [p], [step], "fr")
    assert not synthesis.backed("about 5%", "", [p], [], "en")
    assert not synthesis.backed(
        "about 5%", "What is the exact rate?", [p], [step], "en"
    )


def test_rate_and_duration_must_be_related_by_an_explicit_unit() -> None:
    from service.calculations import Calculation, compute

    step = Calculation.model_validate(
        {"operation": "rate", "left": "300", "right": "4 heures"}
    )
    for given in ["300 scans par heure", "300 scans/hour", "300 per hour"]:
        result = compute(step, [(given, 1)], "4 hours", "fr")
        assert result and result.value == "1200"
    for other in [
        "300 par jour",
        "1 300 scans par heure",
        "300 par employé",
        "300 scans. Coût par heure",
        "300 € par heure",
    ]:
        assert not compute(step, [(other, 1)], "4 hours", "fr")
    assert not compute(step, [], "300 scans par heure pendant 4 heures", "fr")


def test_joint_review_uses_the_cited_structure_and_normalized_clock_only() -> None:
    from uuid import uuid4

    from service import synthesis
    from service.blocks import Cell
    from service.schemas import Passage

    p = Passage(
        id=uuid4(),
        document_id=uuid4(),
        version=1,
        title="Mutable",
        page=None,
        section="Collections",
        body="North · Arrival\n8 h 30",
        location=Cell(address="B2", label="North", heading="Arrival", value="8 h 30"),
    )
    q = "Could you confirm the schedule for arrival tomorrow at the northern collection point?"

    def complete(instruction: str, prompt: str) -> str:
        assert "Mutable" not in prompt
        data = json.loads(prompt)
        if instruction == synthesis.VERIFY:
            assert data["evidence"] == [p.body]
            assert data["context"][0]["section"] == "Collections"
            assert data["context"][0]["cell"]["value"] == "8 h 30"
            assert data["context"][0]["document"] == 1
            return '{"valid":true}'
        return '{"answer":"Arrival at 8h30.","sources":[1]}'

    assert assistant.compose(q, "en", [p], {}, [], complete) == (
        "Arrival at 8h30. [1]",
        [p.id],
    )
    assert not synthesis.select(
        synthesis.Draft(answer="See H30.", sources=[1]), [p], {}
    )
    assert not synthesis.backed("Arrival at 8h45.", q, [p], [], "en")


def test_joint_retry_after_rejected_partial_draft_is_fresh_and_checked() -> None:
    from uuid import uuid4

    from service import synthesis
    from service.schemas import Passage

    q = "When will the depot open for deliveries and where must the visiting driver present their ticket?"
    parts = [
        Passage(
            id=uuid4(),
            document_id=uuid4(),
            version=1,
            title="Schedule",
            page=None,
            section=None,
            body=text,
        )
        for text in [
            "The depot opens at 06:30.",
            "Visiting drivers present their ticket at reception.",
        ]
    ]
    answers = [
        '{"answer":"The depot opens at 06:30 but drivers use the canteen.","sources":[1]}',
        '{"valid":false}',
        '{"answer":"It opens at 06:30. Present the ticket at reception.","sources":[1,2]}',
        '{"valid":true}',
    ]

    def ask(valid: bool) -> tuple[str, list[object]]:
        calls = []

        def complete(instruction: str, prompt: str) -> str:
            calls.append(instruction)
            if len(calls) > 2:
                assert "canteen" not in prompt
            if len(calls) == 4:
                assert json.loads(prompt)["evidence"] == [p.body for p in parts]
                return json.dumps({"valid": valid})
            return answers[len(calls) - 1]

        answer, cited = assistant.compose(q, "en", parts, {}, [], complete)
        assert len(calls) == 4 and calls[1] == calls[3] == synthesis.VERIFY
        return answer, list(cited)

    assert ask(True) == (
        "It opens at 06:30. Present the ticket at reception. [1] [2]",
        [p.id for p in parts],
    )
    assert ask(False) == (assistant.ABSTAIN["en"], [])


def test_time_conversions_and_count_operands_are_anchored() -> None:
    from service.calculations import Calculation, compute

    def checked(
        left: str, right: str, op: str, facts: list[str], question: str = ""
    ) -> str:
        step = Calculation.model_validate(
            {"left": left, "right": right, "operation": op}
        )
        result = compute(
            step, [(t, i + 1) for i, t in enumerate(facts)], question, "fr"
        )
        return result.value if result else ""

    assert checked("3 ans", "months", "convert", ["Contrat de 3 ans"]) == "36 mois"
    assert checked("1 h", "minutes", "convert", ["Une heure de route"]) == "60 minutes"
    assert checked("2 mois", "days", "convert", ["2 mois"]) == ""
    assert checked("5", "months", "convert", ["5 tickets"]) == ""
    assert checked("2 ans", "months", "convert", [], "2 ans") == ""
    assert (
        checked(
            "13 h", "11 h 45", "subtract", ["Arrivée à 11 h 45 pour un service à 13 h."]
        )
        == "75 minutes"
    )
    assert (
        checked("13 h", "11 h 45", "subtract", ["Durée de 13 h. Départ à 11 h 45."])
        == ""
    )
    assert checked("6", "6", "add", ["A received 6.", "B received 6."]) == "12"
    assert checked("6", "6", "add", ["A received 6."]) == ""
    assert (
        checked(
            "200 scans", "4 heures", "rate", ["200 scans par heure durant 4 heures."]
        )
        == "800"
    )
    assert (
        checked(
            "200 accès", "4 heures", "rate", ["200 scans par heure durant 4 heures."]
        )
        == ""
    )
    assert (
        checked("200 kg", "4 heures", "rate", ["200 kg par heure durant 4 heures."])
        == ""
    )
    assert (
        checked(
            "15 %",
            "80 commandes",
            "multiply",
            ["Le taux est de 15 %."],
            "Pour 80 commandes",
        )
        == "12"
    )
    assert (
        checked(
            "15 %",
            "80 colis",
            "multiply",
            ["Le taux est de 15 %."],
            "Pour 80 commandes",
        )
        == ""
    )


def test_cited_table_axis_resolves_its_own_units_and_identifiers() -> None:
    from uuid import uuid4

    from service import synthesis
    from service.blocks import Cell
    from service.schemas import Passage

    p = Passage(
        id=uuid4(),
        document_id=uuid4(),
        version=1,
        title="Records",
        page=None,
        section=None,
        body="7 · Time (s) · Week 3\n5.8",
        location=Cell(
            address="C5", table="7", label="Time (s)", heading="Week 3", value="5.8"
        ),
    )
    assert synthesis.backed("5.8 seconds", "", [p], [], "en")
    assert synthesis.cell_data(p)["measured_value"] == "5.8 s"
    assert synthesis.backed(
        "In table 7, it is 5.8 seconds.", "Which table lists the time?", [p], [], "en"
    )
    for value in ["7", "in table 5", "3 seconds", "5.8 kg", "5.8", "7 seconds"]:
        assert not synthesis.backed(value, "Which table lists the time?", [p], [], "en")
    p.body = "7 · Time (s) · Cost (€)\n5.8"
    assert isinstance(p.location, Cell)
    p.location = p.location.model_copy(update={"heading": "Cost (€)"})
    assert "measured_value" not in synthesis.cell_data(p)
    for value in ["5.8 seconds", "5.8 €"]:
        assert not synthesis.backed(value, "", [p], [], "en")


def test_rate_never_borrows_a_noun_or_crosses_rows() -> None:
    from service.calculations import Calculation, compute

    step = Calculation(left="300 scans", operation="rate", right="4 heures")
    for value in [
        "300 scans. 300 paquets par heure",
        "300 scans\npar heure",
    ]:
        assert not compute(step, [(value, 1)], "4 hours", "en")
    compact = Calculation(left="3", operation="rate", right="4 days")
    result = compute(compact, [("3 / jour", 1)], "4 days", "en")
    assert result and result.value == "12"


def test_elapsed_days_require_real_bound_dates_and_an_unambiguous_interval() -> None:
    from service.calculations import Calculation, compute

    def gap(end: str, start: str, source: str, question: str = "") -> str:
        step = Calculation.model_validate(
            {"left": end, "operation": "elapsed", "right": start}
        )
        result = compute(step, [(source, 1)], question, "fr")
        return result.value if result else ""

    assert gap("15 mars", "4 mars", "Du 4 mars au 15 mars.") == "11 jours"
    assert (
        gap("15 mars", "4 mars 2024", "Le 4 mars 2024, reprise le 15 mars.")
        == "11 jours"
    )
    assert (
        gap("1 March 2024", "28 February 2024", "28 February 2024", "1 March 2024")
        == "2 jours"
    )
    assert gap("1 mars", "28 février", "Du 28 février au 1 mars.") == ""
    assert gap("1 mars", "31 février", "Du 31 février au 1 mars.") == ""
    assert gap("1 mars", "4 mars", "Du 4 mars au 11 mars.") == ""
    assert gap("1 mars", "31 décembre", "31 décembre et 1 mars") == ""
    assert gap("5 mars", "4 mars", "Du 4 mars 2021 au 5 mars 2022.") == ""
    assert gap("5 mars", "4 mars", "Un virement.", "Du 4 mars au 5 mars.") == ""


def test_percentage_points_are_a_difference_of_rates() -> None:
    from uuid import uuid4

    from service import synthesis
    from service.calculations import Calculation
    from service.schemas import Passage

    p = Passage(
        id=uuid4(),
        document_id=uuid4(),
        title="Target",
        version=1,
        page=None,
        section=None,
        body="Goal 23 %, actual 35 %.",
    )
    step = Calculation(left="35 %", operation="subtract", right="23 %")
    assert synthesis.backed("12 points de pourcentage.", "", [p], [step], "fr")
    assert synthesis.backed("12 percentage points.", "", [p], [step], "en")
    assert not synthesis.backed("12 percentage points.", "", [p], [], "en")
    assert not synthesis.backed("12.", "", [p], [step], "en")
    assert not synthesis.backed("13 points de pourcentage.", "", [p], [step], "fr")


def test_duration_ratios_convert_only_fixed_units() -> None:
    from service.calculations import Calculation, compute

    divide = Calculation(operation="divide", left="1 minute", right="2.5 seconds")
    ratio = compute(divide, [("2,5 s", 1)], "une minute", "fr")
    assert ratio and ratio.value == "24"
    assert not compute(divide, [("2,5", 1)], "une minute", "fr")
    ambiguous = Calculation(operation="divide", left="1 month", right="2 days")
    assert not compute(ambiguous, [("2 days", 1)], "1 month", "en")


@pytest.mark.parametrize(
    ("language", "draft", "expected"),
    [
        (
            "en",
            "Target < 35 minutes. Capacity >= 12.",
            "Target less than 35 minutes. Capacity at least 12.",
        ),
        (
            "fr",
            "Objectif < 35 minutes. Capacité >= 12.",
            "Objectif moins de 35 minutes. Capacité au moins 12.",
        ),
        ("fr", "<script>35 minutes</script>", ""),
        ("en", "< 35 minutes >", ""),
        ("en", "< 35 minutes https://example.com", ""),
        ("en", "< 38 minutes", ""),
    ],
)
def test_comparisons_exclude_markup_before_review(
    language: str, draft: str, expected: str
) -> None:
    from uuid import uuid4

    from service import synthesis
    from service.schemas import Passage

    p = Passage(
        id=uuid4(),
        document_id=uuid4(),
        title="Policy",
        version=1,
        page=None,
        section=None,
        body="Goal < 35 minutes. Capacity >= 12.",
    )
    q = "What is the exact delivery time target and what is the minimum required capacity at the depot?"
    reviews = []

    def complete(instruction: str, prompt: str) -> str:
        if instruction == synthesis.VERIFY:
            reviews.append(json.loads(prompt)["answer"])
            return '{"valid":true}'
        return json.dumps({"answer": draft, "sources": [1]})

    reply, citations = assistant.compose(q, language, [p], {}, [], complete)
    if expected:
        assert reviews == [expected]
        assert reply == expected + " [1]" and citations == [p.id]
    else:
        assert reply == assistant.ABSTAIN[language] and not citations
        assert not any("<" in t or ">" in t or "http" in t for t in reviews)


def test_exact_hour_requires_a_clock_time() -> None:
    from uuid import uuid4

    from service import synthesis
    from service.calculations import Calculation
    from service.schemas import Passage

    p = Passage(
        id=uuid4(),
        document_id=uuid4(),
        title="Tour",
        version=1,
        page=None,
        section=None,
        body="Retour à 14 h. Départ à 13 h 10.",
    )
    step = Calculation(operation="subtract", left="14:00", right="13:10")
    assert synthesis.backed("Retour à 14 h 00 après 50 minutes.", "", [p], [step], "fr")
    p.body = "Durée de 14 h. Départ à 13 h 10."
    assert not synthesis.backed(
        "Retour à 14 h 00 après 50 minutes.", "", [p], [step], "fr"
    )
    p.body = "Retour à 14 h 30. Départ à 13 h 10."
    assert not synthesis.backed(
        "Retour à 14 h 00 après 50 minutes.", "", [p], [step], "fr"
    )


def test_compound_no_result_only_gets_one_fresh_lookup_then_independent_review() -> (
    None
):
    from uuid import uuid4

    from service import synthesis
    from service.schemas import Passage

    q = "What is the exact door code for the north entrance and which desk must drivers report to on arrival?"
    docs = [
        Passage(
            id=uuid4(),
            document_id=uuid4(),
            title="Depot",
            version=1,
            page=None,
            section=None,
            body=body,
        )
        for body in ["North entrance code 856.", "Drivers report to reception."]
    ]
    history = []

    def complete(instruction: str, prompt: str) -> str:
        history.append(instruction)
        if len(history) == 1:
            return '{"answer":"","sources":[]}'
        if len(history) == 2:
            return '{"answer":"Code 856. Report to reception.","sources":[1,2]}'
        assert instruction == synthesis.VERIFY and json.loads(prompt)["evidence"] == [
            p.body for p in docs
        ]
        return '{"valid":false}'

    assert assistant.compose(q, "en", docs, {}, [], complete) == (
        assistant.ABSTAIN["en"],
        [],
    )
    assert len(history) == 3
    history.clear()
    assert assistant.compose(q, "en", docs[:1], {}, [], complete) == (
        assistant.ABSTAIN["en"],
        [],
    )
    assert len(history) == 1


def test_strict_count_limits_are_not_taken_from_other_quantities() -> None:
    from service.calculations import Calculation, compute

    step = Calculation.model_validate(
        {"operation": "reduce_below", "left": "24", "right": "20"}
    )
    result = compute(step, [("Goal < 20 tickets.", 1)], "24 tickets", "en")
    assert result and result.value == "5"
    for fact in [
        "Goal ≤ 20 tickets.",
        "Goal < 20 kg.",
        "Goal < 120 tickets.",
        "Goal < 3. Received 20.",
    ]:
        assert not compute(step, [(fact, 1)], "24 tickets", "en")
    assert not compute(step, [], "24 tickets, goal < 20", "en")


def test_cited_row_coordinates_are_context_only_for_the_exact_record() -> None:
    from uuid import uuid4

    from service import synthesis
    from service.blocks import Cell
    from service.calculations import Calculation
    from service.schemas import Passage

    p = Passage(
        id=uuid4(),
        document_id=uuid4(),
        version=1,
        title="Summary",
        page=None,
        section=None,
        body="OPS-41 · 1 · Week 17 · Parcels\n23",
        location=Cell(
            address="B3", label="Week 17", heading="Parcels", table="1", value="23"
        ),
    )
    refs = {p.id: ["ops-41"]}
    q = "According to OPS-41, what parcel count is recorded in Week 17?"
    assert synthesis.covers_references("OPS-41, Week 17 has 23 parcels.", [p], refs)
    for wrong in [
        "OPS-41 has 17 parcels.",
        "OPS-41, Week 12 has 23 parcels.",
        "OPS-41, Week 17 kg.",
    ]:
        assert not synthesis.covers_references(wrong, [p], refs)
    step = Calculation(operation="add", left="17", right="23")
    assert not synthesis.backed("40 parcels", "What total?", [p], [step], "en")
    assert not synthesis.backed("17 parcels", "Which week?", [p], [], "en")
    assert synthesis.backed("Week 17 has 23 parcels.", "Which week?", [p], [], "en")
    assert synthesis.backed("23 parcels.", q, [p], [], "en")


def test_whole_hour_short_answer_requires_a_cited_clock() -> None:
    from uuid import uuid4

    from service import synthesis
    from service.schemas import Passage

    p = Passage(
        id=uuid4(),
        document_id=uuid4(),
        title="Shift",
        version=1,
        page=None,
        section=None,
        body="Départ à 09 h 00.",
    )
    q = "À quelle heure part le premier transport ?"
    assert synthesis.backed("Départ à 9 h.", q, [p], [], "fr")
    assert synthesis.backed("Départ : 9 h.", q, [p], [], "fr")
    assert not synthesis.backed("Trajet de 9 h.", q, [p], [], "fr")
    assert not synthesis.backed("Départ : 9 h 30.", q, [p], [], "fr")
    assert not synthesis.backed("9 h.", "Quelle est la durée ?", [p], [], "fr")
    assert not synthesis.backed("Départ : 9 h de trajet.", q, [p], [], "fr")
    p.body = "Départ à 09 h 10."
    assert not synthesis.backed("Départ : 9 h.", q, [p], [], "fr")


def test_joint_prompt_limits_citations_without_truncating_the_answer() -> None:
    from uuid import uuid4

    from service import synthesis
    from service.errors import Problem
    from service.schemas import Passage

    passages = [
        Passage(
            id=uuid4(),
            document_id=uuid4(),
            title="Depot",
            version=1,
            page=None,
            section=None,
            body="Report to the north entrance.",
        )
        for _ in range(12)
    ]

    def complete(instruction: str, prompt: str) -> str:
        assert "at most 8" in instruction
        return json.dumps({"answer": "North entrance.", "sources": list(range(1, 13))})

    with pytest.raises(Problem) as failure:
        synthesis.resolve("{}", "Where?", passages, {}, "en", complete)
    assert failure.value.code == "provider_failed"


def shipment(decision: str, *, incomplete: bool = False) -> str:
    facts = [
        {"source": 2, "text": "Le coursier accepte au plus 12 kg."},
        {"source": 1, "text": "Le colis pèse 15 kg."},
    ]
    return json.dumps(
        {"decision": decision, "facts": facts[:1] if incomplete else facts}
    )


SHORTLIST = '{"sources":[1,2]}'
APPROVAL = '{"valid":true,"relation":"applicable","checks":[{"source":2,"correct":true},{"source":1,"correct":true}]}'
REJECTION = APPROVAL.replace('"valid":true', '"valid":false,"correction":"Non."')


@pytest.mark.parametrize(
    ("responses", "accepted"),
    [
        (['{"sources":[1,1]}'], False),
        (['{"sources":[1,3]}'], False),
        ([SHORTLIST, shipment("Oui.", incomplete=True)], False),
        (
            [SHORTLIST, shipment("Non."), APPROVAL.replace('"source":2', '"source":1')],
            False,
        ),
        ([SHORTLIST, shipment("Non."), '{"valid":true}'], False),
        (
            [
                SHORTLIST,
                shipment("Non."),
                APPROVAL.replace('"correct":true', '"correct":false', 1),
            ],
            False,
        ),
        ([SHORTLIST, shipment("Oui, le colis pèse 17 kg."), APPROVAL], False),
        (
            [
                SHORTLIST,
                shipment("Oui."),
                REJECTION.replace('"source":2', '"source":1'),
            ],
            False,
        ),
        (
            [SHORTLIST, shipment("Oui."), REJECTION, APPROVAL],
            True,
        ),
        (
            [
                SHORTLIST,
                shipment("Oui."),
                REJECTION,
                '{"valid":false}',
            ],
            False,
        ),
    ],
)
def test_joint_review_checks_selection_quantities_and_corrections(
    responses: list[str], accepted: bool
) -> None:
    from uuid import uuid4

    from service.schemas import Passage

    question = (
        "Compte tenu du poids annoncé pour le colis de fournitures, "
        "peut-on confier sa livraison au coursier à vélo sans dépasser sa limite ?"
    )
    passages = [
        Passage(
            id=uuid4(),
            document_id=uuid4(),
            title="Private",
            version=1,
            page=None,
            section=None,
            body=text,
        )
        for text in [
            "Le colis pèse 15 kg.",
            "Le coursier à vélo accepte au plus 12 kg.",
        ]
    ]
    outputs = iter(responses)

    def complete(instruction: str, prompt: str) -> str:
        data = json.loads(prompt)
        if data.get("decision", "").startswith("Non"):
            assert [r["text"] for r in data["evidence"]] == [p.body for p in passages]
        return next(outputs)

    result = assistant.compose(question, "fr", passages, {}, [], complete)
    assert next(outputs, None) is None
    if accepted:
        assert result == (
            "Non. Le colis pèse 15 kg. [1] Le coursier accepte au plus 12 kg. [2]",
            [p.id for p in passages],
        )
    else:
        assert result == (assistant.ABSTAIN["fr"], [])


def test_decision_reselects_and_binds_both_sides_before_verification() -> None:
    from uuid import uuid4

    from service.schemas import Passage

    question = (
        "Given the minimum duration of the afternoon repair at the library, "
        "can we finish during the opening window of the main hall?"
    )
    texts = [
        "Repair duration is at least 50 minutes.",
        "The side hall opens for 90 minutes.",
        "The main hall opens for 40 minutes.",
    ]
    passages = [
        Passage(
            id=uuid4(),
            document_id=uuid4(),
            title="Private",
            version=1,
            page=None,
            section=None,
            body=text,
        )
        for text in texts
    ]
    calls: list[str] = []
    answer = "No. The repair needs more time than the main hall allows."

    def reply(instruction: str, prompt: str) -> str:
        data = json.loads(prompt)
        calls.append(instruction)
        assert "Private" not in prompt
        if len(calls) == 1:
            assert [p["text"] for p in data["passages"]] == texts
            return '{"sources":[3,1]}'
        assert "side hall" not in prompt
        if len(calls) == 2:
            assert [(p["source"], p["text"]) for p in data["evidence"]] == [
                (1, texts[2]),
                (2, texts[0]),
            ]
            return json.dumps(
                {
                    "decision": answer,
                    "facts": [
                        {"source": 2, "text": texts[0]},
                        {"source": 1, "text": texts[2]},
                    ],
                }
            )
        assert data["decision"] == answer
        assert [r["text"] for r in data["evidence"]] == [texts[2], texts[0]]
        return APPROVAL

    result = assistant.compose(question, "en", passages, {}, [], reply)
    assert result == (
        f"{answer} {texts[2]} [1] {texts[0]} [2]",
        [passages[2].id, passages[0].id],
    )
    assert len(calls) == 3


@pytest.mark.parametrize("revoke", [False, True])
def test_multisource_cell_and_text_recheck_before_drafting(
    operator: TestClient, monkeypatch: pytest.MonkeyPatch, revoke: bool
) -> None:
    from service import comparison, selection

    monkeypatch.setattr(embeddings, "remote", fixtures.vectors)
    monkeypatch.setattr(generation, "request_provider", fixtures.reply)
    owner, org = organization(operator)
    configured(owner, org, "fixture")
    author = add(owner, org)
    branch = create(owner, org, "branches", "Library")
    team = create(owner, org, "teams", "Books", branch)
    sibling = create(owner, org, "teams", "Music", branch)
    assign(owner, org, author, [team])
    books = publish(
        author,
        org,
        "Books",
        b"Destination,Weight (kg)\nNorth,15\nSouth,11",
        "csv",
        team_id=team,
    )
    rule = publish(
        author,
        org,
        "Limit",
        b"The bicycle courier accepts at most 12 kg.",
        team_id=team,
    )
    colleague = add(owner, org)
    assign(owner, org, colleague, [sibling])
    publish(
        colleague, org, "Limit", b"The bicycle courier accepts 90 kg.", team_id=sibling
    )
    drain()
    question = (
        "Given the weight of the book shipment to the North destination, "
        "can the bicycle courier deliver it without exceeding the weight limit?"
    )
    answer = "No. The shipment exceeds the courier limit."
    weight = "The shipment weighs 15 kg."
    limit_text = "The courier limit is 12 kg."

    def reply(*args: object, **kwargs: object) -> str:
        instruction, prompt = args[2], str(args[3])
        data = json.loads(prompt)
        assert "90 kg" not in prompt
        if instruction == selection.CHOOSE:
            items = data["passages"]
            row = next(p for p in items if p.get("cell", {}).get("value") == "15")
            limit = next(p for p in items if "12 kg" in p["text"])
            if revoke:
                assign(owner, org, author, [])
            return json.dumps({"sources": [row["source"], limit["source"]]})
        assert "South" not in prompt
        if str(instruction).startswith(comparison.AUDIT):
            assert data["evidence"][0]["cell"]["label"] == "North"
            assert data["evidence"][0]["cell"]["heading"] == "Weight (kg)"
            return APPROVAL
        assert data["evidence"][0]["cell"]["value"] == "15"
        return json.dumps(
            {
                "decision": answer,
                "facts": [
                    {"source": 1, "text": weight},
                    {"source": 2, "text": limit_text},
                ],
            }
        )

    with patch.object(generation, "complete", side_effect=reply) as sent:
        response = author.post(
            org + "/answers", json={"team_id": team, "question": question}
        )
    if revoke:
        assert response.status_code == 404 and sent.call_count == 1
        assert "courier" not in response.text
        return
    turn = response.raise_for_status().json()["turns"][0]
    assert turn["answer"] == f"{answer} {weight} [1] {limit_text} [2]"
    assert [
        author.get(org + "/citations/" + pid).json()["document_id"]
        for pid in turn["citations"]
    ] == [books, rule]


@pytest.mark.parametrize(
    ("operation", "expected"),
    [("subtract", "0 kg"), ("percent", "100 %"), ("divide", "1")],
)
def test_equal_measurements_require_independent_evidence(
    operation: str, expected: str
) -> None:
    from service import calculations

    step = calculations.Calculation.model_validate(
        {"left": "16 kg", "operation": operation, "right": "16 kg"}
    )
    left = ("The steel sample weighs 16 kg.", 1)
    right = ("The copper sample weighs 16 kg.", 2)
    result = calculations.render(step, [left, right], "", "en")
    assert result.endswith(expected + " [1] [2]")
    for records in (
        [left],
        [left, (right[0], 1)],
        [left, (left[0], 2)],
        [left, ("The copper sample measures 16 m.", 2)],
    ):
        assert not calculations.render(step, records, "Also 16 kg?", "en")
