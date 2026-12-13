"""Only bind-mounted in the disposable Compose project. No test switch in the product."""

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
        if re.search(r"taux|discount rate", prompt["question"], re.IGNORECASE):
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
