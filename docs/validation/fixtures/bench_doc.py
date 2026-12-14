"""Compare static DOC reads on synthetic fixtures with macOS textutil."""

import argparse
import resource
import statistics
import subprocess
import time
from pathlib import Path


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("reader", choices=["native", "textutil"])
    parser.add_argument("example", choices=["support", "capture"])
    args = parser.parse_args()
    file = Path("tests/data") / (args.example + ".doc")
    data = file.read_bytes()
    if args.reader == "native":
        from service.doc_story import parts
        from service.word_blocks import Figure, ordered

    def read() -> tuple[str, int]:
        if args.reader == "native":
            evidence = list(ordered(parts(data)))
            return (
                "\n".join(
                    item.body for item in evidence if not isinstance(item, Figure)
                ),
                sum(isinstance(item, Figure) for item in evidence),
            )
        return subprocess.run(
            [
                "/usr/bin/textutil",
                "-format",
                "doc",
                "-convert",
                "txt",
                "-stdout",
                "-stdin",
            ],
            input=data,
            capture_output=True,
            check=True,
            timeout=5,
        ).stdout.decode("utf-8"), 0

    result, pictures = read()
    assert "Atlas" in result
    times = []

    def cpu() -> float:
        child = resource.getrusage(resource.RUSAGE_CHILDREN)
        return time.process_time() + child.ru_utime + child.ru_stime

    start = cpu()
    for _ in range(50):
        before = time.perf_counter()
        assert read() == (result, pictures)
        times.append(1000 * (time.perf_counter() - before))
    used = 1000 * (cpu() - start)
    print(
        args.reader,
        args.example,
        len(data),
        pictures,
        "MASKED" in result,
        "INC-0427" in result,
        round(statistics.median(times), 3),
        round(sorted(times)[47], 3),
        round(used, 2),
        resource.getrusage(
            resource.RUSAGE_SELF
            if args.reader == "native"
            else resource.RUSAGE_CHILDREN
        ).ru_maxrss,
    )


if __name__ == "__main__":
    main()
