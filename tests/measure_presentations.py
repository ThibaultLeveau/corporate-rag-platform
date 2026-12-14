"""Check OCR and native evidence from the same material across slide formats."""

import base64
import json
import sys
import time
from pathlib import Path
from statistics import median

KINDS = ("pptx", "odp", "ppt", "key")


def fixtures() -> None:
    from tests.slide_capture import sample

    print(
        json.dumps(
            {fmt: base64.b64encode(sample(fmt)).decode("ascii") for fmt in KINDS}
        )
    )


def measure() -> None:
    from service.blocks import Cell, Region
    from service.ingestion import extract

    group = Path("/sys/fs/cgroup")
    files = {
        fmt: base64.b64decode(raw, validate=True)
        for fmt, raw in json.load(sys.stdin).items()
    }
    assert files.keys() == set(KINDS)
    durations: dict[str, list[float]] = {fmt: [] for fmt in KINDS}

    def cpu() -> int:
        for line in (group / "cpu.stat").read_text().splitlines():
            if line.startswith("usage_usec "):
                return int(line.split()[1])
        raise RuntimeError("Missing cgroup usage counter")

    before = cpu()
    for _ in range(5):
        for fmt, raw in files.items():
            start = time.monotonic_ns()
            parts = extract(fmt, raw)
            durations[fmt].append((time.monotonic_ns() - start) / 1e6)
            assert len(parts) == (12 if fmt == "key" else 16)
            assert not any(token in str(parts) for token in ("MASKED", "SECRET"))
            assert all(p.page in {1, 3} for p in parts)
            regions = [p for p in parts if isinstance(p.location, Region)]
            assert len(regions) == 1
            passage = regions[0]
            box = passage.location
            assert isinstance(box, Region)
            assert (passage.page, box.slide, box.block) == (1, 1, 2)
            assert box.right < 0.5 and passage.body == "P1 sous 15 minutes"
            assert [
                (p.location.slide, p.location.block, p.location.address)
                for p in parts
                if isinstance(p.location, Cell) and p.location.value == "149 € HT"
            ] == [(3, 2 if fmt == "key" else 3, "B2")]
    total = [n for series in durations.values() for n in series]
    for name, row in [*durations.items(), ("all", total)]:
        print(
            name,
            len(row),
            "files, median/p95 ms",
            round(median(row), 1),
            round(sorted(row)[(95 * len(row) - 1) // 100], 1),
            "files/s",
            round(len(row) * 1000 / sum(row), 2),
        )
    print(
        "Verified",
        len(total),
        "P1 regions and price cells, CPU ms",
        (cpu() - before) // 1000,
        "peak bytes",
        (group / "memory.peak").read_text().strip(),
    )


if __name__ == "__main__":
    if sys.argv[1:] == ["fixtures"]:
        fixtures()
    else:
        measure()
