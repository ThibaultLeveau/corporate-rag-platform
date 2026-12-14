"""Exercise the full isolated reader, including masks and Python startup."""

import resource
import time
from pathlib import Path
from statistics import median

from service.blocks import Region
from service.ingestion import extract

source = Path("/evidence/support.svg").read_bytes()
cost: list[float] = []
for _ in range(20):
    before = time.perf_counter()
    labels = extract("svg", source)
    cost.append((time.perf_counter() - before) * 1000)
    assert len(labels) == 5 and all(c.page == 1 for c in labels)
    assert labels[-1].body == "France · Support P1 sous 15 minutes."
    region = labels[-1].location
    assert isinstance(region, Region) and region.shape == "fr-escalation"
    assert 0.53 < region.left < 0.58 and 0.85 < region.right < 0.94
    assert "SECRET" not in str(labels)

usage = resource.getrusage(resource.RUSAGE_CHILDREN)
print(
    "svg",
    round(median(cost), 2),
    round(sorted(cost)[18], 2),
    round((usage.ru_utime + usage.ru_stime) * 1000, 2),
    usage.ru_maxrss,
)
