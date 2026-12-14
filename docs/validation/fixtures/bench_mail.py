"""Compare old extraction, standard-library content selection and verified mail anchors."""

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


def measure(raw: bytes) -> tuple[int, int]:
    if mode == "stdlib":
        mail = BytesParser(_class=EmailMessage, policy=policy.default).parsebytes(raw)
        assert isinstance(mail, EmailMessage)
        body = mail.get_body(("plain", "html"))
        assert body is not None and "MASKED" not in str(body.get_content())
        files = list(mail.iter_attachments())
        assert len(files) == 2 and files[0].get_filename() == files[1].get_filename()
        return int(str(files[1].get_content()).splitlines()[0] == expected), 0
    values = parse("eml", raw)
    exact = [v for v in values if v.body == expected]
    if not exact:
        return 0, 0
    (item,) = exact
    loc = item.model_dump()["location"]
    origin = loc["mail"]
    return 1, int(
        origin["message"] == 1
        and origin["attachment"] == {"name": "Délais.txt", "number": 2, "format": "txt"}
        and loc["lines"] == {"kind": "lines", "start": 1, "end": 1}
        and all("MASKED" not in str(v) for v in values)
    )


raw = Path("tests/data/support.eml").read_bytes()
target = measure(raw)
assert target == {"before": (0, 0), "current": (1, 1), "stdlib": (1, 0)}[mode], target
samples = []
start = time.process_time()
for _ in range(250):
    before = time.perf_counter_ns()
    assert measure(raw) == target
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
