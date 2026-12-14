"""Run in separate Linux containers with the same synthetic Keynote file."""

import resource
import subprocess
import sys
import time
from pathlib import Path
from statistics import median

deck = Path(sys.argv[2])
reader = sys.argv[1]
if reader == "native":
    from service.extract import parse
elif reader != "key2text":
    raise ValueError("Select native or key2text")


def read():
    if reader == "native":
        chunks = parse("key", deck.read_bytes())
        assert len(chunks) == 10
        target = chunks[5].location
        assert target is not None and target.kind == "cell"
        assert (target.slide, target.block, target.address, target.value) == (
            2,
            2,
            "B2",
            "149 € HT",
        )
        assert "MASKED" not in str(chunks)
    else:
        text = subprocess.run(
            ["key2text", str(deck)], check=True, timeout=10, capture_output=True
        ).stdout.decode()
        assert "149 € HT" in text
        assert "MASKED-SLIDE" in text and "MASKED-NOTE" in text


def cpu():
    child = resource.getrusage(resource.RUSAGE_CHILDREN)
    return time.process_time() + child.ru_utime + child.ru_stime


read()
durations = []
initial = cpu()
for _ in range(50):
    start = time.perf_counter()
    read()
    durations.append((time.perf_counter() - start) * 1000)
elapsed = cpu() - initial
print(
    reader,
    "CPU ms",
    round(elapsed * 1000, 1),
    "p50/p95 ms",
    round(median(durations), 2),
    round(sorted(durations)[47], 2),
    "peak bytes",
    Path("/sys/fs/cgroup/memory.peak").read_text().strip(),
)
