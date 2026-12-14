"""Check heading scope, physical lines and identifiers on fixed DITA examples."""

import resource
import sys
import time
from pathlib import Path
from statistics import median

from service.extract import parse

expected = "France · Support P1 sous 15 minutes."
mode = sys.argv[1]
assert mode in ("before", "current", "dom")


def measure(fmt: str, raw: bytes) -> tuple[int, int]:
    if mode == "dom":
        from defusedxml.minidom import parseString

        # Ignore the synthetic public declaration. No DTD is fetched.
        with parseString(
            raw[raw.index(b"\n<", raw.index(b"<!DOCTYPE")) + 1 :], forbid_dtd=True
        ) as tree:
            matches = [
                x
                for x in tree.getElementsByTagName("*")
                if x.getAttribute("id") == "fr"
            ]
            assert len(matches) == 1
            node = matches[0]
            text = (
                node.getAttribute("navtitle")
                if fmt == "ditamap"
                else f"{node.firstChild.data}{node.childNodes[1].firstChild.data}{node.lastChild.data}"
            )
            return int(text == expected), 0
    values = parse(fmt, raw)
    exact = [v for v in values if v.body == expected]
    if not exact:
        return 0, 0
    (item,) = exact
    loc = item.model_dump()["location"]
    line = 14 if fmt == "dita" else 11
    return 1, int(
        loc.get("dita", {}).get("id") == "fr"
        and loc["lines"] == {"kind": "lines", "start": line, "end": line}
        and loc["path"] == ["Atlas", "France"]
        and all("MASKED" not in v.body for v in values)
    )


for fmt in ("dita", "ditamap"):
    raw = Path("tests/data/support." + fmt).read_bytes()
    target = measure(fmt, raw)
    assert target == {"before": (0, 0), "current": (1, 1), "dom": (1, 0)}[mode], target
    samples = []
    start = time.process_time()
    for _ in range(250):
        before = time.perf_counter_ns()
        assert measure(fmt, raw) == target
        samples.append((time.perf_counter_ns() - before) / 1000)
    cpu = (time.process_time() - start) * 1000
    print(
        mode,
        fmt,
        len(raw),
        *target,
        round(median(samples), 2),
        round(sorted(samples)[237], 2),
        round(cpu, 2),
        resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
    )
