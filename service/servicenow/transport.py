"""All egress is pinned to one approved HTTPS origin. Never follow a remote URL."""

import json
import os
import re
import secrets
import socket
import ssl
from http.client import HTTPException, HTTPSConnection
from ipaddress import ip_address
from time import monotonic
from typing import Any
from urllib.parse import urlencode, urlsplit
from uuid import UUID

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from pydantic import ValidationError

from service.errors import Problem
from service.servicenow.models import VERSION, Envelope, ServiceNowPolicy

type Row = dict[str, Any]
ROOT = "/api/x_crag_bridge/bridge"
KNOWLEDGE = "/api/sn_km_api/knowledge/articles/"


def origins() -> list[str]:
    return sorted(
        {
            v
            for v in os.getenv("SERVICENOW_ORIGINS", "").split(",")
            if re.fullmatch(r"https://[a-z0-9][a-z0-9-]{0,62}\.service-now\.com", v)
        }
    )


def cipher(row: Row, purpose: str) -> tuple[AESGCM, bytes]:
    aad = json.dumps(
        [
            "servicenow",
            str(row["org_id"]),
            str(row["id"]),
            row["origin"],
            row["environment"],
            purpose,
        ]
    ).encode()
    return AESGCM(bytes.fromhex(os.environ["ENCRYPTION_KEY"])), aad


def seal(row: Row, purpose: str, data: Row) -> bytes:
    box, aad = cipher(row, purpose)
    nonce = secrets.token_bytes(12)
    return nonce + box.encrypt(nonce, json.dumps(data).encode(), aad)


def unseal(row: Row, purpose: str, value: bytes) -> Row:
    try:
        box, aad = cipher(row, purpose)
        result = json.loads(box.decrypt(value[:12], value[12:], aad))
        if isinstance(result, dict):
            return result
    except (InvalidTag, ValueError):
        pass
    raise Problem("sn_credentials", 409)


def keys(row: Row) -> Row:
    return (
        unseal(row, "credentials", row["credentials"]) if row.get("credentials") else {}
    )


class RemoteError(Problem):
    def __init__(self, status: int, retry: str | None = None):
        self.delay = (
            min(86400, int(retry)) if retry and re.fullmatch("[0-9]{1,8}", retry) else 0
        )
        super().__init__(
            {
                401: "sn_expired",
                403: "sn_denied",
                404: "sn_missing",
                429: "sn_quota",
            }.get(status, "sn_network"),
            502,
        )


def exchange(
    origin: str, path: str, token: str, body: bytes | None, timeout: float
) -> bytes:
    if origin not in origins() or not path.startswith(
        (ROOT + "/", KNOWLEDGE, "/oauth_token.do")
    ):
        raise Problem("sn_origin", 422)
    host = urlsplit(origin).hostname
    assert host
    conn = HTTPSConnection(host, timeout=timeout)
    try:
        addresses = [
            str(addr[4][0])
            for addr in socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)
        ]
        if not addresses or any(
            not ip_address(addr).is_global or ip_address(addr).is_multicast
            for addr in addresses
        ):
            raise Problem("sn_origin", 422)
        # Reusing the resolved IP closes the gap between validation and TLS.
        with socket.create_connection((addresses[0], 443), timeout=timeout) as raw:
            conn.sock = ssl.create_default_context().wrap_socket(
                raw, server_hostname=host
            )
            headers = {"Accept": "application/json", "Content-Type": "application/json"}
            if "/attachments/" in path:
                headers["Accept"] = "*/*"
            if token:
                headers["Authorization"] = "Bearer " + token
            else:
                headers["Content-Type"] = "application/x-www-form-urlencoded"
            conn.request("GET" if body is None else "POST", path, body, headers)
            res = conn.getresponse()
            if res.status != 200:
                raise RemoteError(res.status, res.getheader("Retry-After"))
            size = 8388608 if "/attachments/" in path else 2097152
            data = res.read(size + 1)
            if len(data) > size:
                raise Problem("too_large", 413)
            return data
    except (OSError, ValueError, HTTPException):
        raise RemoteError(503) from None
    finally:
        conn.close()


def object_response(raw: bytes) -> Row:
    try:
        result = json.loads(raw)
        if isinstance(result, dict):
            return result
    except (ValueError, RecursionError):
        pass
    raise Problem("sn_protocol", 502)


class Client:
    def __init__(self, row: Row, purpose: str, token: str = "", *, budget: float = 12):
        self.row = row
        self.policy = ServiceNowPolicy.model_validate(row["policy"])
        self.purpose = purpose
        self.token = token
        self.deadline = monotonic() + budget
        self.calls = 0
        self.total = 0
        self.renewed = False

    def send(self, path: str, body: bytes | None = None, *, auth: bool = True) -> bytes:
        if auth and not self.token:
            if self.purpose == "reader":
                raise Problem("sn_expired", 409)
            self.grant({"grant_type": "client_credentials"})
        self.calls += 1
        left = self.deadline - monotonic()
        if left <= 0 or self.calls > 64 or self.total > 24 * 1024 * 1024:
            raise Problem("sn_budget", 503)
        try:
            raw = exchange(
                self.row["origin"], path, self.token if auth else "", body, min(6, left)
            )
        except RemoteError as error:
            if (
                auth
                and error.code == "sn_expired"
                and self.purpose != "reader"
                and not self.renewed
            ):
                self.token = ""
                self.renewed = True
                return self.send(path, body)
            raise
        self.total += len(raw)
        if self.total > 24 * 1024 * 1024 or monotonic() >= self.deadline:
            raise Problem("sn_budget", 503)
        return raw

    def grant(self, params: dict[str, str]) -> Row:
        cred = keys(self.row).get(self.purpose)
        if not cred:
            raise Problem("sn_credentials", 409)
        data = object_response(
            self.send(
                "/oauth_token.do",
                urlencode(
                    {
                        **params,
                        "client_id": cred["client_id"],
                        "client_secret": cred["secret"],
                    }
                ).encode(),
                auth=False,
            )
        )
        token = data.get("access_token")
        if (
            not isinstance(token, str)
            or not re.fullmatch(r"[a-zA-Z0-9._~+/=-]{8,4096}", token)
            or str(data.get("token_type", "")).lower() != "bearer"
        ):
            raise Problem("sn_protocol", 502)
        self.token = token
        return data

    def call(self, operation: str, **params: object) -> Row:
        request = {
            "installation": str(self.row["id"]),
            "version": VERSION,
            "environment": self.row["environment"],
            **params,
        }
        result = object_response(
            self.send(ROOT + "/" + operation, json.dumps(request).encode())
        ).get("result")
        if not isinstance(result, dict):
            raise Problem("sn_protocol", 502)
        try:
            envelope = Envelope.model_validate(result.get("context"))
        except ValidationError:
            raise Problem("sn_protocol", 502) from None
        if (
            envelope.installation != UUID(str(self.row["id"]))
            or envelope.version != VERSION
            or envelope.instance != self.row["origin"]
            or envelope.environment != self.row["environment"]
        ):
            raise Problem("sn_instance", 409)
        return result
