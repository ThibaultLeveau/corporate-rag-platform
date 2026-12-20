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
