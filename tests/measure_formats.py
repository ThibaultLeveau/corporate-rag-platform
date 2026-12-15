"""Compare every advertised format on a test stack, never a deployed account."""

import json
import os
import time
from collections import defaultdict
from dataclasses import dataclass
from unittest.mock import patch
from uuid import UUID

import httpx2
from sqlalchemy.orm import Session

from service import embeddings, identity, retrieval
from service import schemas as s
from service.capabilities import IngestionCapabilities
from service.db import engine
from service.diagnostics import Diagnostic, progress
from service.visibility import visibility
from tests import fixtures
from tests.format_cases import Case, matrix
from tests.recovery import sign_in
from tests.test_knowledge import file
from tests.test_reference_search import timing

# Keep the six competing publications identical for every query. Copies
# of the same procedure in other formats must not count as extra answers.
COMPETITORS = (
    "Incident P2 : intervention locale.",
    "Support commercial en Belgique.",
    "France : congés et absences.",
    "Catalogue produits, offres Entreprise.",
    "Company directory and contact details.",
    "Annual report for 2025.",
)
PROJECTS = ("fr-mobile", "en-mobile", "fr-desktop", "en-desktop")


@dataclass(frozen=True)
class Sample:
    family: str
    extension: str
    duration: float
    peak: int
    lexical: list[int]
    hybrid: list[int]
    latency: list[float]


def submit(
    client: httpx2.Client,
    org: str,
    team: UUID,
    title: str,
    raw: bytes,
    fmt: str = "txt",
) -> UUID:
    response = client.post(
        org + "/documents",
        json={"title": title, "team_id": str(team), **file(raw, fmt)},
    ).raise_for_status()
    doc = s.Document.model_validate(response.json())
    assert response.status_code == 202 and doc.latest.number == 1
    return doc.id


def completed(
    client: httpx2.Client, org: str, doc: UUID, deadline: float
) -> Diagnostic:
    url = f"{org}/documents/{doc}/versions/1/diagnostic"
    while time.monotonic() < deadline:
        info = Diagnostic.model_validate(client.get(url).raise_for_status().json())
        assert info.state not in ("failed", "review"), (
            info.format,
            info.state,
            info.error,
        )
        if info.state == "ready":
            assert info.published == 1 and info.document_id == doc and info.number == 1
            assert info.quality and info.quality.passages and info.quality.characters
            assert not info.excluded_pages
            return info
        time.sleep(0.25)
    raise TimeoutError("Test document not published")


def verify_citation(
    client: httpx2.Client,
    peer: httpx2.Client,
    org: str,
    doc: UUID,
    case: Case,
    info: Diagnostic,
) -> s.Passage:
    assert info.format == case.extension and info.quality
    items: list[s.Passage] = []
    for offset in range(0, info.quality.passages, 20):
        rows = (
            client.get(
                f"{org}/documents/{doc}/passages",
                params={"offset": offset, "limit": 20},
            )
            .raise_for_status()
            .json()
        )
        items.extend(s.Passage.model_validate(row) for row in rows)
    assert len(items) == info.quality.passages
    assert all(
        row.document_id == doc
        and row.version == 1
        and row.body.strip()
        and "MASKED" not in row.body
        for row in items
    )
    proofs = [p for p in items if case.supports(p)]
    assert len(proofs) == 1, (case.extension, len(proofs))
    proof = proofs[0]
    assert proof.origin and proof.origin.end > proof.origin.start
    path = f"{org}/citations/{proof.id}"
    assert s.Passage.model_validate(client.get(path).raise_for_status().json()) == proof
    assert peer.get(path).status_code == 404
    original = f"{org}/documents/{doc}/versions/1/file?original=true"
    assert client.get(original).raise_for_status().content == case.content
    assert peer.get(original).status_code == 404
    return proof


def rank(
    client: httpx2.Client,
    org: str,
    query: s.Search,
    proof: s.Passage,
    hybrid: bool,
    allowed: set[UUID],
) -> int:
    with Session(engine) as db:
        user = identity.identify(db, client.cookies["corporate"])
        rights = visibility(db, UUID(org.split("/")[-1]), user)
        matches = retrieval.search(db, rights, query, hybrid=hybrid)
        assert all(m.document_id in allowed and m.version == 1 for m in matches)
        for i, match in enumerate(matches, 1):
            if match.id == proof.id:
                assert match == proof
                return i
        return 0


def exercise(
    client: httpx2.Client,
    org: str,
    case: Case,
    proof: s.Passage,
    others: list[UUID],
    allowed: set[UUID],
    info: Diagnostic,
) -> Sample:
    lexical = []
    hybrid = []
    samples = []
    selection = {proof.document_id, *others}
    for question in case.questions:
        # Check the whole readable set too. The more relevant source from
        # the sibling team is present, published and outside the filter.
        for mode in (False, True):
            rank(client, org, s.Search(question=question), proof, mode, allowed)
        query = s.Search(question=question, document_ids=list(selection))
        lexical.append(rank(client, org, query, proof, False, selection))
        hybrid.append(rank(client, org, query, proof, True, selection))
        # One HTTP search per document stays below 30 requests per minute
        # per person. The service comparisons below run in both languages.
        if len(hybrid) == 1:
            body = query.model_dump(mode="json", exclude_unset=True)
            response = client.post(org + "/search", json=body).raise_for_status()
            live = [s.Passage.model_validate(p) for p in response.json()]
            assert proof in live[:5], case.extension
            assert all(p.document_id in selection and p.version == 1 for p in live)
        for _ in range(3):
            start = time.perf_counter_ns()
            current = rank(client, org, query, proof, True, selection)
            samples.append((time.perf_counter_ns() - start) / 1e6)
            assert current == hybrid[-1]
    duration = progress(info.phase, info.timings_ms, info.quality).elapsed_ms
    assert duration and info.peak_rss_bytes
    print(
        "evidence",
        case.extension,
        duration,
        info.peak_rss_bytes,
        lexical,
        hybrid,
        flush=True,
    )
    return Sample(
        case.family,
        case.extension,
        duration,
        info.peak_rss_bytes,
        lexical,
        hybrid,
        samples,
    )


def evaluate(
    base_url: str, project: str, cases: list[Case], expected: set[str]
) -> list[Sample]:
    with (
        httpx2.Client(base_url=base_url, timeout=30, trust_env=False) as client,
        httpx2.Client(base_url=base_url, timeout=30, trust_env=False) as peer,
    ):
        org = sign_in(client, "lea", group="evidence.", project=project)
        assert sign_in(peer, "camille", group="evidence.", project=project) == org
        policy = IngestionCapabilities.model_validate(
            client.get(org + "/ingestion/capabilities").raise_for_status().json()
        )
        assert {
            ext
            for entry in policy.formats
            if entry.available
            for ext in entry.rule.extensions
        } == expected
        directory = s.Directory.model_validate(
            peer.get(org + "/directory").raise_for_status().json()
        )
        teams = {team.name: team.id for team in directory.teams}
        peer.put(
            org + "/capture", json={"languages": "fr+en", "threshold": 60}
        ).raise_for_status()
        forbidden = submit(
            peer,
            org,
            teams["Réseau"],
            "Support P1 France Pro tarif 2026",
            "France Support P1 P1 sous 400 minutes. Pro prix tarif France 2026 800 €. Incident delay. Atlas.".encode(),
        )
        others = [
            submit(client, org, teams["API"], f"Index {i}", content.encode())
            for i, content in enumerate(COMPETITORS)
        ]
        docs = [
            submit(
                client, org, teams["API"], f"Source {i}", case.content, case.extension
            )
            for i, case in enumerate(cases)
        ]
        allowed = set(docs + others)
        assert len(allowed) == len(docs) + len(others) and forbidden not in allowed
        deadline = time.monotonic() + 180
        completed(peer, org, forbidden, deadline)
        assert client.get(f"{org}/documents/{forbidden}").status_code == 404
        for other in others:
            completed(client, org, other, deadline)
        published = [completed(client, org, doc, deadline) for doc in docs]
        results = []
        for case, doc, info in zip(cases, docs, published, strict=True):
            proof = verify_citation(client, peer, org, doc, case, info)
            results.append(exercise(client, org, case, proof, others, allowed, info))
        for account in (client, peer):
            account.delete("session").raise_for_status()
        return results


def report(family: str, results: list[Sample]) -> None:
    lexical = [i for r in results for i in r.lexical]
    hybrid = [i for r in results for i in r.hybrid]
    print(
        json.dumps(
            {
                "family": family,
                "files": len(results),
                "peak": max(r.peak for r in results),
                "lexical5": sum(0 < i <= 5 for i in lexical),
                "hybrid5": sum(0 < i <= 5 for i in hybrid),
                "hybrid1": hybrid.count(1),
                "work": timing([r.duration for r in results]),
                "search": timing([t for r in results for t in r.latency]),
            }
        ),
        flush=True,
    )


def measure() -> None:
    base = os.environ["BASE_URL"]
    assert os.environ["DB_HOST"] == "127.0.0.1" and (base, os.environ["DB_PORT"]) in {
        ("http://127.0.0.1:18521", "55484"),
        ("http://127.0.0.1:18417", "55483"),
    }
    actual = os.environ["EMBEDDING_MODEL"]
    assert actual in ("fixture", embeddings.LOCAL)
    formats = matrix()
    groups: dict[str, list[Sample]] = defaultdict(list)
    results = []
    for i, project in enumerate(PROJECTS):
        results.extend(
            evaluate(
                base + "/api/v1/",
                project,
                formats[i :: len(PROJECTS)],
                {f.extension for f in formats},
            )
        )
    for row in results:
        groups[row.family].append(row)
    for family, rows in sorted(groups.items()):
        report(family, rows)
    report("all", results)
    assert len(results) == len(formats)
    for row in results:
        assert all(0 < i <= 5 for i in row.lexical + row.hybrid), row.extension


if __name__ == "__main__":
    with patch.object(embeddings, "remote", fixtures.vectors):
        measure()
