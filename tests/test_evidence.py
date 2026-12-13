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
