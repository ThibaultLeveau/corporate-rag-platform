"""Report timing and fidelity for one static publication per process."""

import resource
import sys
import time
from pathlib import Path
from statistics import median

from service.extract import parse

fmt = sys.argv[1]
assert fmt in {"html", "htm", "xhtml", "epub"}
data = Path("tests/data/support." + fmt).read_bytes()
sample = parse(fmt, data)
count = 2 if fmt == "epub" else 1
assert "15 minutes" in str(sample) and "45 minutes" in str(sample)
if sys.argv[2:] == ["before"]:
    assert len(sample) == count * 5 and all(c.location is None for c in sample)
    assert all(
        "MASKED " + v in str(sample) for v in ("888", "777", "666", "555", "444")
    )
else:
    assert len(sample) == count * 17 and "MASKED" not in str(sample)
    assert sample[-12].body == "Support P1 sous 15 minutes."
    assert sample[-12].model_dump()["location"]["lines"]["start"] == 11
    assert sample[-4].model_dump()["location"]["address"] == "B2"
    assert sample[-4].model_dump()["location"]["lines"]["start"] == 22
    if fmt == "epub":
        assert sample[-12].model_dump()["location"]["chapter"] == 2

times = []
started = time.process_time()
for _ in range(250):
    begin = time.perf_counter_ns()
    rows = parse(fmt, data)
    times.append((time.perf_counter_ns() - begin) / 1000)
    assert rows == sample
cpu = (time.process_time() - started) * 1000
print(
    fmt,
    len(sample),
    round(median(times), 2),
    round(sorted(times)[237], 2),
    round(cpu, 2),
    resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
)
