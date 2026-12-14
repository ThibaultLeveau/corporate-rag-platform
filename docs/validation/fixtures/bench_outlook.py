"""Measure selection of one stored file in the synthetic Outlook export."""

import resource
import sys
import time
from pathlib import Path
from statistics import median

from service.extract import parse

expected = "France · Support P1 sous 15 minutes."
mode = sys.argv[1]
assert mode in ("before", "current")


def measure(raw: bytes) -> tuple[int, int]:
    values = parse("msg", raw)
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


raw = Path("tests/data/support.msg").read_bytes()
target = measure(raw)
assert target == {"before": (0, 0), "current": (1, 1)}[mode], target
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
