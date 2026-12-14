"""Measure one known diagram fixture at a time through the isolated reader."""

import resource
import sys
import time
from pathlib import Path
from statistics import median

from service.blocks import Region
from service.ingestion import extract

name = sys.argv[1] if len(sys.argv) > 1 else "support.svg"
settings = {
    "support.svg": (5, 1, "fr-escalation"),
    "support.drawio": (8, 2, "response"),
    "compact.drawio": (8, 2, "response"),
    "support.vsdx": (6, 2, "5"),
}
expected, page, shape = settings[name]
source = Path("/evidence", name).read_bytes()
fmt = name.split(".")[-1]
cost: list[float] = []
for _ in range(20):
    before = time.perf_counter()
    labels = extract(fmt, source)
    cost.append((time.perf_counter() - before) * 1000)
    assert len(labels) == expected and labels[-1].page == page
    assert labels[-1].body == "France · Support P1 sous 15 minutes."
    region = labels[-1].location
    assert isinstance(region, Region) and region.shape == shape
    if fmt == "svg":
        assert 0.53 < region.left < 0.58 and 0.85 < region.right < 0.94
    else:
        other = labels[expected // 2 - 1]
        assert other.page == 1 and "45 minutes" in other.body
        assert 0.48 < region.left < 0.54 and 0.86 < region.right < 0.94
    assert "SECRET" not in str(labels)

usage = resource.getrusage(resource.RUSAGE_CHILDREN)
print(
    name,
    round(median(cost), 2),
    round(sorted(cost)[18], 2),
    round((usage.ru_utime + usage.ru_stime) * 1000, 2),
    usage.ru_maxrss,
)
