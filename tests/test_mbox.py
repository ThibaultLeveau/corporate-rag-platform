"""Check message boundaries, aggregate limits and the envelope/body distinction."""

import pytest

from service import ingestion
from service.errors import Problem
from service.extract import parse
from tests.test_word_sources import document

SEP = b"From transport@atlas.example.com Tue Mar 17 08:00:00 2026\n"
PLAIN = b"From: a@example.com\nSubject: Atlas\n\nDelivery\n\n"


def test_repeated_message_metadata_and_filenames_keep_their_own_position() -> None:
    raw = document("mbox")
    items = parse("mbox", raw)
    assert (
        ingestion.extract("mbox", raw)
        == parse("mbox", raw.replace(b"\n", b"\r\n"))
        == items
    )
    assert len(items) == 14
    assert (
        "MASKED" not in str(items)
        and "transport@" not in str(items)
        and "hidden@" not in str(items)
    )
    for i, chunk in enumerate(items):
        loc = chunk.model_dump()["location"]
        info = loc["mail"]
        assert info["message"] == (i // 7) + 1
        assert info["author"] == "Léa Martin <lea@atlas.example.com>"
        assert info["sent"] == "2026-03-17T09:00:00+01:00"
        assert info["subject"] == "Atlas · Permanence"
    assert items[5].body == "Suisse · Support P1 sous 30 minutes."
    assert items[12].body == "France · Support P1 sous 15 minutes."
    assert items[13].body == "INC-0427" and items[6].body == "INC-0008"


def test_remove_one_quote_only_in_escaped_body_lines() -> None:
    raw = SEP + PLAIN + b">From a customer\n\n>>From the archive\n\n" + SEP + PLAIN
    pieces = parse("mbox", raw)
    assert [piece.body for piece in pieces[1:4]] == [
        "Delivery",
        "From a customer",
        ">From the archive",
    ]
    assert (
        pieces[4].location
        and pieces[4].location.mail
        and pieces[4].location.mail.message == 2
    )


@pytest.mark.parametrize(
    "data,reason",
    [
        (PLAIN, "invalid_file"),
        (b"Sorry\n" + SEP + PLAIN, "invalid_file"),
        (SEP + SEP + PLAIN, "invalid_file"),
        (SEP + PLAIN + SEP, "invalid_file"),
        (SEP.replace(b"17", b"43") + PLAIN, "invalid_file"),
        (SEP + b"Content-Length: 9\n" + PLAIN, "invalid_file"),
        (SEP + PLAIN + b"From broken message\nBcc: MASKED\n\ninvalid", "invalid_file"),
        (
            SEP
            + PLAIN
            + SEP
            + b"Subject: Locked\nContent-Type: application/pkcs7-mime\n\nMASKED\n",
            "encrypted",
        ),
        ((SEP + PLAIN) * 101, "parser_limit"),
        ((document("mbox") + b"\n") * 17, "parser_limit"),
        ((SEP + PLAIN + b"word " * 1100 + b"\n\n") * 31, "parser_limit"),
    ],
    ids=[
        "raw",
        "leading",
        "empty",
        "last",
        "date",
        "length",
        "ambiguous",
        "encrypted",
        "count",
        "files",
        "combined",
    ],
)
def test_reject_entire_ambiguous_or_excessive_mailbox(data: bytes, reason: str) -> None:
    with pytest.raises(Problem, match=reason):
        ingestion.extract("mbox", data)


def test_mailbox_renamed_to_eml_is_not_a_single_message() -> None:
    with pytest.raises(Problem, match="invalid_file"):
        ingestion.extract("eml", document("mbox"))
