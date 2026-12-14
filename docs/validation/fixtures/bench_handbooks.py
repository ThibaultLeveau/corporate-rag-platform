"""Run one reader on one local handbook fixture, in memory, without network."""

import resource
import sys
import time
from pathlib import Path
from statistics import median

mode, fmt = sys.argv[1:]
assert mode in {"before", "current", "docutils"}
assert fmt in {"adoc", "asciidoc", "rst"}
data = Path("tests/data/support." + fmt).read_bytes()
if mode == "docutils":
    import docutils
    from docutils import nodes
    from docutils.core import publish_doctree

    assert docutils.__version__ == "0.23.1" and fmt == "rst"
else:
    from service.extract import parse


def read() -> list[str]:
    if mode == "docutils":
        tree = publish_doctree(
            data,
            settings_overrides={
                "file_insertion_enabled": False,
                "raw_enabled": False,
                "halt_level": 2,
                "input_encoding": "utf-8",
                "syntax_highlight": "none",
            },
        )
        # A plain tree.astext() includes author comments and parser notices.
        # Extract only paragraph, title and literal nodes visible in the book.
        text = []
        for item in tree.findall():
            if isinstance(
                item, (nodes.title, nodes.literal_block, nodes.paragraph)
            ) and not isinstance(item.parent, nodes.system_message):
                text.append(item.astext())
        assert any(p.line == 15 for p in tree.findall(nodes.paragraph))
        assert sum(p.line == 30 for p in tree.findall(nodes.paragraph)) == 2
        return text
    chunks = parse(fmt, data)
    if mode == "current":
        assert chunks[5].model_dump()["location"]["lines"]["start"] == (
            15 if fmt == "rst" else 14
        )
        assert chunks[13].model_dump()["location"]["address"] == "B2"
        assert chunks[13].model_dump()["location"]["lines"]["start"] == 30
    return [c.body for c in chunks]


sample = read()
if mode == "before":
    assert "MASKED" in str(sample) and "example.invalid" in str(sample)
else:
    assert "MASKED" not in str(sample) and "example.invalid" not in str(sample)
    assert len(sample) == 16 and sample[5:7] == [
        "Support P1 sous 15 minutes.",
        "Référence INC-0427",
    ]
    assert "12 heures" in sample[13]
times = []
started = time.process_time()
for _ in range(250):
    begin = time.perf_counter_ns()
    rows = read()
    times.append((time.perf_counter_ns() - begin) / 1000)
    assert rows == sample
cpu = (time.process_time() - started) * 1000
print(
    mode,
    fmt,
    len(sample),
    round(median(times), 2),
    round(sorted(times)[237], 2),
    round(cpu, 2),
    resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
)
