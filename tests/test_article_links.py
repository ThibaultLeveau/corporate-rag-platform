"""An internal reference is a navigation aid, never delegated access or evidence."""

from unittest.mock import patch
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from service import edition, embeddings, generation
from tests import fixtures
from tests.test_access import add, create, organization, profile
from tests.test_articles import start, submit
from tests.test_knowledge import assign, configured, drain, file, publish
from tests.test_maintenance import elapse


@pytest.fixture(autouse=True)
def deterministic(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(embeddings, "remote", fixtures.vectors)
    monkeypatch.setattr(generation, "request_provider", fixtures.reply)


@pytest.mark.parametrize("language", ["fr", "en"])
def test_link_neither_names_nor_indexes_its_target(
    operator: TestClient, language: str
) -> None:
    owner, org = organization(operator)
    outside, second = organization(operator, "Orion")
    configured(owner, org, "atlas")
    author = add(owner, org)
    reader = add(owner, org)
    team = create(
        owner, org, "teams", "API", create(owner, org, "branches", "Platform")
    )
    assign(owner, org, author, [team], common=True)
    target = publish(
        author, org, "Nebula", b"INTERNAL-3340. Incident P1 90 minutes.", team_id=team
    )
    doc = org + "/documents/" + target
    link = doc + "/article-link"
    assert author.get(link).status_code == 404
    drain()
    reference = author.get(link).raise_for_status().json()
    assert reference == author.get(link).json()
    assert reference["reference"] != target
    fragment = reference["markdown"]
    assert fragment == "[↗](internal/" + reference["reference"] + ")"
    assert owner.get(link).status_code == 404
    assert outside.get(link.replace(org, second)).status_code == 404
    resolve = org + "/article-links/" + reference["reference"]
    missing = org + "/article-links/" + str(uuid4())
    unknown = author.get(missing)
    assert unknown.status_code == 404
    for actor, route in (
        (owner, resolve),
        (reader, resolve),
        (outside, resolve.replace(org, second)),
        (author, org + "/article-links/" + target),
    ):
        blocked = actor.get(route)
        assert blocked.status_code == 404 and blocked.json() == unknown.json()
    assert author.get(resolve).headers["cache-control"] == "private, no-store"
    assert author.get(resolve).json()["items"][0]["body"].startswith("INTERNAL-3340")
    assert author.get(resolve + "?limit=0").status_code == 422
    assert author.get(resolve + "?offset=1").json() == {"items": [], "total": 1}

    draft = start(author, org)
    heading = "Astreinte" if language == "fr" else "On-call"
    query = (
        "Quel délai pour un incident P1 ?"
        if language == "fr"
        else "What is the P1 response time?"
    )
    content = f"## {heading} {fragment}\n\nIncident P1. 15 minutes. {fragment}\n\n| Ref | Id |\n| --- | --- |\n| Atlas {fragment} | OPS-74 |"
    with patch.object(embeddings, "embed", wraps=embeddings.embed) as embed:
        article = submit(author, draft, content)
        drain()
        sent = str(embed.call_args_list)
    path = org + "/documents/" + article
    text = reader.get(path + "/versions/1/article").raise_for_status().json()
    assert text["markdown"] == content
    assert reader.get(path + "/versions/1/file").content.decode() == content
    for word in ("INTERNAL-3340", "Nebula", "90 minutes", target):
        assert word not in str(text)
    passages = reader.get(path + "/passages").raise_for_status().json()
    assert len(passages) >= 2
    assert "15 minutes" in sent and passages[0]["section"] == heading
    request = {"question": query}
    hits = reader.post(org + "/search", json=request).raise_for_status().json()
    assert any(
        h["document_id"] == article and "15 minutes" in h["body"] for h in hits[:5]
    )
    with patch.object(generation, "complete", wraps=generation.complete) as outbound:
        turn = (
            reader.post(org + "/answers", json=request)
            .raise_for_status()
            .json()["turns"][0]
        )
    assert "15 minutes" in turn["answer"]
    assert (
        reader.get(org + "/citations/" + turn["citations"][0]).json()["document_id"]
        == article
    )
    for word in (
        "INTERNAL-3340",
        "Nebula",
        "90 minutes",
        target,
        reference["reference"],
        "internal/",
        "↗",
    ):
        assert word not in sent + str(hits) + str(outbound.call_args.args[-1]) + str(
            turn
        ) + str(passages)
    print("Internal link", language, "Recall@5 1, hidden targets 0")

    # The same reference can be opened only after the reader gains separate rights.
    owner.put(
        org + "/members/" + profile(reader)["id"],
        json={"role": "member", "active": True, "teams": [team], "grants": {}},
    ).raise_for_status()
    assert reader.get(link).status_code == 403
    assert reader.get(resolve).json()["items"][0]["title"] == "Nebula"
    author.post(
        doc + "/versions", json=file(b"INTERNAL-3341. Incident P1 60 minutes.")
    ).raise_for_status()
    assert reader.get(resolve).json()["items"][0]["version"] == 1
    drain()
    item = reader.get(resolve).json()["items"][0]
    assert item["version"] == 2 and "60 minutes" in item["body"]
    assign(owner, org, reader, [])
    assert reader.get(resolve).status_code == 404
    assert reader.get(path + "/versions/1/article").json() == text
    archive = {"document_ids": [target], "archived": True}
    author.put(org + "/library/archive", json=archive).raise_for_status()
    assert author.get(resolve).status_code == author.get(link).status_code == 404
    author.put(
        org + "/library/archive", json={**archive, "archived": False}
    ).raise_for_status()
    assert author.get(resolve).is_success
    elapse(target)
    assert author.get(resolve).status_code == author.get(link).status_code == 404


def test_links_survive_portable_export_and_target_deletion(
    operator: TestClient,
) -> None:
    owner, org = organization(operator)
    source = submit(owner, start(owner, org), "Incident P1. 15 minutes.")
    drain()
    path = org + "/documents/" + source
    ref = owner.get(path + "/article-link").raise_for_status().json()
    resolve = org + "/article-links/" + ref["reference"]
    assert owner.get(resolve).json()["items"][0]["article"]
    content = "Check " + ref["markdown"] + " then [portal](https://example.org)"
    portable = edition.portable(content.encode())
    assert portable.source == content
    target = submit(owner, start(owner, org), content)
    drain()
    owner.delete(path).raise_for_status()
    assert owner.get(resolve).status_code == 404
    assert (
        owner.get(org + "/documents/" + target + "/versions/1/article").json()[
            "markdown"
        ]
        == content
    )


@pytest.mark.parametrize(
    "source",
    [
        "[Nebula](internal/00000000-0000-0000-0000-000000000001)",
        '[↗](internal/00000000-0000-0000-0000-000000000001 "Nebula")',
        "[↗](internal/00000000-0000-0000-0000-000000000001?debug)",
        "[↗](internal/../documents)",
        "[↗](//example.org/documents)",
    ],
)
def test_internal_links_reject_custom_labels_and_urls(source: str) -> None:
    with pytest.raises(ValueError, match="unsafe_article"):
        list(edition.chunks(("Atlas " + source).encode()))
