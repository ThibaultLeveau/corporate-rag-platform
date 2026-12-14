"""Compare static Markdown and the initial plain reader on the same local sample."""

import resource
import sys
import time
from pathlib import Path
from statistics import median

from service.extract import parse

data = Path("tests/data/support.md").read_bytes()
sample = parse("md", data)
assert "15 minutes" in str(sample) and "45 minutes" in str(sample)
if sys.argv[1:] == ["before"]:
    assert len(sample) == 5 and all(c.location is None for c in sample)
    assert all(v in str(sample) for v in ("991", "888", "777", "666", "555"))
else:
    assert len(sample) == 16 and "MASKED" not in str(sample)
    assert sample[5].body == "Support P1 sous 15 minutes."
    assert sample[-1].model_dump()["location"]["lines"]["start"] == 30
times = []
started = time.process_time()
for _ in range(500):
    begin = time.perf_counter_ns()
    rows = parse("md", data)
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
