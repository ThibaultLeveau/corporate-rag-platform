"""Print fingerprints of synthetic FR/EN MiniLM vectors on a pinned installation."""

import hashlib
import json
import resource
import sys

from service import embeddings, windows


def measure() -> None:
    model = embeddings.Space(None, embeddings.LOCAL)
    texts = [
        "P1",
        "Le tarif Pro est de 149 € HT.",
        "Check the incident response time.",
        "REF-DOC-2026-001, " * 29 + "Urgent P1 INC-0427",
        "Contrôle de la référence en fin de passage. " * 40 + "PAGE-1234",
    ]
    parts = [windows.split(model, text) for text in texts]
    assert len(parts[3]) > 1 and parts[3][-1].endswith("INC-0427")
    assert len(parts[4]) > 1 and parts[4][-1].endswith("PAGE-1234")
    groups = windows.encode(parts, lambda inputs: embeddings.embed(model.model, inputs))
    count = sum(map(len, groups))
    assert count == sum(map(len, parts))
    assert all(len(vector) == 384 for group in groups for vector in group)
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    print(
        json.dumps(
            {
                "windows": count,
                "parts_sha256": hashlib.sha256(json.dumps(parts).encode()).hexdigest(),
                "vectors_sha256": hashlib.sha256(
                    json.dumps(groups).encode()
                ).hexdigest(),
                "peak_bytes": peak if sys.platform == "darwin" else peak * 1024,
            }
        )
    )


if __name__ == "__main__":
    measure()
