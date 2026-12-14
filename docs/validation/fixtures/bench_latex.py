"""Compare two passive readers on our own source, timing in-memory reads."""

import resource
import sys
import time
from pathlib import Path
from statistics import median

source = Path("tests/data/support.tex").read_bytes()
if sys.argv[1:] == ["reference"]:
    from pylatexenc.latex2text import LatexNodes2Text

    def read():
        return LatexNodes2Text().latex_to_text(source.decode("utf-8"))

else:
    from service.extract import parse

    def read():
        return parse("tex", source)


sample = read()
durations = []
cpu = time.process_time()
for _ in range(100):
    started = time.perf_counter_ns()
    result = read()
    durations.append((time.perf_counter_ns() - started) / 1e6)
    assert result == sample
total = (time.process_time() - cpu) * 1000
if isinstance(sample, str):
    text = " ".join(sample.split())
    assert "15 minutes" in text and "45 minutes" in text
    assert "MASKED" not in text and "INC-0427" not in text
else:
    assert sample[5].body == "Support P1 sous 15 minutes."
    assert sample[6].body == "Référence INC-0427"
    assert sample[5].model_dump()["location"]["lines"] == {
        "kind": "lines",
        "start": 13,
        "end": 14,
    }
    assert "MASKED" not in str(sample)
print(
    round(median(durations), 3),
    round(sorted(durations)[94], 3),
    round(total, 1),
    resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
)
