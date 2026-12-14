"""Walkthroughs are restricted to synthetic users and loopback test stacks."""

from unittest.mock import patch

import httpx2
import pytest

from examples.sandbox import Invitation, expect, read, workspace


@pytest.mark.parametrize(
    ("base", "account"),
    [
        ("https://example.com", "operator@example.com"),
        ("http://127.0.0.1:8417", "operator@example.com"),
        ("http://127.0.0.1:18417@example.com", "operator@example.com"),
        ("http://127.0.0.1:18521", "member@example.com"),
    ],
)
def test_examples_refuse_other_services_and_accounts(
    base: str, account: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("BASE_URL", base)
    monkeypatch.setenv("EMAIL", account)
    with (
        patch.object(httpx2, "Client") as client,
        pytest.raises(SystemExit),
        workspace(),
    ):
        pytest.fail("A non-test workspace was opened")
    client.assert_not_called()


def test_example_errors_hide_response_content() -> None:
    for status in (200, 409):
        response = httpx2.Response(status, json={"token": "synthetic-private-value"})
        with pytest.raises(RuntimeError) as failure:
            read(Invitation, response)
        assert "synthetic-private-value" not in str(failure.value)
    with pytest.raises(RuntimeError):
        expect(httpx2.Response(302, headers={"Location": "https://example.com"}))
