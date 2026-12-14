"""Check a concurrent reassignment between statements, not just eventual denials."""

from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event, text
from sqlalchemy.orm import Session

from service import directory, embeddings, identity
from service.db import engine
from service.errors import Problem
from service.visibility import visibility
from tests.test_access import add, create, organization, profile
from tests.test_knowledge import assign
from tests.test_providers import INDEX


def test_reassigned_team_cannot_create_a_transient_reader(operator: TestClient) -> None:
    owner, path = organization(operator)
    org = UUID(path.split("/")[-1])
    reader = add(owner, path)
    old = create(owner, path, "branches", "Engineering")
    new = create(owner, path, "branches", "Finance")
    team = create(owner, path, "teams", "Support", old)
    assign(owner, path, reader, [team], [old])
    with Session(engine) as db:
        actor = identity.identify(db, reader.cookies["corporate"])
        switched = False

        def reassign(conn: object, cur: object, sql: str, *args: object) -> None:
            nonlocal switched
            if switched or "assignments" not in sql:
                return
            switched = True
            # Revoke membership and move the team atomically on another connection.
            # This user was never a reader of Finance, even for an instant.
            with engine.begin() as writer:
                writer.execute(text("SET LOCAL lock_timeout='2s'"))
                params = {"org": org, "user": actor.id, "team": team, "new": new}
                writer.execute(
                    text("DELETE FROM grants WHERE org_id=:org AND user_id=:user"),
                    params,
                )
                writer.execute(
                    text("DELETE FROM assignments WHERE org_id=:org AND user_id=:user"),
                    params,
                )
                writer.execute(
                    text(
                        "UPDATE teams SET parent_id=:new WHERE org_id=:org AND id=:team"
                    ),
                    params,
                )

        event.listen(db.connection(), "after_cursor_execute", reassign)
        first = visibility(db, org, actor).access
        assert switched
        assert [node.id for node in first.branches] == [UUID(old)]
        assert first.grants.branches == [UUID(old)]
        second = visibility(db, org, actor).access
        assert not second.teams and not second.branches and not second.grants.teams
        assert directory.access(db, org, actor.id) == second


def test_session_and_grants_share_a_snapshot(operator: TestClient) -> None:
    owner, path = organization(operator)
    org = UUID(path.split("/")[-1])
    other, outside = organization(operator)
    add(other, outside, address=profile(owner)["email"])
    with Session(engine) as db:
        actor = identity.identify(db, owner.cookies["corporate"])
        statements = 0

        def count(*args: object) -> None:
            nonlocal statements
            statements += 1

        event.listen(db.connection(), "before_cursor_execute", count)
        assert visibility(db, org, actor).access.grants.common
        assert statements == 1
        owner.post(outside + "/select").raise_for_status()
        # The old request holds an Actor whose selection no longer matches the session.
        for key in [org, UUID(outside.split("/")[-1])]:
            with pytest.raises(Problem):
                visibility(db, key, actor)
        assert directory.access(db, org, actor.id).grants.common
        owner.post(path + "/select").raise_for_status()
        assert visibility(db, org, actor).access.grants.common
        owner.delete("/api/v1/session").raise_for_status()
        with pytest.raises(Problem):
            visibility(db, org, actor, lock=True)


@pytest.mark.parametrize("dedicated", [False, True])
def test_one_query_for_model_and_binding(operator: TestClient, dedicated: bool) -> None:
    owner, path = organization(operator)
    org = UUID(path.split("/")[-1])
    if dedicated:
        owner.put(
            path + "/providers/embedding",
            json={"provider": "OpenAI", "key": "synthetic"},
        ).raise_for_status()
        owner.put(path + "/embeddings", json=INDEX).raise_for_status()
    with Session(engine) as db:
        calls = 0

        def count(*args: object) -> None:
            nonlocal calls
            calls += 1

        event.listen(db.connection(), "before_cursor_execute", count)
        model = embeddings.configured(db, org)
        assert model.provider == ("OpenAI" if dedicated else None)
        assert calls == 1
        if dedicated:
            owner.delete(
                path + "/providers/embedding?provider=OpenAI"
            ).raise_for_status()
            with pytest.raises(Problem, match="embedding_missing"):
                embeddings.configured(db, org)
        else:
            # The platform model cannot switch while the existing shared lock is held.
            with engine.begin() as writer:
                assert not writer.scalar(
                    text(
                        "SELECT singleton FROM embedding_choice WHERE singleton FOR UPDATE SKIP LOCKED"
                    )
                )
