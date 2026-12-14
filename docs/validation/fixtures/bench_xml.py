"""Compare the previous XML walker, static event reader and a fixture-only DOM lookup."""

import resource
import sys
import time
from pathlib import Path
from statistics import median

from defusedxml.minidom import parseString

from service.extract import parse

original = Path("tests/data/support.xml").read_bytes()
mode = sys.argv[1]
assert mode in ("before", "current", "dom")
expected = "France · Support P1 sous 15 minutes."


def inspect(raw: bytes, count: int) -> tuple[int, int, int]:
    if mode == "dom":
        with parseString(raw, forbid_dtd=True) as tree:
            matches = tree.getElementsByTagNameNS("urn:atlas:delai", "delai")
            assert len(matches) == 3 * count
            selected = matches[2::3]
            # Independent verification of the known structure only.
            values = [
                " ".join(
                    f"{x.firstChild.data}{x.childNodes[1].firstChild.data}{x.lastChild.data}".split()
                )
                for x in selected
            ]
            return len(values), values.count(expected), 0
    chunks = parse("xml", raw)
    exact = [c for c in chunks if c.body == expected]
    verified = 0
    for i, chunk in enumerate(exact):
        loc = chunk.model_dump()["location"]
        first = 12 + 13 * i
        verified += int(
            loc["element"]
            == ["support[1]", f"zone[{i * 3 + 3}]", "Q{urn:atlas:delai}delai[1]"]
            and loc["lines"] == {"kind": "lines", "start": first, "end": first + 1}
            and loc["path"] == ["Atlas", "France"]
        )
    if mode == "before":
        assert any("MASKED" in c.body for c in chunks)
    else:
        assert not any("MASKED" in c.body for c in chunks)
    return len(chunks), len(exact), verified


head, tail = original.split(b"  <zone>", 1)
unit, end = tail.split(b"</support>", 1)
for count, iterations in ((1, 250), (100, 15)):
    raw = head + (b"  <zone>" + unit) * count + b"</support>" + end
    measured = inspect(raw, count)
    assert (
        measured[1:]
        == {"before": (0, 0), "dom": (count, 0), "current": (count, count)}[mode]
    )
    samples = []
    start = time.process_time()
    for _ in range(iterations):
        before = time.perf_counter_ns()
        assert inspect(raw, count) == measured
        samples.append((time.perf_counter_ns() - before) / 1000)
    cpu = (time.process_time() - start) * 1000
    print(
        mode,
        count,
        len(raw),
        *measured,
        round(median(samples), 2),
        round(sorted(samples)[int(iterations * 0.95)], 2),
        round(cpu, 2),
        resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
    )
