"""Independent semantic reference and local reader measurements on fixed data."""

import configparser
import json
import resource
import sys
import time
import tomllib
from pathlib import Path
from statistics import median

mode, fmt = sys.argv[1:]
assert mode in {"before", "current", "reference"}
assert fmt in {"json", "jsonl", "yaml", "yml", "toml", "ini"}
data = Path("tests/data/support." + fmt).read_bytes()
text = data.decode("utf-8")
if mode != "reference":
    from service.extract import parse
elif fmt in ("yaml", "yml"):
    import yaml

    assert yaml.__version__ == "6.0.4"


def reference() -> list[str]:
    if fmt == "ini":
        config = configparser.ConfigParser(interpolation=None)
        config.read_string(text)
        tree = {s: config[s] for s in config.sections()}
    elif fmt == "toml":
        tree = tomllib.loads(text)
    elif fmt == "json":
        tree = json.loads(text)
    elif fmt == "jsonl":
        tree = {}
        for line in text.splitlines():
            tree.update(json.loads(line))
    else:
        tree = yaml.safe_load(text)
    return [
        tree[place][label]
        for place in ("Atlas Belgique", "Atlas France")
        for label in ("Support P1", "Ticket")
    ] + [tree["Systèmes"]["VDD_IO"]]


def read() -> list[str]:
    if mode == "reference":
        return reference()
    chunks = parse(fmt, data)
    if mode == "current":
        loc = chunks[2].model_dump()["location"]
        assert loc["data"]["pointer"] == "/Atlas France/Support P1"
        assert loc["lines"]["start"] == {"json": 7, "jsonl": 2}.get(fmt, 6)
    return [c.body for c in chunks]


sample = read()
expected = ["45 minutes", "INC-0472", "15 minutes", "INC-0427", "3,3 V"]
if mode == "before":
    assert len(sample) == 1 and (
        ("MASKED" in sample[0]) == (fmt not in {"json", "jsonl"})
    )
elif mode == "current":
    assert [
        json.loads(v.split(" = ", 1)[1]) for v in sample
    ] == expected and "MASKED" not in str(sample)
else:
    assert sample == expected
times = []
start = time.process_time()
for _ in range(250):
    begin = time.perf_counter_ns()
    rows = read()
    times.append((time.perf_counter_ns() - begin) / 1000)
    assert rows == sample
cpu = (time.process_time() - start) * 1000
print(
    fmt,
    mode,
    len(sample),
    round(median(times), 2),
    round(sorted(times)[237], 2),
    round(cpu, 2),
    resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
)
