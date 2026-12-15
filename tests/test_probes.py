"""A saved passage is checked only in the author's live scope."""

from pathlib import Path
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from service import embeddings, generation, index_changes, probes, windows
from service.db import engine
from service.errors import Problem
from tests import fixtures
from tests.test_access import add, create, organization
from tests.test_articles import start, submit
from tests.test_folders import folder
from tests.test_knowledge import assign, configured, drain, file, publish


@pytest.fixture(autouse=True)
def deterministic(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(embeddings, "remote", fixtures.vectors)
    monkeypatch.setattr(generation, "request_provider", fixtures.reply)


def test_identifier_is_one_token(operator: TestClient) -> None:
    owner, org = organization(operator)
    distractors = "\n".join(
        f"# Other {n}\nREF 7421 REF 7421 REF 7421 REF-74210 REF-7421-BIS : 99 minutes."
        for n in range(40)
    )
    competitor = publish(
        owner, org, "Competing publication", distractors.encode(), "md"
    )
    chosen = publish(owner, org, "Service levels", b"Escalade REF-7421 : 15 minutes.")
    drain()
    query = {"question": "ref-7421?"}
    initial = owner.post(org + "/search", json=query)
    assert initial.is_success
    general = initial.json()
    recall = float(any(item["document_id"] == chosen for item in general[:5]))
    print("Technical identifier Recall@5", recall)
    assert general[0]["document_id"] == chosen
    assert len({item["id"] for item in general}) == len(general)
    restricted = owner.post(
        org + "/search", json={**query, "document_ids": [competitor]}
    )
    assert restricted.is_success
    assert {item["document_id"] for item in restricted.json()} == {competitor}


@pytest.mark.usefixtures("fixture_encoder")
def test_windowed_rebuild_preserves_citations_and_reuse(
    operator: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    owner, org = organization(operator)
    monkeypatch.setenv("EMBEDDING_WINDOW_BYTES", '{"fixture":256}')
    body = "REF-DOC-2026-001, " * 29 + "P1 : 15 minutes."
    space = embeddings.Space(None, "fixture")
    parts = windows.split(space, body)
    assert len(parts) == 3 and all(len(p.encode()) <= 256 for p in parts)
    assert all(p.startswith("REF-DOC-") for p in parts)
    assert parts[-1].endswith("P1 : 15 minutes.")
    doc = publish(owner, org, "Manual", body.encode())
    url = org + "/documents/" + doc
    with patch.object(embeddings, "remote", wraps=fixtures.vectors) as sent:
        drain()
        assert sent.call_args.args[-1] == parts
    question = {"question": "urgent"}
    hits = owner.post(org + "/search", json=question).json()
    assert len(hits) == 1 and hits[0]["body"] == body
    link = org + "/citations/" + hits[0]["id"]
    long_query = ".".join(["ventes"] * 170) + " urgent"
    with patch.object(embeddings, "remote", wraps=fixtures.vectors) as sent:
        long_hits = owner.post(org + "/search", json={"question": long_query}).json()
        assert sent.call_args.args[-1][-1].endswith(" urgent")
    assert len(long_hits) == 1 and long_hits[0]["id"] == hits[0]["id"]
    checks = org + "/search-checks"
    assert (
        owner.post(checks, json={**question, "passage_id": hits[0]["id"]}).status_code
        == 202
    )
    assert probes.process()
    assert owner.get(checks).json()["items"][0]["rank"] == 1
    change = {"provider": None, "model": None, "reindex": True}
    monkeypatch.setenv("EMBEDDING_WINDOW_BYTES", '{"fixture":512}')
    assert (
        owner.put(org + "/embeddings", json=change).json()["job"]["state"] == "pending"
    )
    assert index_changes.process()
    with engine.connect() as conn:
        assert (
            conn.scalar(
                text("SELECT count(*) FROM passage_parts WHERE passage_id=:id"),
                {"id": hits[0]["id"]},
            )
            == 2
        )
        assert (
            conn.scalar(
                text("SELECT count(*) FROM staged_vectors WHERE passage_id=:id"),
                {"id": hits[0]["id"]},
            )
            == 2
        )
    assert owner.get(link).json() == hits[0]
    assert index_changes.process()
    assert owner.get(link).json() == hits[0]
    with engine.connect() as conn:
        assert (
            conn.scalar(
                text("SELECT count(*) FROM passage_parts WHERE passage_id=:id"),
                {"id": hits[0]["id"]},
            )
            == 1
        )
    assert owner.get(checks).json()["items"][0]["state"] == "pending"
    assert probes.process()
    assert owner.get(checks).json()["items"][0]["state"] == "hit"
    with patch.object(embeddings, "remote", wraps=fixtures.vectors) as sent:
        assert owner.post(url + "/versions", json=file(body.encode())).is_success
        drain()
        sent.assert_not_called()
        assert owner.get(url).json()["latest"]["reused_count"] == 1
    monkeypatch.delenv("EMBEDDING_WINDOW_BYTES")
    with patch.object(embeddings, "remote", wraps=fixtures.vectors) as sent:
        assert owner.post(url + "/versions", json=file(body.encode())).is_success
        drain()
        assert sent.call_args.args[-1] == [body]
    assert owner.get(link).status_code == 404
    assert owner.delete(url).is_success
    assert owner.get(checks).json()["total"] == 0
    with engine.connect() as conn:
        assert not conn.scalar(
            text("SELECT 1 FROM passage_parts WHERE passage_id=:id"),
            {"id": hits[0]["id"]},
        )


def test_unicode_and_sentence_boundaries(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("EMBEDDING_WINDOW_BYTES", '{"fixture":256}')
    space = embeddings.Space(None, "fixture")
    first = "Équipe de nuit. " * 9
    parts = windows.split(space, first + "Délais " + "界" * 300 + " 終")
    assert parts[0] == first.rstrip()
    assert parts[-1].endswith("終") and all(len(p.encode()) <= 256 for p in parts)
    monkeypatch.setenv("EMBEDDING_WINDOW_BYTES", '{"fixture":0}')
    with pytest.raises(Problem, match="embedding_missing"):
        windows.split(space, "no fallback")


def test_checks_are_private_scoped_and_follow_publication(
    operator: TestClient, caplog: pytest.LogCaptureFixture
) -> None:
    owner, org = organization(operator)
    peer = add(owner, org)
    assign(owner, org, peer, [], common=True)
    reader = add(owner, org)
    foreign, other = organization(operator, "Outside")
    root = folder(owner, org, "Manuals")
    sub = folder(owner, org, "Reference", root)
    doc = publish(owner, org, "Policy", b"Incident P1 : 15 minutes.", folder_id=sub)
    neighbor = publish(owner, org, "Contact", b"Directory", folder_id=root)
    drain()
    url = org + "/documents/" + doc
    checks = org + "/search-checks"
    passage = owner.get(url + "/passages").json()[0]["id"]
    payload = {
        "question": "Private witness urgent",
        "passage_id": passage,
        "folder_id": root,
        "include_subfolders": True,
        "document_ids": [doc, neighbor],
    }
    invalid_scopes: list[dict[str, object]] = [
        {"include_subfolders": False},
        {"document_ids": [neighbor]},
    ]
    for invalid in invalid_scopes:
        assert owner.post(checks, json={**payload, **invalid}).status_code == 404
    assert foreign.post(other + "/search-checks", json=payload).status_code == 404
    assert reader.post(checks, json=payload).status_code == 403
    result = owner.post(checks, json=payload)
    assert result.status_code == 202 and result.json()["state"] == "pending"
    key = result.json()["id"]
    path = checks + "/" + key
    for client in (peer, reader):
        assert client.get(checks).json() == {"items": [], "total": 0}
        assert client.post(path + "/runs").status_code == 404
        assert client.delete(path).status_code == 404

    def saved() -> dict[str, object]:
        value = owner.get(checks, params={"document_id": doc}).json()
        assert value["total"] == 1
        assert value["items"][0]["document_ids"] == sorted([doc, neighbor])
        return dict(value["items"][0])

    caplog.set_level("INFO", logger="worker")
    with patch.object(generation, "complete") as generated:
        assert probes.process()
        generated.assert_not_called()
    assert saved()["rank"] == 1 and saved()["checked"]
    assert owner.get(checks, params={"offset": 1}).json() == {"items": [], "total": 1}
    assert owner.post(path + "/runs").status_code == 202
    late = probes.claim()
    assert late and not probes.claim()
    assert owner.post(
        url + "/versions", json=file(b"Updated P1 : 30 minutes.")
    ).is_success
    drain()
    assert saved()["state"] == "pending" and saved()["passage_id"] is None
    with patch.object(embeddings, "encode") as sent:
        with pytest.raises(Problem):
            probes.evaluate(late)
        assert probes.process()
        sent.assert_not_called()
    assert saved()["state"] == "changed" and saved()["rank"] is None
    assert owner.post(
        url + "/versions/1/restore", json={"expected_latest": 2}
    ).is_success
    drain()
    assert probes.process()
    assert saved()["version"] == 3 and saved()["state"] == "hit"
    assert saved()["passage_id"] != passage
    assert owner.get(org + "/citations/" + passage).status_code == 404
    assert owner.delete(org + "/documents/" + neighbor).is_success
    assert (
        owner.get(checks).json()["total"] == 0
        and owner.post(path + "/runs").status_code == 404
    )
    assert "Private witness" not in caplog.text and "15 minutes" not in caplog.text


@pytest.mark.parametrize(
    ("fmt", "first", "moved"),
    [
        ("txt", b"Incident P1 15 minutes.", b"\nIncident P1 15 minutes."),
        (
            "md",
            b"# Atlas\nIncident P1 15 minutes.",
            b"Intro\n# Atlas\nIncident P1 15 minutes.",
        ),
        (
            "txt",
            b"Intro\n\nIncident P1 15 minutes.",
            b"Incident P1 15 minutes.\n\nOther\n\nIncident P1 15 minutes.",
        ),
    ],
)
def test_moved_witness_requires_an_explicit_new_reference(
    operator: TestClient, fmt: str, first: bytes, moved: bytes
) -> None:
    owner, org = organization(operator)
    peer = add(owner, org)
    assign(owner, org, peer, [], common=True)
    doc = publish(owner, org, "Atlas", first, fmt)
    drain()
    url = org + "/documents/" + doc
    checks = org + "/search-checks"

    def passages() -> list[dict[str, object]]:
        return [
            row
            for row in owner.get(url + "/passages").raise_for_status().json()
            if "15 minutes" in row["body"]
        ]

    (original,) = passages()
    data = {"question": "Incident P1", "document_ids": [doc]}
    source = {"passage_id": original["id"], **data}
    key = owner.post(checks, json=source).raise_for_status().json()["id"]
    path = checks + "/" + key
    assert probes.process()
    first_result = owner.get(path).raise_for_status().json()
    assert first_result["rank"] == 1
    assert first_result["reference"] == {
        key: original[key] for key in ("section", "page", "location", "origin")
    }
    assert "body" not in first_result
    owner.post(url + "/versions", json=file(moved, fmt)).raise_for_status()
    drain()
    candidates = passages()
    page = url + "/passages"
    expected = owner.get(page).raise_for_status().json()
    assert expected and owner.get(page + "?limit=1").json() == expected[:1]
    assert (
        owner.get(page, params={"offset": 1, "limit": 1, "document_ids": doc}).json()
        == expected[1:2]
    )
    assert owner.get(page + "?limit=20").json() == expected
    for limit in [0, 21]:
        assert owner.get(page, params={"limit": limit}).status_code == 422
    assert (
        all(
            hit["body"] == original["body"]
            and (hit["position"], hit["location"])
            != (original["position"], original["location"])
            for hit in candidates
        )
        and candidates
    )
    # A worker on the previous release could already have stored a positive rank.
    with engine.begin() as conn:
        conn.execute(
            text(
                "UPDATE search_checks SET rank=1,state='hit',checked=now() WHERE id=:key"
            ),
            {"key": key},
        )
    for _ in range(2):
        result = owner.get(path).raise_for_status().json()
        assert result["version"] == 2 and result["state"] == "changed"
        assert result["rank"] is result["position"] is result["passage_id"] is None
        assert result["reference"] is None
        assert owner.get(checks).json()["items"] == [result]
        assert (
            peer.get(path).status_code == peer.post(path + "/runs").status_code == 404
        )
        assert owner.post(checks, json=source).status_code == 404
        owner.post(path + "/runs").raise_for_status()
        with patch.object(embeddings, "encode") as outbound:
            assert probes.process()
            outbound.assert_not_called()
    selected = candidates[-1]["id"]
    saved = owner.post(checks, json={**data, "passage_id": selected}).raise_for_status()
    assert saved.json()["id"] != key and probes.process()
    assert owner.get(path).json()["state"] == "changed"
    fresh = owner.get(checks + "/" + saved.json()["id"]).raise_for_status().json()
    assert fresh["state"] == "hit" and fresh["passage_id"] == selected
    assert fresh["reference"]["location"] == candidates[-1]["location"]
    assert owner.get(path).json()["reference"] is None


def test_recreated_article_block_is_not_the_saved_reference(
    operator: TestClient,
) -> None:
    owner, org = organization(operator)
    raw = "# Atlas\n\nIncident P1 15 minutes."
    doc = submit(owner, start(owner, org), raw)
    drain()
    url = org + "/documents/" + doc
    passage = owner.get(url + "/passages").raise_for_status().json()[-1]
    checks = org + "/search-checks"
    witness = (
        owner.post(
            checks, json={"question": "Incident P1", "passage_id": passage["id"]}
        )
        .raise_for_status()
        .json()
    )
    path = checks + "/" + witness["id"]
    assert probes.process()
    assert owner.get(path).json()["rank"] == 1
    # A section cites its heading. Delete it, save, then retype it verbatim.
    draft = (
        owner.post(url + "/draft", json={"expected_latest": 1})
        .raise_for_status()
        .json()
    )
    private = org + "/article-drafts/" + draft["id"]
    owner.put(
        private,
        json={"title": "Support", "markdown": "Incident P1 15 minutes.", "revision": 1},
    ).raise_for_status()
    assert submit(owner, private, raw, revision=2) == doc
    drain()
    current = owner.get(url + "/passages").raise_for_status().json()[-1]
    assert current["version"] == 2 and passage["version"] == 1
    for field in ("body", "position", "location", "section", "page"):
        assert current[field] == passage[field]
    assert (
        current["origin"]["article_block_id"] != passage["origin"]["article_block_id"]
    )
    assert probes.process()
    state = owner.get(path).raise_for_status().json()
    assert state["state"] == "changed" and state["rank"] is state["passage_id"] is None


def test_revoked_checks_never_submit_or_store_a_rank(operator: TestClient) -> None:
    owner, org = organization(operator)
    root = create(owner, org, "branches", "Services")
    team = create(owner, org, "teams", "Finance", root)
    other = create(owner, org, "teams", "Field", root)
    author = add(owner, org)
    assign(owner, org, author, [team])
    assign(owner, org, owner, [other], role="owner")
    doc = publish(author, org, "Operations", b"Incident P1 : 15 minutes.", team_id=team)
    hidden = publish(
        owner, org, "Hidden", b"SECRET P1 P1 P1 : 1 minute.", team_id=other
    )
    drain()
    passage = author.get(org + "/documents/" + doc + "/passages").json()[0]["id"]
    forbidden = owner.get(org + "/documents/" + hidden + "/passages").json()[0]["id"]
    checks = org + "/search-checks"
    payload = {"passage_id": passage, "question": "urgent", "team_id": team}
    assert (
        author.post(checks, json={**payload, "passage_id": forbidden}).status_code
        == 404
    )
    key = author.post(checks, json=payload).json()["id"]
    assign(owner, org, author, [])
    with patch.object(embeddings, "encode") as sent:
        assert probes.process()
        sent.assert_not_called()
    assert author.get(checks).json()["total"] == 0
    assign(owner, org, author, [team])
    path = checks + "/" + key
    assert author.post(path + "/runs").status_code == 202

    encode = embeddings.embed

    def revoke(model: str, texts: list[str]) -> embeddings.Vectors:
        assert texts == ["urgent"]
        assign(owner, org, author, [])
        return encode(model, texts)

    with patch.object(embeddings, "embed", side_effect=revoke) as mock:
        assert probes.process()
        mock.assert_called_once()
    assert not author.get(checks).json()["items"]
    with engine.connect() as conn:
        assert conn.scalar(
            text(
                "SELECT rank IS NULL AND state='failed' FROM search_checks WHERE id=:key"
            ),
            {"key": key},
        )
    assign(owner, org, author, [team])
    assert author.post(path + "/runs").is_success
    late = probes.claim()
    assert late and author.delete(path).is_success
    with patch.object(embeddings, "encode") as sent, pytest.raises(Problem):
        probes.evaluate(late)
    sent.assert_not_called()
    assert author.get(path).status_code == 404
    assert author.delete(path).status_code == 404


@pytest.mark.usefixtures("fixture_encoder")
def test_miss_retry_and_limits(
    operator: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    owner, org = organization(operator)
    doc = publish(owner, org, "Contact", b"Annuaire commercial")
    drain()
    source = owner.get(org + "/documents/" + doc + "/passages").json()[0]["id"]
    checks = org + "/search-checks"
    payload = {"passage_id": source, "question": "urgent"}
    monkeypatch.setattr(probes, "MAX_CHECKS", 1)
    key = owner.post(checks, json=payload).json()["id"]
    assert owner.post(checks, json=payload).json()["code"] == "check_limit"
    assert probes.process() and owner.get(checks).json()["items"][0]["state"] == "miss"
    assert owner.post(checks + "/" + key + "/runs").is_success
    with patch.object(
        embeddings, "encode", side_effect=Problem("embedding_failed", 502)
    ):
        for state in ("pending", "pending", "failed"):
            with engine.begin() as conn:
                conn.execute(
                    text("UPDATE search_checks SET available=now() WHERE id=:key"),
                    {"key": key},
                )
            assert (
                probes.process()
                and owner.get(checks).json()["items"][0]["state"] == state
            )
        assert not probes.process()
    assert owner.post(checks + "/" + key + "/runs").is_success and probes.process()
    assert owner.get(checks).json()["items"][0]["state"] == "miss"
    assert owner.delete(checks + "/" + key).is_success


def test_model_snapshot_truncation_is_disabled(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from tokenizers import Tokenizer
    from tokenizers.models import WordLevel
    from tokenizers.pre_tokenizers import Whitespace
    from tokenizers.processors import TemplateProcessing

    tokenizer = Tokenizer(
        WordLevel({"[UNK]": 0, "[CLS]": 1, "[SEP]": 2}, unk_token="[UNK]")
    )
    tokenizer.pre_tokenizer = Whitespace()
    tokenizer.post_processor = TemplateProcessing(
        single="[CLS] $A [SEP]", special_tokens=[("[CLS]", 1), ("[SEP]", 2)]
    )
    tokenizer.enable_truncation(max_length=128)
    tokenizer.save(str(tmp_path / "tokenizer.json"))
    monkeypatch.setattr(embeddings, "DIRECTORY", tmp_path)
    windows.tokenizer.cache_clear()
    try:
        phrase = ("REF-DOC-2026-001, " * 29) + "P1 : 15 minutes."
        actual = windows.tokenizer()
        assert len(actual.encode(phrase).ids) > 128
        parts = windows.split(embeddings.Space(None, embeddings.LOCAL), phrase)
        assert len(parts) > 1 and parts[-1].endswith("P1 : 15 minutes.")
        assert all(len(actual.encode(part).ids) <= 128 for part in parts)
    finally:
        windows.tokenizer.cache_clear()


@pytest.mark.parametrize("operation", ["search", "answers"])
def test_stop_sending_question_windows_after_revocation(
    operator: TestClient, monkeypatch: pytest.MonkeyPatch, operation: str
) -> None:
    owner, org = organization(operator)
    configured(owner, org, "fixture")
    author = add(owner, org)
    root = create(owner, org, "branches", "Support")
    team = create(owner, org, "teams", "On-call", root)
    assign(owner, org, author, [team])
    publish(author, org, "Handbook", b"Incident P1 : 15 minutes.", team_id=team)
    drain()
    monkeypatch.setenv("EMBEDDING_WINDOW_BYTES", '{"fixture":256}')

    encode = embeddings.embed

    def revoke(model: str, texts: list[str]) -> embeddings.Vectors:
        assign(owner, org, author, [])
        return encode(model, texts)

    with (
        patch.object(embeddings, "embed", side_effect=revoke) as sent,
        patch.object(generation, "complete") as generate,
    ):
        response = author.post(
            org + "/" + operation,
            # Exceed a batch of sixteen for both remote byte windows and
            # MiniLM token windows, including Unicode compatibility forms.
            json={"team_id": team, "question": "📦㍑" * 740 + " urgent"},
        )
        assert response.status_code == 404
        assert sent.call_count == 1 and len(sent.call_args.args[1]) == 16
        generate.assert_not_called()
