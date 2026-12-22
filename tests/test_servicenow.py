"""Run the same policy with and without a linked subject, including the private route."""

import json
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import text
from sqlalchemy.orm import Session

from service import embeddings, generation, identity, ingestion, library, retrieval
from service.db import engine
from service.errors import Problem
from service.schemas import Search
from service.servicenow import channel, knowledge, store, transport, worker
from service.servicenow.models import Ticket
from service.servicenow.transport import Row
from service.visibility import visibility
from tests import fixtures
from tests.corpus import pdf
from tests.servicenow_simulator import (
    AGENT,
    BASE,
    EMPLOYEE,
    INSTANCE,
    QUESTION,
    Simulator,
    serve,
)
from tests.test_access import add, create, organization
from tests.test_folders import folder
from tests.test_knowledge import assign, configured, drain, publish


@pytest.fixture
def sn(monkeypatch: pytest.MonkeyPatch) -> Iterator[Simulator]:
    monkeypatch.setattr(embeddings, "remote", fixtures.vectors)
    monkeypatch.setattr(generation, "request_provider", fixtures.reply)
    with serve(monkeypatch) as simulator:
        yield simulator


def settings(**policy: object) -> Row:
    return {
        "name": "Pilot",
        "origin": INSTANCE,
        "environment": "dev",
        "policy": policy,
        "credentials": {
            key: {"client_id": key, "secret": uuid4().hex}
            for key in ("index", "queue", "reader")
        },
    }


def link(user: TestClient, path: str, subject: str) -> None:
    route = path + "/identity"
    auth = user.post(route, json={"action": "start"}).raise_for_status().json()
    params = parse_qs(urlsplit(auth["url"]).query)
    assert params["code_challenge_method"] == ["S256"] and "secret" not in auth["url"]
    request = {"action": "complete", "state": params["state"][0], "code": subject}
    assert user.post(route, json=request).raise_for_status().json()["linked"]
    assert user.post(route, json=request).status_code == 404


class Pilot:
    def __init__(self, operator: TestClient, files: bool = False):
        self.owner, self.org = organization(operator)
        self.reader = add(self.owner, self.org)
        team = create(
            self.owner,
            self.org,
            "teams",
            "Helpdesk",
            create(self.owner, self.org, "branches", "IT"),
        )
        assign(self.owner, self.org, self.owner, [team], role="owner")
        root = folder(self.owner, self.org, "Knowledge")
        support = folder(self.owner, self.org, "Support", team_id=team)
        self.internal = publish(
            self.owner,
            self.org,
            "VPN 809",
            pdf("VPN erreur 809 escalade : Support N2."),
            "pdf",
            folder_id=support,
            team_id=team,
        )
        self.data = settings(
            base=BASE,
            destination=root,
            folders=[root, support],
            internal=True,
            imported=True,
            files=files,
            generation=True,
        )
        self.base = self.org + "/integrations/servicenow"
        self.item = self.owner.post(self.base, json=self.data).raise_for_status().json()
        self.path = self.base + "/" + self.item["id"]
        self.id = UUID(self.item["id"])
        self.tenant = UUID(self.org.split("/")[-1])
        link(self.owner, self.path, AGENT)
        link(self.reader, self.path, EMPLOYEE)
        self.action("test_index")
        self.action("enable_index")
        self.action("test_search")
        self.action("enable_search")
        self.sync()

    def action(self, name: str, **options: object) -> Row:
        keys = []
        if name == "purge":
            with engine.connect() as conn:
                keys = list(
                    conn.scalars(
                        text("""SELECT v.storage FROM versions v JOIN documents d
                    ON (d.org_id,d.id)=(v.org_id,v.document_id)
                    WHERE d.org_id=:org AND d.sn_connection=:id"""),
                        {"org": self.tenant, "id": self.id},
                    )
                )
        result = self.owner.post(
            self.path + "/actions",
            json={"revision": self.item["revision"], "action": name, **options},
        )
        data: Row = result.raise_for_status().json()
        assert not data["error"], data["error"]
        self.item = data["connection"]
        if keys:
            # Successful removal schedules private file deletion. Verify the
            # whole batch, including obsolete copies from earlier revisions.
            with engine.connect() as conn:
                pending = conn.scalar(text("SELECT count(*) FROM file_purges"))
                assert conn.scalar(
                    text("SELECT count(*) FROM file_purges WHERE storage=ANY(:keys)"),
                    {"keys": keys},
                ) == len(keys)
            assert pending
            for _ in range((pending + 49) // 50):
                assert ingestion.purge()
            with engine.connect() as conn:
                assert not conn.scalar(
                    text("SELECT 1 FROM file_purges WHERE storage=ANY(:keys)"),
                    {"keys": keys},
                )
            assert not any((library.FILES / str(key)).exists() for key in keys)
        return data

    def sync(self) -> None:
        self.action("sync")
        assert worker.process("sync")
        self.item = self.owner.get(self.org + "/integrations").json()["connections"][0]
        assert not self.item["sync_error"], self.item["sync_error"]
        drain()

    def row(self) -> Row:
        with Session(engine) as db:
            return store.get(db, self.tenant, self.id)

    def send(self, sn: Simulator, ticket: Row) -> Row:
        sn.ticket = ticket
        sn.delivered = {}
        with engine.begin() as conn:
            conn.execute(
                text("UPDATE sn_connections SET next_poll=now() WHERE id=:id"),
                {"id": self.id},
            )
        assert worker.process("poll")
        assert sn.delivered, self.row()["poll_error"]
        return sn.delivered

    def search(self, client: TestClient) -> list[Row]:
        response = client.post(
            self.org + "/search", json={"question": QUESTION}
        ).raise_for_status()
        return list(response.json())


def test_store_denials_and_rotation(operator: TestClient, sn: Simulator) -> None:
    owner, org = organization(operator)
    path = org + "/integrations"
    assert owner.get(path).json()["id"] == "servicenow"
    body = settings(mode="search")
    for user in [add(owner, org, "admin"), add(owner, org)]:
        assert user.get(path).status_code == 403
        assert user.post(path + "/servicenow", json=body).status_code == 403
        assert (
            user.post(
                path + "/servicenow/" + str(uuid4()) + "/actions",
                json={"action": "sync", "revision": 1},
            ).status_code
            == 403
        )
    assert (
        owner.post(
            path + "/servicenow",
            json={**body, "origin": "https://other.service-now.com"},
        ).status_code
        == 422
    )
    response = owner.post(path + "/servicenow", json=body).raise_for_status()
    route = path + "/servicenow/" + response.json()["id"]
    assert all(v["secret"] not in response.text for v in body["credentials"].values())
    with engine.connect() as conn:
        blob = conn.scalar(
            text("SELECT credentials FROM sn_connections WHERE id=:id"),
            {"id": response.json()["id"]},
        )
        assert blob and all(
            v["secret"].encode() not in blob for v in body["credentials"].values()
        )
    assert (
        owner.post(
            route + "/actions", json={"revision": 1, "action": "enable_search"}
        ).status_code
        == 409
    )
    modified = {**settings(mode="index"), "revision": 1}
    assert owner.put(route, json=modified).raise_for_status().json()["revision"] == 2
    assert owner.put(route, json=modified).status_code == 409
    assert not sn.calls
    sn.cloned = True
    assert (
        owner.post(
            route + "/actions", json={"action": "test_index", "revision": 2}
        ).json()["error"]
        == "sn_instance"
    )
    assert (
        owner.post(route + "/actions", json={"action": "revoke", "revision": 3}).json()[
            "connection"
        ]["configured"]
        == []
    )


def test_private_retrieval_and_revocation(operator: TestClient, sn: Simulator) -> None:
    pilot = Pilot(operator)
    for i in range(6):
        publish(pilot.owner, pilot.org, f"VPN erreur 809 {i}", (QUESTION * 8).encode())
    drain()
    with patch.object(generation, "complete", side_effect=AssertionError):
        first = pilot.send(sn, sn.request(AGENT, question=QUESTION))
        assert set(first) == {"status", "reference"} and first["status"] == "ready"
        request = sn.request(AGENT, "display", reference=first["reference"])
        delivered = pilot.send(sn, request)
        assert {v["source"] for v in delivered["results"]} == {"internal", "servicenow"}
        assert "doNotExecute" not in json.dumps(delivered)
        assert pilot.send(sn, request)["status"] == "error"
        second = pilot.send(sn, sn.request(EMPLOYEE, question=QUESTION))
        sn.authorized.remove(EMPLOYEE)
        assert (
            pilot.send(
                sn, sn.request(EMPLOYEE, "display", reference=second["reference"])
            )["status"]
            == "error"
        )
        assert (
            pilot.send(sn, sn.request("0" * 32, question=QUESTION))["code"]
            == "sn_identity"
        )
        assert not any(
            "update_view" in call or "search_rank" in call for call in sn.calls
        )
    assert pilot.owner.get(pilot.org + "/conversations").json() == []
    assert (
        pilot.reader.get(
            pilot.org + "/documents", params={"provenance": "servicenow"}
        ).json()["total"]
        == 0
    )
    pilot.action("purge", confirm=str(pilot.id))


def test_kb_versions_files_and_history(operator: TestClient, sn: Simulator) -> None:
    pilot = Pilot(operator, files=True)
    visible = pilot.search(pilot.reader)
    assert len({p["document_id"] for p in visible}) == 1 and any(
        "15 minutes" in p["body"] for p in visible
    )
    doc = visible[0]["document_id"]
    assert len({p["document_id"] for p in pilot.search(pilot.owner)}) == 3
    docs = pilot.owner.get(
        pilot.org + "/documents", params={"provenance": "servicenow"}
    ).json()
    assert docs["total"] == 2 and all(not item["editable"] for item in docs["items"])
    assert pilot.owner.delete(pilot.org + "/documents/" + doc).status_code == 403
    assert pilot.owner.get(
        pilot.org + "/documents/" + doc + "/versions/1/file"
    ).status_code in (403, 404)
    configured(pilot.owner, pilot.org, "fixture")
    with patch.object(
        generation,
        "complete",
        side_effect=lambda db, org, instructions, prompt: json.dumps(
            {
                "claims": [
                    {
                        "text": "15 minutes",
                        "source": next(
                            i
                            for i, p in enumerate(json.loads(prompt)["passages"], 1)
                            if "15 minutes" in p["text"]
                        ),
                        "quote": "15 minutes",
                    }
                ]
            }
        ),
    ):
        transcript = (
            pilot.reader.post(
                pilot.org + "/answers",
                json={"question": QUESTION, "document_ids": [doc]},
            )
            .raise_for_status()
            .json()
        )
        assert transcript["turns"][0]["citations"]
    sn.minutes = 5
    assert not pilot.search(pilot.reader)
    assert (
        pilot.reader.get(pilot.org + "/citations/" + visible[0]["id"]).status_code
        == 404
    )
    assert (
        pilot.reader.get(pilot.org + "/conversations/" + transcript["id"]).status_code
        == 404
    )
    sn.record["revision"] = "2.0"
    sn.calls.clear()
    pilot.sync()
    assert transport.ROOT + "/check" not in sn.calls
    latest = next(p for p in pilot.search(pilot.reader) if "5 minutes" in p["body"])
    assert "5 minutes" in latest["body"] and latest["servicenow"]["revision"] == "2.0"
    pilot.sync()
    assert latest["id"] in {p["id"] for p in pilot.search(pilot.reader)}
    sn.file = b""
    assert len({p["document_id"] for p in pilot.search(pilot.owner)}) == 2
    sn.error = 503
    assert len({p["document_id"] for p in pilot.search(pilot.owner)}) == 1
    assert (
        pilot.owner.post(
            pilot.org + "/search",
            json={"question": QUESTION, "document_ids": [latest["document_id"]]},
        ).status_code
        == 404
    )
    sn.error = 0
    sn.items = False
    pilot.action("sync")
    assert worker.process("sync")
    assert not pilot.search(pilot.reader)
    assert pilot.row()["sync_error"] == "sn_incomplete"
    impact = pilot.action("simulate")
    assert impact["missing"] == 2
    pilot.action("sync")
    assert worker.process("sync")
    stale = pilot.owner.post(
        pilot.path + "/actions",
        json={
            "action": "purge_missing",
            "revision": pilot.item["revision"],
            "confirm": impact["confirmation"],
        },
    )
    assert stale.status_code == 409
    impact = pilot.action("simulate")
    pilot.action("purge_missing", confirm=impact["confirmation"])
    assert pilot.item["documents"] == 0
    while ingestion.purge():
        pass
    pilot.action("disable")
    pilot.action("purge", confirm=str(pilot.id))
    assert pilot.search(pilot.owner)[0]["document_id"] == pilot.internal


def test_exact_proof_before_both_rankings(operator: TestClient, sn: Simulator) -> None:
    pilot = Pilot(operator)
    with Session(engine) as db:
        actor = identity.identify(db, pilot.reader.cookies["corporate"])
        rights = visibility(db, pilot.tenant, actor)
        for hybrid in (False, True):
            assert retrieval.search(
                db, rights, Search(question="KB0012345"), hybrid=hybrid
            )[0].servicenow
            sn.authorized.remove(EMPLOYEE)
            assert not retrieval.search(
                db, rights, Search(question=QUESTION), hybrid=hybrid
            )
            sn.authorized.add(EMPLOYEE)
    ticket = Ticket.model_validate(sn.request(AGENT, question=QUESTION))
    with pytest.raises(Problem):
        channel.execute(
            pilot.row(),
            ticket.model_copy(
                update={"deadline": datetime.now(UTC) - timedelta(seconds=1)}
            ),
        )
    assert pilot.reader.post(
        pilot.path + "/identity", json={"action": "unlink"}
    ).is_success
    assert not pilot.search(pilot.reader)
    pilot.action("purge", confirm=str(pilot.id))


def test_transport_restrictions(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SERVICENOW_ORIGINS", INSTANCE)
    for host in (
        "https://127.0.0.1",
        INSTANCE + ":443",
        INSTANCE + "/x",
        INSTANCE + "@invalid.org",
    ):
        with pytest.raises(Problem):
            transport.exchange(host, transport.ROOT + "/me", "", b"", 1)
    with (
        patch(
            "socket.getaddrinfo", return_value=[(2, 1, 6, "", ("169.254.169.254", 443))]
        ),
        pytest.raises(Problem),
    ):
        transport.exchange(INSTANCE, transport.ROOT + "/me", "", b"", 1)
    simulator = Simulator()
    with pytest.raises(ValidationError):
        Ticket.model_validate(
            {**simulator.request(AGENT, question=QUESTION), "org_id": str(uuid4())}
        )
    with pytest.raises(ValidationError):
        knowledge.Record.model_validate({**simulator.record, "state": "draft"})


def test_direct_profile_cannot_supply_a_user(
    operator: TestClient, sn: Simulator
) -> None:
    pilot = Pilot(operator)
    route = "/api/v1/integrations/servicenow/dispatch"
    secret = uuid4().hex
    draft = {
        **pilot.data,
        "revision": pilot.item["revision"],
        "policy": {**pilot.data["policy"], "transport": "direct"},
        "credentials": {"dispatch": {"client_id": "outbound", "secret": secret}},
    }
    pilot.item = pilot.owner.put(pilot.path, json=draft).raise_for_status().json()
    sn.direct = True
    pilot.action("test_search")
    pilot.action("enable_search")
    sn.ticket = sn.request(AGENT, question=QUESTION)
    body = {"installation": str(pilot.id), "request_id": sn.ticket["id"]}
    assert pilot.owner.post(route, json=body).status_code == 401
    assert (
        pilot.owner.post(route, json=body, auth=("outbound", "wrong")).status_code
        == 401
    )
    assert (
        pilot.owner.post(
            route, json={**body, "user_id": AGENT}, auth=("outbound", secret)
        ).status_code
        == 422
    )
    assert pilot.owner.post(
        route, json=body, auth=("outbound", secret)
    ).raise_for_status().json() == {"ok": True}
    assert sn.delivered["status"] == "ready"
    assert (
        pilot.owner.post(route, json=body, auth=("outbound", secret)).status_code == 409
    )
    pilot.action("purge", confirm=str(pilot.id))


def test_partial_inventory_and_resume(operator: TestClient, sn: Simulator) -> None:
    pilot = Pilot(operator)
    with Session(engine) as db:
        initial = db.scalar(
            text("SELECT count(*) FROM documents WHERE sn_connection=:id"),
            {"id": pilot.id},
        )
    assert initial == 1
    for status, error in (
        (401, "sn_expired"),
        (403, "sn_denied"),
        (404, "sn_missing"),
        (429, "sn_quota"),
        (503, "sn_network"),
    ):
        sn.error = status
        pilot.action("sync")
        assert worker.process("sync")
        row = pilot.row()
        assert row["sync_error"] == error and not row["sync_lease"]
        assert row["next_sync"] > datetime.now(UTC)
        assert not pilot.search(pilot.reader)
        sn.error = 0
        assert pilot.search(pilot.reader)
    # A worker whose transaction failed must not commit the first page.
    pilot.action("sync")
    with patch("service.servicenow.sync.persist", side_effect=RuntimeError):
        assert worker.process("sync")
    assert pilot.row()["cursor_id"] == ""
    pilot.sync()
    assert pilot.item["documents"] == initial
    pilot.action("purge", confirm=str(pilot.id))


def test_feedback_and_profile_are_bound_to_the_request(
    operator: TestClient, sn: Simulator
) -> None:
    pilot = Pilot(operator)
    row = pilot.row()
    invalid = Ticket.model_validate(
        {**sn.request(AGENT, question=QUESTION), "profile": "unapproved"}
    )
    with pytest.raises(Problem, match="sn_profile"):
        channel.execute(row, invalid)
    request = sn.request(AGENT, "answer", question=QUESTION)
    assert pilot.send(sn, request)["code"] == "generation_missing"
    configured(pilot.owner, pilot.org, "fixture")
    with patch.object(generation, "complete", return_value='{"claims":[]}') as complete:
        response = pilot.send(sn, sn.request(AGENT, "answer", question=QUESTION))
        assert complete.called
        token = response["reference"]
        display = sn.request(AGENT, "display", reference=token)
        assert pilot.send(sn, {**display, "binding": uuid4().hex})["status"] == "error"
        assert pilot.send(sn, display)["status"] == "abstained"
    feedback = sn.request(AGENT, "feedback", reference=token, reason="missing")
    assert pilot.send(sn, feedback)["status"] == "ok"
    assert pilot.send(sn, feedback)["status"] == "error"
    pilot.action("purge", confirm=str(pilot.id))


def test_two_instances_and_slow_worker(operator: TestClient, sn: Simulator) -> None:
    pilot = Pilot(operator)
    other, path = organization(operator)
    assert other.get(pilot.org + "/integrations").status_code == 404
    assert (
        other.post(
            path + "/integrations/servicenow/" + str(pilot.id) + "/actions",
            json={"action": "simulate", "revision": pilot.item["revision"]},
        ).status_code
        == 404
    )
    second = (
        pilot.owner.post(
            pilot.base,
            json={
                **settings(mode="search"),
                "name": "Second",
                "origin": "https://other.service-now.com",
                "environment": "test",
                "credentials": {},
            },
        )
        .raise_for_status()
        .json()
    )
    pilot.action("sync")
    original = knowledge.inventory

    def stop_after_read(client: transport.Client, cursor: str = "") -> knowledge.Page:
        page = original(client, cursor)
        pilot.action("purge", confirm=str(pilot.id))
        return page

    with patch.object(knowledge, "inventory", stop_after_read):
        assert worker.process("sync")
    connections = pilot.owner.get(pilot.org + "/integrations").json()["connections"]
    assert [item["id"] for item in connections] == [second["id"]]
    assert not pilot.search(pilot.reader)
    assert pilot.search(pilot.owner)[0]["document_id"] == pilot.internal


def test_private_research_with_explicit_grant(
    operator: TestClient, sn: Simulator
) -> None:
    from service import research_plan, research_web
    from tests.test_knowledge import QUESTION as support_question

    pilot = Pilot(operator)
    configured(pilot.owner, pilot.org, "fixture")
    publish(
        pilot.owner,
        pilot.org,
        "Policy",
        b"Support P1 : 15 minutes.",
        folder_id=pilot.data["policy"]["folders"][0],
    )
    drain()

    def ask(mode: str) -> Row:
        return pilot.send(
            sn, sn.request(AGENT, "answer", mode=mode, question=support_question)
        )

    assert ask("deep_think")["code"] == "sn_profile"
    assert ask("auto")["code"] == "sn_profile"
    draft = {
        **pilot.data,
        "revision": pilot.item["revision"],
        "credentials": {},
        "policy": {**pilot.data["policy"], "advanced_answers": True},
    }
    pilot.item = pilot.owner.put(pilot.path, json=draft).raise_for_status().json()
    assert not pilot.item["searching"] and pilot.item["importing"]
    pilot.action("test_search")
    pilot.action("enable_search")
    with patch.object(research_plan, "route", return_value="fast") as router:
        fast = ask("auto")
        assert fast["status"] == "ready", fast
        response = pilot.send(
            sn, sn.request(AGENT, "display", reference=fast["reference"])
        )
        assert response["mode"] == "fast"
        router.assert_called_once()
    with patch.object(research_web, "fetch", side_effect=AssertionError):
        deep = ask("deep_think")
        assert deep["status"] == "ready", deep
        display = pilot.send(
            sn, sn.request(AGENT, "display", reference=deep["reference"])
        )
        assert (
            display["mode"] == "deep_think"
            and display["results"]
            and "15 minutes" in display["answer"]
        )
    assert pilot.owner.get(pilot.org + "/conversations").json() == []
    sn.cancelled = True
    with patch.object(generation, "complete", side_effect=AssertionError):
        assert ask("auto")["code"] == "sn_cancelled"
        assert ask("deep_think")["code"] == "sn_cancelled"
    pilot.action("purge", confirm=str(pilot.id))


def configure_index(pilot: Pilot, **change: object) -> None:
    draft = {
        **pilot.data,
        "revision": pilot.item["revision"],
        "credentials": {},
        "policy": {**pilot.data["policy"], **change},
    }
    pilot.item = pilot.owner.put(pilot.path, json=draft).raise_for_status().json()
    assert not pilot.item["importing"]
    pilot.action("test_index")
    pilot.action("enable_index")
    pilot.sync()


def test_incremental_inventory_signals_and_clock(
    operator: TestClient, sn: Simulator
) -> None:
    pilot = Pilot(operator)
    configure_index(pilot, incremental=True, events=True)
    count = len(sn.windows)
    previous = pilot.row()["checkpoint"]
    assert previous["watermark"] and not previous["upper"]

    def process(due: bool = False) -> None:
        with engine.begin() as conn:
            if due:
                conn.execute(
                    text("""UPDATE sn_connections SET checkpoint=checkpoint-'due'
                        WHERE id=:id"""),
                    {"id": pilot.id},
                )
            conn.execute(
                text("UPDATE sn_connections SET next_sync=now() WHERE id=:id"),
                {"id": pilot.id},
            )
        assert worker.process("sync")

    process()
    assert len(sn.windows) == count
    process(True)
    assert len(sn.windows) == count + 1
    assert sn.windows[-1]["after"] and sn.windows[-1]["through"]
    assert datetime.fromisoformat(sn.windows[-1]["after"]).replace(
        tzinfo=UTC
    ) == datetime.fromisoformat(previous["watermark"]) - timedelta(minutes=2)
    assert pilot.search(pilot.reader)
    # A file or block change can leave its parent timestamp untouched.
    sn.minutes = 5
    assert not pilot.search(pilot.reader)
    sn.signal = {
        "id": uuid4().hex,
        "changed": datetime.now(UTC).replace(microsecond=0).isoformat(),
    }
    process()
    drain()
    assert not sn.windows[-1]["after"] and len(sn.windows) == count + 2
    updated = pilot.search(pilot.reader)
    assert any("5 minutes" in hit["body"] for hit in updated)
    assert all("15 minutes" not in hit["body"] for hit in updated)
    process()
    assert len(sn.windows) == count + 2
    # Replayed or old hints cannot invalidate a watermark or purge a reader's proof.
    sn.signal["changed"] = (datetime.now(UTC) - timedelta(hours=1)).isoformat()
    process()
    assert pilot.row()["sync_error"] == "sn_protocol"
    assert pilot.search(pilot.reader)
    sn.signal = None
    with engine.begin() as conn:
        conn.execute(
            text("""UPDATE sn_connections SET checkpoint=jsonb_set(checkpoint,'{watermark}',to_jsonb(now()+interval '1 hour'))
            WHERE id=:id"""),
            {"id": pilot.id},
        )
    process(True)
    assert pilot.row()["sync_error"] == "sn_clock"
    pilot.action("purge", confirm=str(pilot.id))


@pytest.mark.parametrize(
    "kind",
    [
        "incident",
        "problem",
        "change_request",
        "sc_cat_item",
        "sys_template",
        "sn_customerservice_case",
    ],
)
def test_reviewed_publications_need_two_proofs(
    operator: TestClient, sn: Simulator, kind: str
) -> None:
    pilot = Pilot(operator)
    parent = uuid4().hex
    sn.record.update(
        publication=kind,
        source=uuid4().hex,
        category=uuid4().hex,
        ancestors=[parent],
        until=(datetime.now(UTC) + timedelta(days=2)).isoformat(),
    )
    assert not pilot.search(pilot.reader)
    configure_index(pilot, publication=kind, descendants=True, categories=[parent])
    assert (
        pilot.search(pilot.reader)[0]["servicenow"]["related_url"]
        == INSTANCE + "/" + kind + ".do?sys_id=" + sn.record["source"]
    )
    for field, value in (
        ("source", None),
        ("ancestors", []),
        ("until", None),
        ("publication", "knowledge"),
    ):
        old = sn.record[field]
        sn.record[field] = value
        assert not pilot.search(pilot.reader)
        sn.record[field] = old
    policy = {**pilot.data["policy"], "publication": kind}
    for invalid in ({"publication": "task"}, {"files": True}):
        body = {
            **pilot.data,
            "policy": {**policy, **invalid},
            "revision": pilot.item["revision"],
        }
        assert pilot.owner.put(pilot.path, json=body).status_code == 422
    pilot.action("purge", confirm=str(pilot.id))


def test_empty_middle_page_and_timestamp_bounds(
    operator: TestClient, sn: Simulator
) -> None:
    pilot = Pilot(operator)
    client = transport.Client(pilot.row(), "index")
    cursor = "1" * 32
    with patch.object(
        client, "call", return_value={"items": [], "cursor": cursor, "complete": False}
    ):
        assert knowledge.inventory(client).cursor == cursor
        with pytest.raises(Problem):
            knowledge.inventory(client, cursor)
    client.row["checkpoint"] = {"upper": "2025-01-01T00:00:00Z"}
    with pytest.raises(Problem):
        knowledge.inventory(client)
    pilot.action("purge", confirm=str(pilot.id))


def test_reader_revoked_during_provider_call(
    operator: TestClient, sn: Simulator
) -> None:
    from tests.test_access import profile

    pilot = Pilot(operator)
    configured(pilot.owner, pilot.org, "fixture")
    member = profile(pilot.reader)["id"]

    def revoke(db: Session, org: UUID, instruction: str, prompt: str) -> str:
        assert org == pilot.tenant
        assert "Support N2" not in prompt and "15 minutes" in prompt
        evidence = json.loads(prompt)["passages"]
        proof = next(
            i for i, record in enumerate(evidence, 1) if "15 minutes" in record["text"]
        )
        result = pilot.owner.put(
            pilot.org + "/members/" + member,
            json={"role": "member", "teams": [], "grants": {}, "active": False},
        )
        assert result.is_success
        return json.dumps(
            {"claims": [{"text": "15 minutes", "source": proof, "quote": "15 minutes"}]}
        )

    with patch.object(generation, "complete", side_effect=revoke) as slow:
        output = pilot.send(sn, sn.request(EMPLOYEE, "answer", question=QUESTION))
        assert output["status"] == "error" and "reference" not in output
        assert "15 minutes" not in json.dumps(output)
        slow.assert_called_once()
    assert pilot.reader.get(pilot.org + "/documents").status_code in (403, 404)
    pilot.action("purge", confirm=str(pilot.id))


def test_languages_expiration_and_bad_attachments(
    operator: TestClient, sn: Simulator
) -> None:
    pilot = Pilot(operator, files=True)
    old = pilot.search(pilot.reader)[0]["id"]
    sn.record["language"] = "en"
    assert not pilot.search(pilot.reader)
    # A translated record with a rendering in another language is inadmissible.
    with pytest.raises(Problem):
        knowledge.article(
            transport.Client(pilot.row(), "index"),
            knowledge.Record.model_validate(sn.record),
        )
    sn.translated = True
    assert not pilot.search(pilot.reader)
    pilot.action("sync")
    assert worker.process("sync")
    drain()
    visible = pilot.search(pilot.reader)
    assert visible and all(p["servicenow"]["language"] == "en" for p in visible)
    assert pilot.reader.get(pilot.org + "/citations/" + old).status_code == 404
    sn.record["until"] = (datetime.now(UTC) - timedelta(days=1)).isoformat()
    assert not pilot.search(pilot.reader)
    sn.record["until"] = None
    sn.file = b"invalid PDF"
    pilot.action("sync")
    assert worker.process("sync")
    assert pilot.row()["sync_error"] in ("sn_incomplete", "sn_partial")
    assert all(
        not (p.get("servicenow") or {}).get("filename")
        for p in pilot.search(pilot.owner)
    )
    pilot.action("purge", confirm=str(pilot.id))
