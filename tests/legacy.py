"""Build a mixed organization for the client compiled from the released schema."""

import base64
import os
import time

import httpx2

from tests.corpus import scan
from tests.price_book import workbook
from tests.recovery import sign_in, wait_for_publication


def prepare() -> None:
    base = os.environ["BASE_URL"]
    assert base in {"http://127.0.0.1:18417", "http://127.0.0.1:18521"}
    with httpx2.Client(
        base_url=base + "/api/v1/", timeout=12, trust_env=False
    ) as client:
        org = sign_in(client, "camille", group="legacy.")
        docs = org + "/documents"

        def add(title: str, fmt: str, data: bytes) -> str:
            result = (
                client.post(
                    docs,
                    json={
                        "title": title,
                        "format": fmt,
                        "content": base64.b64encode(data).decode(),
                    },
                )
                .raise_for_status()
                .json()
            )
            return docs + "/" + str(result["id"])

        wait_for_publication(client, add("Catalogue", "xlsx", workbook()), 1)
        client.put(org + "/capture", json={"validation": "scans"}).raise_for_status()
        pending = add("Invoice", "png", scan())
        deadline = time.monotonic() + 25
        while time.monotonic() < deadline:
            data = (
                client.get(pending + "/versions/1/diagnostic").raise_for_status().json()
            )
            if data["state"] == "review":
                break
            assert data["state"] != "failed"
            time.sleep(0.25)
        else:
            raise TimeoutError("Expected a pending scan review")
        client.delete("session").raise_for_status()


if __name__ == "__main__":
    prepare()
