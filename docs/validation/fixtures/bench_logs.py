"""Measure event precision and cost with equal timestamps and mixed line endings."""

import resource
import sys
import time
from pathlib import Path
from statistics import median

from service.extract import parse

mode = sys.argv[1]
assert mode in ("before", "current")
data = Path("tests/data/support.log").read_bytes()
event = "2026-03-16T08:12:07Z INFO INC-0427 France\n  Support P1 sous 15 minutes.\n  Équipe de Lyon"
for count, n in ((1, 250), (100, 25)):
    raw = (data + data.replace(b"\n", b"\r\n")) * (count // 2) if count > 1 else data
    sample = parse("log", raw)
    exact = sum(c.body == event for c in sample)
    if mode == "before":
        assert exact == 0 and any(
            "INC-0427" in p.body and "INC-0472" in p.body for p in sample
        )
    else:
        assert len(sample) == 3 * count and exact == count
        for i in range(count):
            entry = sample[3 * i + 1].model_dump()["location"]
            assert entry["block"] == 3 * i + 2 and entry["lines"] == {
                "kind": "lines",
                "start": 8 * i + 5,
                "end": 8 * i + 7,
            }
    times = []
    start = time.process_time()
    for _ in range(n):
        begin = time.perf_counter_ns()
        chunks = parse("log", raw)
        times.append((time.perf_counter_ns() - begin) / 1000)
        assert len(chunks) == len(sample)
    cpu = (time.process_time() - start) * 1000
    print(
        mode,
        count,
        len(raw),
        len(sample),
        exact,
        round(median(times), 2),
        round(sorted(times)[int(n * 0.95)], 2),
        round(cpu, 2),
        resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
    )
