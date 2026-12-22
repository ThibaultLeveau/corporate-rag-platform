"""A loopback-only fake of OAuth, the scoped resources and Knowledge Management."""

import json
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from http.client import HTTPConnection
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread
from urllib.parse import parse_qs
from uuid import uuid4

import pytest

from service.servicenow import transport
from service.servicenow.transport import KNOWLEDGE, ROOT, RemoteError, Row
from tests.corpus import pdf

INSTANCE = "https://sandbox.service-now.com"
BASE = "1" * 32
KB = "2" * 32
FILE = "3" * 32
AGENT = "4" * 32
EMPLOYEE = "5" * 32
QUESTION = "VPN erreur 809"


class Simulator:
    def __init__(self) -> None:
        self.authorized = {AGENT, EMPLOYEE}
        self.record: Row = {
            "sys_id": KB,
            "family": "a" * 32,
            "revision": "1.0",
            "language": "fr",
            "number": "KB0012345",
            "base": BASE,
            "category": None,
            "state": "published",
            "until": None,
            "updated": "2026-01-01T00:00:00Z",
        }
        self.signal: Row | None = None
        self.windows: list[Row] = []
        self.translated = False
        self.minutes = 15
        self.file = pdf("VPN erreur 809. Fichier supplementaire.")
        self.error = 0
        self.cloned = False
        self.cancelled = False
        self.direct = False
        self.items = True
        self.ticket: Row | None = None
        self.delivered: Row = {}
        self.calls: list[str] = []
        self.versions: list[str] = []
        self.binding = uuid4().hex

    def request(self, subject: str, action: str = "retrieve", **kwargs: object) -> Row:
        return {
            "id": uuid4().hex,
            "subject": subject,
            "action": action,
            "profile": "support-it",
            "deadline": (datetime.now(UTC) + timedelta(seconds=55)).isoformat(),
            "lease": uuid4().hex,
            "binding": self.binding,
            **kwargs,
        }

    def handle(self, path: str, token: str, body: bytes) -> tuple[int, object]:
        self.calls.append(path)
        if path == "/oauth_token.do":
            form = parse_qs(body.decode())
            purpose = form["client_id"][0]
            key = form.get("code", [purpose])[0]
            return 200, {
                "token_type": "Bearer",
                "access_token": "session-" + key,
                "expires_in": 3600,
            }
        subject = token.removeprefix("session-")
        if self.error:
            return self.error, {}
        if subject not in (AGENT, EMPLOYEE, "index", "queue"):
            return 401, {}
        if path.startswith(KNOWLEDGE):
            if subject not in self.authorized and subject != "index":
                return 403, {}
            if path == KNOWLEDGE + KB + "/attachments/" + FILE:
                return (200, self.file) if subject in ("index", AGENT) else (403, {})
            if path != KNOWLEDGE + KB:
                return 404, {}
            return 200, {
                "result": {
                    "sys_id": KB,
                    "number": "KB0012345",
                    "short_description": QUESTION,
                    "language": "en" if self.translated else "fr",
                    "content": "<p>VPN 809. Wait 15 minutes.</p>"
                    if self.translated
                    else f'<script>doNotExecute()</script><h2>VPN erreur 809</h2><p>Attendre {self.minutes} minutes.</p><img src="https://invalid.invalid/track">',
                    "attachments": [
                        {
                            "sys_id": FILE,
                            "file_name": "VPN.pdf",
                            "size_bytes": len(self.file),
                            "state": "available",
                        }
                    ]
                    if self.file
                    else [],
                }
            }
        data = json.loads(body)
        self.versions.append(data["version"])
        operation = path.removeprefix(ROOT + "/")
        response: Row = {
            "context": {
                "installation": str(uuid4()) if self.cloned else data["installation"],
                "instance": INSTANCE,
                "version": "1.1.0",
                "environment": "dev",
                "subject": subject
                if subject in (AGENT, EMPLOYEE)
                else ("a" if subject == "index" else "b") * 32,
            }
        }
        if operation in ("probe", "ping"):
            response.update(
                challenge=data["challenge"],
                ready=True,
                profile="support-it",
                channels={
                    "classic": True,
                    "workspace": False,
                    "portal": False,
                    "workflow": False,
                    "virtual_agent": False,
                    "zing": False,
                    "answers": True,
                    "advanced_answers": True,
                },
                transport="direct" if self.direct else "private",
                bases=[
                    {
                        "label": "IT",
                        "id": BASE,
                        "publication": self.record.get("publication", "knowledge"),
                    }
                ],
                events=True,
                categories=[],
            )
        elif operation == "window":
            response.update(
                now=datetime.now(UTC).replace(microsecond=0).isoformat(),
                signal=self.signal,
            )
        elif operation in ("check", "inventory", "verify"):
            if operation == "inventory":
                self.windows.append(data)
            within = not data.get("after") or datetime.fromisoformat(
                self.record["updated"]
            ) >= datetime.fromisoformat(data["after"]).replace(tzinfo=UTC)
            response.update(
                items=[self.record]
                if self.items
                and within
                and (subject == "index" or subject in self.authorized)
                else [],
                cursor=None,
                complete=True,
            )
        elif operation == "progress":
            response["active"] = not self.cancelled
        elif operation == "claim":
            response["ticket"] = self.ticket
            self.ticket = None
        elif operation == "deliver":
            self.delivered = data["payload"]
            response.update(accepted=True)
        elif operation != "me":
            return 404, {}
        return 200, {"result": response}


@contextmanager
def serve(monkeypatch: pytest.MonkeyPatch) -> Iterator[Simulator]:
    simulator = Simulator()

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self) -> None:
            code, data = simulator.handle(
                self.path,
                self.headers.get("Authorization", "").removeprefix("Bearer "),
                self.rfile.read(int(self.headers.get("Content-Length", 0))),
            )
            self.send_response(code)
            self.end_headers()
            self.wfile.write(
                data if isinstance(data, bytes) else json.dumps(data).encode()
            )

        do_GET = do_POST

        def log_message(self, format: str, *args: object) -> None:
            pass

    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:

        def send(
            origin: str, path: str, token: str, body: bytes | None, timeout: float
        ) -> bytes:
            assert origin == INSTANCE
            client = HTTPConnection("127.0.0.1", server.server_port, timeout=timeout)
            try:
                client.request(
                    "GET" if body is None else "POST",
                    path,
                    body,
                    {"Authorization": "Bearer " + token},
                )
                res = client.getresponse()
                if res.status != 200:
                    raise RemoteError(res.status)
                return res.read()
            finally:
                client.close()

        monkeypatch.setattr(transport, "exchange", send)
        monkeypatch.setenv("SERVICENOW_ORIGINS", INSTANCE)
        thread = Thread(target=server.serve_forever, args=(0.05,), daemon=True)
        thread.start()
        try:
            yield simulator
        finally:
            server.shutdown()
            thread.join(2)
