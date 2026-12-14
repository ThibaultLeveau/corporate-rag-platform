"""Compare static readers on the same 17 UTF-8 source files without execution."""

import resource
import sys
import time
from pathlib import Path
from statistics import median

from service.extract import parse

mode = sys.argv[1]
assert mode in ("before", "current", "pygments")
ranges = {
    "py": [6, 7],
    "js": [6, 8],
    "ts": [6, 8],
    "tsx": [6, 8],
    "jsx": [6, 8],
    "sql": [4, 4],
    "java": [7, 9],
    "sh": [6, 8],
    "css": [6, 8],
    "go": [8, 10],
    "rs": [6, 8],
    "c": [6, 8],
    "cpp": [6, 8],
    "h": [6, 8],
    "cs": [7, 9],
    "php": [8, 10],
    "rb": [6, 8],
}
names = {
    "py": "python",
    "js": "javascript",
    "ts": "typescript",
    "tsx": "typescript",
    "jsx": "javascript",
    "sql": "sql",
    "java": "java",
    "sh": "bash",
    "css": "css",
    "go": "go",
    "rs": "rust",
    "c": "c",
    "cpp": "cpp",
    "h": "c",
    "cs": "c_sharp",
    "php": "php",
    "rb": "ruby",
}
files = {ext: Path("tests/data/support." + ext).read_bytes() for ext in ranges}

if mode == "pygments":
    from pygments.lexers import get_lexer_by_name
    from pygments.token import Comment

    lexers = {
        ext: get_lexer_by_name(
            {"tsx": "tsx", "jsx": "jsx", "sh": "bash", "cs": "csharp"}.get(ext, name)
        )
        for ext, name in names.items()
    }


def read(ext: str, data: bytes) -> tuple[bool, bool]:
    if mode == "pygments":
        text = "".join(
            value
            for kind, value in lexers[ext].get_tokens(data.decode())
            if kind not in Comment
        )
        return (
            "MASKED" not in text
            and "https://example.invalid/#etat" in text
            and "INC-0427" in text
        ), False
    chunks = parse(ext, data)
    visible = "\n".join(c.body for c in chunks)
    (hit,) = [c for c in chunks if "INC-0427" in c.body]
    start, end = ranges[ext]
    address = hit.model_dump()["location"]
    symbol = ".support_france::after" if ext == "css" else "support_france"
    correct = (
        address.get("program") == ext
        and address.get("path") == [symbol]
        and address.get("lines") == {"kind": "lines", "start": start, "end": end}
        and "INC-0472" not in hit.body
        and "SYS-0442" not in hit.body
        and "15 minutes" in hit.body
    )
    return (
        "MASKED" not in visible and "https://example.invalid/#etat" in visible,
        correct,
    )


def batch() -> tuple[int, int]:
    result = [read(ext, data) for ext, data in files.items()]
    return sum(visible for visible, _ in result), sum(correct for _, correct in result)


expected = batch()
assert expected == {"before": (0, 0), "current": (17, 17), "pygments": (17, 0)}[mode]
samples = []
begin = time.process_time()
for _ in range(100):
    start_time = time.perf_counter_ns()
    result = batch()
    samples.append((time.perf_counter_ns() - start_time) / 1e6)
    assert result == expected
cpu = (time.process_time() - begin) * 1000
print(
    mode,
    sum(map(len, files.values())),
    *expected,
    round(median(samples), 3),
    round(sorted(samples)[94], 3),
    round(cpu, 2),
    resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
)
