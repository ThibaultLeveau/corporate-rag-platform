"""Run in separate Linux containers with the same synthetic Pages file."""

import resource
import subprocess
import sys
import time
from pathlib import Path
from statistics import median

deck = Path(sys.argv[2])
reader = sys.argv[1]
if reader == "native":
    from zipfile import ZipFile

    from service.pages import Document
    from service.word_blocks import Figure, ordered
elif reader != "pages2text":
    raise ValueError("Select native or pages2text")


def read():
    if reader == "native":
        with ZipFile(deck) as z:
            chunks = list(ordered(Document(z).read()))
        if deck.stem == "capture":
            assert len(chunks) == 4 and isinstance(chunks[2], Figure)
            assert chunks[2].ordinal == 1 and chunks[2].section == "Support Atlas"
        else:
            assert len(chunks) == 14
            assert chunks[6].body == "Référence INC-0427"
            assert chunks[5].location.path == ["Atlas France", "Escalade"]
            assert (
                chunks[-1].location.address == "B2"
                and chunks[-1].location.value == "12 heures"
            )
    else:
        text = subprocess.run(
            ["pages2text", str(deck)], check=True, timeout=10, capture_output=True
        ).stdout.decode()
        if deck.stem == "capture":
            assert "Support Atlas" in text and "P1 sous" not in text
        else:
            assert "12 heures" in text and "INC-0427" in text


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
