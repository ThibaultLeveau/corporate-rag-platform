"""Measure in-memory reads of the synthetic TXT with a chosen checkout."""

import resource
import sys
import time
from pathlib import Path
from statistics import median

from service.extract import parse

data = Path("tests/data/support.txt").read_bytes()
sample = parse("txt", data)
assert "15 minutes" in str(sample) and "45 minutes" in str(sample)
if sys.argv[1:] == ["before"]:
    assert len(sample) == 7 and all(c.location is None for c in sample)
else:
    assert len(sample) == 12 and sample[5].body == "Support P1 sous 15 minutes."
    assert sample[5].model_dump()["location"]["lines"] == {
        "kind": "lines",
        "start": 11,
        "end": 11,
    }
times = []
started = time.process_time()
for _ in range(500):
    begin = time.perf_counter_ns()
    rows = parse("txt", data)
    times.append((time.perf_counter_ns() - begin) / 1000)
    assert rows == sample
cpu = (time.process_time() - started) * 1000
print(
    len(sample),
    round(median(times), 2),
    round(sorted(times)[474], 2),
    round(cpu, 2),
    resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
)
