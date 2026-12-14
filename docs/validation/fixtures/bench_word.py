"""Measure isolated Word extraction on each packaged, synthetic document."""

import resource
import sys
import time
from pathlib import Path
from statistics import median

from pydantic import TypeAdapter

from service import parsers
from service.blocks import CaptureSettings, Cell, Chunk, Section


def benchmark(fmt: str) -> None:
    if fmt not in {"docx", "odt"}:
        raise ValueError("Expected docx or odt")
    data = Path("tests/data/support." + fmt).read_bytes()
    adapter = TypeAdapter(list[Chunk])
    policy = CaptureSettings(enabled=False)
    times = []
    for _ in range(20):
        begin = time.perf_counter_ns()
        chunks = parsers.run(fmt, data, policy, adapter)
        times.append((time.perf_counter_ns() - begin) / 1_000_000)
        assert len(chunks) == 14 and "MASKED" not in str(chunks)
        assert chunks[5].body == "Support P1 sous 15 minutes."
        anchor = chunks[5].location
        assert (
            isinstance(anchor, Section)
            and anchor.heading == 5
            and anchor.path == ["Atlas France", "Escalade"]
        )
        assert chunks[6].body == "Référence INC-0427"
        cell = chunks[-1].location
        assert (
            isinstance(cell, Cell)
            and cell.address == "B2"
            and cell.value == "12 heures"
        )
    usage = resource.getrusage(resource.RUSAGE_CHILDREN)
    print(
        fmt,
        len(data),
        len(times),
        round(median(times), 1),
        round(sorted(times)[18], 1),
        round(1000 * (usage.ru_utime + usage.ru_stime), 1),
        usage.ru_maxrss,
    )


if __name__ == "__main__":
    benchmark(sys.argv[1])
