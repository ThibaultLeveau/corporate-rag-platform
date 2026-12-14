"""An unread attachment makes an otherwise useful message a partial extraction."""

from email.message import EmailMessage

import pytest
from fastapi.testclient import TestClient

from service import embeddings
from tests import fixtures
from tests.test_access import add, organization
from tests.test_article_attachments import BINARY, key, reserve
from tests.test_articles import start
from tests.test_knowledge import drain, publish


def incomplete() -> bytes:
    mail = EmailMessage()
    mail["Subject"] = "Atlas schedule"
    mail.set_content(
        "The earlier estimate is 99 minutes. Read the updated rates in the attachment."
    )
    mail.add_attachment(
        b"%PDF-unreadable", maintype="application", subtype="pdf", filename="Prices.pdf"
    )
    return mail.as_bytes()


def test_mail_with_an_unreadable_part_requires_explicit_review(
    operator: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(embeddings, "remote", fixtures.vectors)
    owner, org = organization(operator)
    peer = add(owner, org)
    doc = org + "/documents/" + publish(owner, org, "Atlas", incomplete(), "eml")
    drain()
    record = owner.get(doc).raise_for_status().json()
    assert record["published"] is None
    assert record["latest"]["details"]["state"] == "review"
    url = doc + "/versions/1/review"
    values = owner.get(url).raise_for_status().json()
    skipped = values["items"][0]["chunk"]["location"]["mail"]["skipped"]
    assert skipped == [{"number": 1, "reason": "invalid_file"}]
    # The file belongs to the reader's audience, the review does not.
    assert peer.get(url).status_code == 403
    outside, other = organization(operator, "Orion")
    assert outside.get(url.replace(org, other)).status_code == 404
    assert (
        not peer.post(org + "/search", json={"question": "Atlas schedule"})
        .raise_for_status()
        .json()
    )
    decision = {"revision": values["revision"], "action": "approve"}
    assert peer.post(url, json=decision).status_code == 403
    assert outside.post(url.replace(org, other), json=decision).status_code == 404
    owner.post(url, json=decision).raise_for_status()
    drain()
    sources = peer.get(doc + "/passages").raise_for_status().json()
    assert any("99 minutes" in item["body"] for item in sources)
    assert all(item["location"]["mail"]["skipped"] == skipped for item in sources)
    assert "Prices.pdf" not in str(sources)


def test_partial_message_cannot_publish_through_an_article(
    operator: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(embeddings, "remote", fixtures.vectors)
    owner, org = organization(operator)
    draft = start(owner, org, markdown="Schedule")
    data = incomplete()
    slot = reserve(owner, draft, data, "Schedule.eml")
    owner.put(
        slot + "/file?revision=2", content=data, headers=BINARY
    ).raise_for_status()
    drain()
    assert owner.get(slot).raise_for_status().json()["state"] == "review"
    decision = {"revision": 2}
    assert owner.post(draft + "/publish", json=decision).status_code == 409
    owner.post(slot + "/approve", json=decision, headers=key()).raise_for_status()
    published = owner.post(draft + "/publish", json=decision).raise_for_status().json()
    drain()
    assert owner.get(org + "/documents/" + published["id"]).json()["published"] == 1
