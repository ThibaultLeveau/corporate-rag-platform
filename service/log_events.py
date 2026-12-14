"""Physical event boundaries for inert, line-oriented application logs."""

import re
from collections.abc import Iterator

from service.blocks import Chunk, Lines
from service.plain_text import Line, lines
from service.segments import MAX_CHARS, clean
from service.word_blocks import Paragraph, ordered

# Keep the original timestamp spelling. This is a conservative boundary,
# never a conversion between local clocks or an interpretation of severity.
HEADER = re.compile(
    r"\[?(?:\d{4}[-/]\d\d[-/]\d\d(?:[ T]|\b)|\d\d:\d\d:\d\d\b|"
    r"<\d{1,3}>|(?:TRACE|DEBUG|INFO|NOTICE|WARN(?:ING)?|ERR(?:OR)?|CRITICAL|FATAL|ALERT|EMERG)\b)",
    re.IGNORECASE,
)
UNSAFE = re.compile(
    r"[\x80-\x9f\u061c\u200b\u200e\u200f\u2028-\u202e\u2066-\u2069\ufeff]"
)


def events(raw: str) -> Iterator[Paragraph]:
    if len(raw) > 2 * MAX_CHARS:
        raise ValueError("parser_limit")
    if raw.lstrip().startswith(
        ("%PDF-", "%!PS-Adobe-", "{\\rtf", "<!DOCTYPE", "<html", "PK\x03\x04")
    ) or UNSAFE.search(raw):
        raise ValueError("invalid_file")
    first: Line | None = None
    last: Line | None = None
    for row in lines(raw):
        content = clean(row.value).strip()
        if row.number > 50000:
            raise ValueError("parser_limit")
        # Only attach indented continuations. A blank line or a recognizable
        # new header always closes the previous event, even at the same time.
        if (
            not content
            or not row.value.startswith((" ", "\t"))
            or HEADER.match(content)
        ):
            if first and last:
                yield Paragraph(
                    raw[first.start : last.end],
                    "event",
                    lines=Lines(start=first.number, end=last.number),
                )
            first = last = None
        if content:
            first = first or row
            last = row
    if first and last:
        yield Paragraph(
            raw[first.start : last.end],
            "event",
            lines=Lines(start=first.number, end=last.number),
        )


def chunks(raw: str) -> Iterator[Chunk]:
    for item in ordered(events(raw)):
        assert isinstance(item, Chunk)
        yield item
