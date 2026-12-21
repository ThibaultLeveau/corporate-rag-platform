"""Only bind-mounted in the disposable Compose project. No test switch in the product."""

import asyncio
import json
import re
from typing import Any

from service import embeddings, generation, ingestion
from service.errors import Problem
from service.main import app

__all__ = ["app"]


# One outage per deterministic browser project, isolated to the test worker.
OUTAGES = {
    f"Checkpoint {lang}-{device}"
    for lang in ("fr", "en")
    for device in ("mobile", "desktop")
} | {f"OPS-72{i}" for i in range(4)}


def vectors(model: str, inputs: list[str]) -> list[list[float]]:
    assert model == "fixture"
    marker = next(
        (name for name in OUTAGES if any(s.endswith(name) for s in inputs)), None
    )
    if marker:
        OUTAGES.remove(marker)
        raise Problem("embedding_missing", 503)
    concepts = (
        "p1|urgent|priority|critique",
        "escalade|escalation",
        "annuaire|directory|contacts",
        "vente|commercial|sales",
        "vacances|holiday",
        "contrat|contract",
        "orbit",
    )
    return [
        [float(bool(re.search(pattern, value.lower()))) for pattern in concepts]
        + [0.05]
        for value in inputs
    ]


async def research_response(
    system: str, prompt: dict[str, Any]
) -> dict[str, Any] | None:
    from service import research_plan as contract
    from service.evaluation_worker import AUTHOR, JUDGE, VALIDATE

    if system == VALIDATE:
        if prompt["task"] == "multi":
            return {"valid": True, "required_for_answer": [True, True]}
        if prompt["task"] == "reasoning":
            minutes = prompt["content"].split(",")[0]
            return {
                "valid": True,
                "calculations": [
                    {"left": minutes, "operation": "convert", "right": "seconds"}
                ],
            }
        return {"valid": True}
    if system == AUTHOR:
        english = prompt["language"] == "en"
        excerpt = next(iter(prompt["sources"][0]["excerpts"].values()))
        minutes = re.search(r"(\d+) minutes", excerpt)
        assert minutes
        query = {
            "direct": ("Quel est le délai P1 ?", "What is the P1 response time?"),
            "reasoning": (
                "Combien de secondes avons-nous pour prendre en charge un incident P1 ?",
                "How many seconds do we have to respond to a P1 incident?",
            ),
            "multi": (
                "Pour un incident P1, l’escalade peut-elle attendre la fin du délai de prise en charge ?",
                "Can escalation for a P1 incident wait until the response deadline?",
            ),
            "abstention": ("Quel est le nom du directeur ?", "Who is the director?"),
        }[prompt["task"]][int(english)]
        return {
            "question": query,
            "detail_query": "director" if english else "directeur",
            "evidence": [
                next(iter(source["excerpts"])) for source in prompt["sources"][:2]
            ],
            "content": ("Unknown" if english else "Information absente")
            if prompt["task"] == "abstention"
            else f"{minutes[0]}, {int(minutes[1]) * 60} "
            + ("seconds" if english else "secondes")
            if prompt["task"] == "reasoning"
            else (
                "Yes, both deadlines are 15 minutes."
                if english
                else "Oui, chaque délai est de 15 minutes."
            )
            if prompt["task"] == "multi"
            else minutes[0],
            "format": "One sentence" if english else "Une phrase",
        }
    if system == JUDGE:
        return {
            "correct": "15 minutes" in prompt["answer"]
            and "15 minutes" in prompt["criteria"]["content"],
            "format_ok": True,
            "feedback": "15 minutes",
        }
    question = prompt["question"]
    english = prompt.get("language") == "English"
    if system == contract.ROUTE:
        complex_request = re.search(
            r"compar|diagnos|recoup|cross.check|best practices|bonnes pratiques",
            question,
            re.IGNORECASE,
        )
        return {"mode": "deep_think" if complex_request else "fast"}
    if system == contract.PLAN:
        if question == "Which one?":
            return {"clarification": "Which policy do you mean?", "missions": []}
        missions: list[dict[str, Any]] = []
        for code in ["P1", "P2"] if "P2" in question else ["P1"]:
            missions.append(
                {
                    "question": (
                        "Response time for " if english else "Délai de réponse pour "
                    )
                    + code,
                    "priority": "essential",
                    "depends_on": [],
                    "sources": "Support",
                    "expected": "Minutes",
                    "query": code,
                }
            )
        if "dependent" in question:
            missions[-1]["depends_on"] = [1]
        return {"missions": missions, "assumption": None}
    if system == contract.EXTRACT:
        if "P2" in question and __name__ == "__main__":
            await asyncio.sleep(0.9)
        code = "P2" if "P2" in question else "P1"
        claims = []
        for source in prompt["passages"]:
            match = re.search(code + r"[^.\n]{0,40}?([0-9]+ minutes)", source["text"])
            if match:
                claims.append(
                    {
                        "source": source["source"],
                        "text": code
                        + (" response time is " if english else " · délai de ")
                        + match[1]
                        + ".",
                        "quote": match[0],
                    }
                )
        return {"claims": claims}
    if system == contract.CHECK:
        findings = prompt["findings"]
        supported = [f["number"] for f in findings if "invented" not in f["claim"]]
        covered = [f["action"] for f in findings if f["number"] in supported]
        conflicts = [
            [a["number"], b["number"]]
            for a in findings
            for b in findings
            if a["number"] < b["number"]
            and a["action"] == b["action"]
            and a["claim"] != b["claim"]
        ]
        refine = [
            {
                "action": m["action"],
                "query": "Escalation P2" if english else "Escalade P2",
            }
            for m in prompt["missions"]
            if m["action"] not in covered
        ]
        if "P2" in question and __name__ == "__main__":
            await asyncio.sleep(0.35)
        return {
            "supported": supported,
            "covered": covered,
            "conflicts": conflicts,
            "refine": refine,
        }
    return None


async def reply(
    dest: generation.Destination,
    key: str,
    payload: dict[str, Any] | None = None,
    *,
    limit_bytes: int = 65536,
) -> dict[str, Any]:
    if not payload:
        return {"data": [{"id": m} for m in dest.models]}
    if dest.protocol == "embeddings":
        return {
            "data": [
                {"index": i, "embedding": v}
                for i, v in enumerate(vectors("fixture", payload["input"]))
            ]
        }
    messages = payload["messages"]
    if dest.protocol == "messages" and "system" in payload:
        messages = [{"role": "system", "content": payload["system"]}, *messages]
    content = "OK"
    if len(messages) == 2:
        prompt = json.loads(messages[1]["content"])
        english = "in English" in messages[0]["content"]
        claims = []
        special = await research_response(messages[0]["content"], prompt)
        if special is not None:
            content = json.dumps(special)
        elif re.search(r"tarif|price", prompt["question"], re.IGNORECASE):
            # Select stored amounts only when the requested sheet year and
            # product label are in the same piece of evidence.
            years = set(re.findall(r"\b\d{4}\b", prompt["question"]))
            for source in prompt["passages"]:
                context, _, value = source["text"].partition("\n")
                if not years or not all(year in context for year in years):
                    continue
                labels = context.split(" · ")
                if len(labels) not in (3, 4) or any(
                    label.casefold() not in prompt["question"].casefold()
                    for label in labels[1:-1]
                ):
                    continue
                match = re.fullmatch(r"\d+(?:\.\d+)? €(?: (?:HT|TTC))?", value)
                if match:
                    prefix = "The price is " if english else "Le tarif est de "
                    claims.append(
                        {
                            "source": source["source"],
                            "text": prefix + value + ".",
                            "quote": value,
                        }
                    )
        elif re.search(r"taux|discount rate", prompt["question"], re.IGNORECASE):
            for source in prompt["passages"]:
                match = re.search(r"\d+ %", source["text"])
                if match:
                    prefix = "The P1 rate is " if english else "Le taux P1 est de "
                    claims.append(
                        {
                            "source": source["source"],
                            "text": prefix + match[0] + ".",
                            "quote": match[0],
                        }
                    )
        elif re.search(
            r"p1|urgent|délai|delay|priority", prompt["question"], re.IGNORECASE
        ):
            for source in prompt["passages"]:
                # Match an explicit regional qualifier in this passage or
                # its own heading, never in the neighboring procedure.
                evidence = " ".join(
                    [*source.get("section", []), source["text"]]
                ).casefold()
                if (
                    "france" in prompt["question"].casefold()
                    and "france" not in evidence
                ):
                    continue
                match = re.search(r"\d+ minutes", source["text"])
                if match:
                    prefix = (
                        "P1 response time is "
                        if english
                        else "Le délai de prise en charge d’un incident P1 est de "
                    )
                    claims.append(
                        {
                            "source": source["source"],
                            "text": prefix + match[0] + ".",
                            "quote": match[0],
                        }
                    )
        if special is None:
            content = json.dumps({"claims": claims})
    if dest.protocol == "messages":
        return {"content": [{"type": "text", "text": content}]}
    return {"choices": [{"message": {"content": content}}]}


if __name__ in ("fixtures", "__main__"):
    from unittest.mock import patch

    patch.object(embeddings, "remote", vectors).start()
    patch.object(generation, "request_provider", reply).start()
    if __name__ == "__main__":
        ingestion.run()
