"""Read bounded mboxrd messages from an uploaded byte string, without opening a mailbox."""

import io
import re
from collections.abc import Iterator
from datetime import datetime

from service import rfc822
from service.correspondence import Envelope

MONTHS = b"Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()
DAYS = b"Mon Tue Wed Thu Fri Sat Sun".split()
ZONE = rb"(?:[A-Za-z]{1,6}|[+-][0-9]{4})"
SEPARATOR = re.compile(
    rb"From [!-~]{1,320} +([A-Z][a-z]{2}) +([A-Z][a-z]{2}) +([0-9]{1,2}) +"
    rb"([0-9]{2}):([0-9]{2})(?::([0-9]{2}))? +(?:"
    + ZONE
    + rb" +)?([0-9]{4})(?: +"
    + ZONE
    + rb")?"
)


def verify(line: bytes) -> None:
    fields = SEPARATOR.fullmatch(line)
    if not fields:
        raise ValueError("invalid_file")
    day, month, date, hour, minute, seconds, year = fields.groups()
    stamp = datetime(
        int(year),
        MONTHS.index(month) + 1,
        int(date),
        int(hour),
        int(minute),
        int(seconds or b"0"),
    )
    if day != DAYS[stamp.weekday()]:
        raise ValueError("invalid_file")


def messages(data: bytes) -> Iterator[Envelope]:
    count = 0
    body = bytearray()
    headers = True
    for line in io.BytesIO(data):
        line = line.removesuffix(b"\n").removesuffix(b"\r")
        if b"\r" in line:
            raise ValueError("invalid_file")
        if line.startswith(b"From "):
            verify(line)
            if count:
                if headers or not body.strip():
                    raise ValueError("invalid_file")
                yield rfc822.read(bytes(body))
                body.clear()
            count += 1
            if count > 100:
                raise ValueError("parser_limit")
            headers = True
            continue
        if not count:
            raise ValueError("invalid_file")
        if headers:
            # mboxcl/mboxcl2 require byte-count framing, not From-line splitting.
            if line.partition(b":")[0].strip().lower() == b"content-length":
                raise ValueError("invalid_file")
            headers = bool(line)
        elif line.startswith(b">") and line.lstrip(b">").startswith(b"From "):
            line = line[1:]
        body.extend(line)
        body.append(10)
    if not count or headers or not body.strip():
        raise ValueError("invalid_file")
    yield rfc822.read(bytes(body))
