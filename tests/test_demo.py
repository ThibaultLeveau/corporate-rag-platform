"""Install through the operator entry point and read through ordinary employee sessions."""

from dataclasses import replace
from unittest.mock import patch
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session

from demo.corpus import BRANCHES, NAME, TEAMS, Source, sources
from demo.import_corpus import Report, install, wait_for_publication
from service import embeddings
from service.db import engine
from service.errors import Problem
from service.extract import parse
from tests import fixtures
from tests.test_access import add, create, organization, profile
from tests.test_knowledge import assign, drain, publish


def test_editions() -> None:
    corpus = sources()
    assert len({s.digest for s in corpus}) == len({s.title for s in corpus}) == 94
    for source in corpus:
        assert len(source.raw.split()) >= 700, source.title
        assert source.raw.count(b"\n## ") >= 3, source.title
        chunks = parse("md", source.raw)
        assert len(chunks) >= 6, source.title
        assert len({c.body for c in chunks}) >= len(chunks) * 0.9, source.title


def test_replacement_boundaries(
    operator: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(embeddings, "remote", fixtures.vectors)
    owner, path = organization(operator, "Original")
    org = UUID(path.split("/")[-1])
    email = profile(owner)["email"]
    other, outside = organization(operator, "Original")
    old = create(owner, path, "branches", "Old")
    team = create(
        owner, path, "teams", "Old", create(owner, path, "branches", "Child", old)
    )
    assign(owner, path, owner, [team], [old], role="owner")
    doc = publish(owner, path, "Previous", b"Old original", team_id=team)
    external = publish(other, outside, "Previous", b"Outside original")
    sample = [Source("TRN", "TRN-01 · Calendrier", b"Calendrier des retours")]
    with (
        pytest.raises(Problem, match="protected_content"),
        Session(engine) as db,
        db.begin(),
    ):
        install(db, org, email, sample, replace=True)
    drain()
    for target, address, allow, reason in (
        (org, profile(other)["email"], True, "dedicated_owner_required"),
        (uuid4(), email, True, "dedicated_owner_required"),
        (org, email, False, "replacement_required"),
    ):
        with pytest.raises(Problem, match=reason), Session(engine) as db, db.begin():
            install(db, target, address, sample, replace=allow)
    with Session(engine) as db, db.begin():
        assert install(db, org, email, sample, replace=True) == Report(
            removed=1, created=1
        )
        db.rollback()
    assert owner.get(path + "/documents/" + doc).status_code == 200
    with Session(engine) as db, db.begin():
        assert install(db, org, email, sample, replace=True) == Report(
            removed=1, created=1
        )
    drain()
    assert owner.get(path + "/documents/" + doc).status_code == 404
    assert other.get(outside + "/documents/" + external).status_code == 200
    assert profile(owner)["organizations"][0]["name"] == NAME
    with (
        pytest.raises(Problem, match="edition_conflict"),
        Session(engine) as db,
        db.begin(),
    ):
        install(db, org, email, [replace(sample[0], raw=b"Different")], replace=True)
    current = owner.get(path + "/documents").raise_for_status().json()["items"][0]
    owner.delete(path + "/documents/" + current["id"]).raise_for_status()
    with Session(engine) as db, db.begin():
        assert install(db, org, email, sample) == Report(created=1)
    drain()
    with Session(engine) as db, db.begin():
        assert install(db, org, email, sample, replace=True) == Report(ready=1)
    add(owner, path)
    with (
        pytest.raises(Problem, match="dedicated_owner_required"),
        Session(engine) as db,
        db.begin(),
    ):
        install(db, org, email, sample, replace=True)


def test_scopes_and_replay(
    operator: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(embeddings, "remote", fixtures.vectors)
    owner, path = organization(operator, "Dedicated")
    org = UUID(path.split("/")[-1])
    email = profile(owner)["email"]
    corpus = sources()
    for expected in [94, 0]:
        with Session(engine) as db, db.begin():
            assert install(db, org, email, corpus) == Report(created=expected)
    drain()
    with Session(engine) as db, db.begin():
        assert install(db, org, email, corpus) == Report(ready=94)
        assert (
            db.scalar(
                text("SELECT count(*) FROM versions WHERE org_id=:org"), {"org": org}
            )
            == 94
        )
    access = owner.get(path + "/access").raise_for_status().json()
    teams = {n["name"]: n["id"] for n in access["teams"]}
    branches = {n["name"]: n["id"] for n in access["branches"]}
    assert len(teams) == 11 and len(branches) == 4
    docs = (
        owner.get(path + "/documents?limit=100&published_only=true")
        .raise_for_status()
        .json()
    )
    assert docs["total"] == 94
    with patch("demo.import_corpus.time.sleep"):
        wait_for_publication(org, email, corpus, uuid4(), 0)
    for row in docs["items"]:
        code = row["title"][:3]
        assert row["team_id"] == (teams[TEAMS[code][1]] if code in TEAMS else None)
        assert row["branch_id"] == (
            branches[BRANCHES[code]] if code in BRANCHES else None
        )
    for code, term, answer in [
        ("TRN", "À quelle heure part la tournée KER-17 ?", "7 h 10"),
        (
            "ATG",
            "Combien d’assiettes de Traverse ont nécessité une seconde passe ?",
            "216",
        ),
        ("REL", "Quel avoir a été validé pour TRV-88 ?", "54"),
        (
            "DEV",
            "Combien de consignes ont été affichées deux fois pendant INC-427 ?",
            "63",
        ),
        ("DAT", "Quel est le taux R30 de la cohorte d’octobre ?", "96,4"),
    ]:
        result = (
            owner.post(
                path + "/search",
                json={"team_id": teams[TEAMS[code][1]], "question": term},
            )
            .raise_for_status()
            .json()
        )
        assert any(answer in hit["body"] for hit in result[:5]), code
    delivery = teams[TEAMS["TRN"][1]]
    sibling = teams[TEAMS["ATG"][1]]
    reader = add(owner, path)
    assign(owner, path, reader, [delivery])
    branch = branches[BRANCHES["RES"]]
    for scope, count in (
        ({}, 11),
        ({"branch_id": branch}, 9),
        ({"team_id": delivery}, 8),
    ):
        assert (
            reader.get(path + "/documents", params=scope)
            .raise_for_status()
            .json()["total"]
            == count
        )
    hidden = next(d["id"] for d in docs["items"] if d["team_id"] == sibling)
    assert reader.get(path + "/documents/" + hidden).status_code == 404
    query = {"team_id": delivery, "question": "KER-17"}
    hits = reader.post(path + "/search", json=query).raise_for_status().json()
    assert hits and "KER-17" in hits[0]["body"]
    assert (
        reader.post(path + "/search", json={**query, "team_id": sibling}).status_code
        == 404
    )
    assign(owner, path, reader, [])
    assert reader.post(path + "/search", json=query).status_code == 404


def test_original_digests_are_replayable() -> None:
    originals = {s.title.split()[0]: s for s in sources(original=True)}
    corrected = {s.title.split()[0]: s for s in sources()}
    assert originals.keys() == corrected.keys()
    assert {k: s.digest for k, s in originals.items() if s != corrected[k]} == {
        "COM-04": "fffb1b7a8954c2bf0c324b2aec5a7e84c2305340fe7fea1727f6020291a0350c",
        "QUA-07": "9ab9b0d2053de1a52786dbb9606fb4b25543b2e22f8bef1c72f51e9375a32eda",
        "TRN-01": "0e502455e963fc21b1ed13a794756f9f28324ba296c97f1048bac1b7e4890bfe",
    }
