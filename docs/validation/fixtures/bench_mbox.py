"""Compare message boundaries and attachment order on a fixed synthetic mbox."""

import io
import mailbox
import resource
import sys
import time
from email import policy
from email.message import EmailMessage
from email.parser import BytesParser
from pathlib import Path
from statistics import median

from service.extract import parse

expected = "France · Support P1 sous 15 minutes."
mode = sys.argv[1]
assert mode in ("before", "current", "stdlib")
sample = Path("tests/data/support.mbox")
raw = sample.read_bytes()


def measure() -> tuple[int, int]:
    if mode == "stdlib":
        archive = mailbox.mbox(str(sample), create=False)
        try:
            assert len(archive) == 2
            parser = BytesParser(_class=EmailMessage, policy=policy.default)
            notes = [
                parser.parse(io.BytesIO(archive.get_bytes(key)))
                for key in archive.iterkeys()
            ]
            targets = []
            for note in notes:
                assert isinstance(note, EmailMessage)
                attachments = list(note.iter_attachments())
                assert (
                    len(attachments) == 2
                    and attachments[1].get_filename() == "Délais.txt"
                )
                targets.append(str(attachments[1].get_content()).splitlines()[0])
            return int(targets == ["Suisse · Support P1 sous 30 minutes.", expected]), 0
        finally:
            archive.close()
    try:
        values = parse("mbox", raw)
    except ValueError:
        if mode == "before":
            return 0, 0
        raise
    exact = [v for v in values if v.body == expected]
    (item,) = exact
    loc = item.model_dump()["location"]
    origin = loc["mail"]
    return 1, int(
        origin["message"] == 2
        and origin["attachment"] == {"name": "Délais.txt", "number": 2, "format": "txt"}
        and loc["lines"] == {"kind": "lines", "start": 1, "end": 1}
        and all("MASKED" not in str(v) and "transport@" not in str(v) for v in values)
    )


target = measure()
assert target == {"before": (0, 0), "current": (1, 1), "stdlib": (1, 0)}[mode], target
samples = []
start = time.process_time()
for _ in range(250):
    before = time.perf_counter_ns()
    assert measure() == target
    samples.append((time.perf_counter_ns() - before) / 1000)
cpu = (time.process_time() - start) * 1000
print(
    mode,
    len(raw),
    *target,
    round(median(samples), 2),
    round(sorted(samples)[237], 2),
    round(cpu, 2),
    resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
)
