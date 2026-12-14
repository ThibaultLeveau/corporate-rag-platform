"""Compare static RTF reads in two separate environments on synthetic files."""

import argparse
import resource
import statistics
import time
from pathlib import Path


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("reader", choices=["native", "striprtf"])
    parser.add_argument("example", choices=["support", "capture"])
    args = parser.parse_args()
    file = Path("tests/data") / (args.example + ".rtf")
    data = file.read_bytes()
    if args.reader == "native":
        from service.rtf import parts
        from service.word_blocks import Figure, ordered
    else:
        from importlib.metadata import version

        from striprtf.striprtf import rtf_to_text

        assert version("striprtf") == "0.0.35"

    def read() -> tuple[str, int]:
        if args.reader == "native":
            evidence = list(ordered(parts(data)))
            return (
                "\n".join(
                    item.body for item in evidence if not isinstance(item, Figure)
                ),
                sum(isinstance(item, Figure) for item in evidence),
            )
        return rtf_to_text(data.decode("ascii")), 0

    result, pictures = read()
    assert "Atlas" in result
    times = []
    start = time.process_time()
    for _ in range(50):
        before = time.perf_counter()
        assert read() == (result, pictures)
        times.append(1000 * (time.perf_counter() - before))
    cpu = 1000 * (time.process_time() - start)
    print(
        args.reader,
        args.example,
        len(data),
        pictures,
        "MASKED" in result,
        "INC-0427" in result,
        round(statistics.median(times), 3),
        round(sorted(times)[47], 3),
        round(cpu, 2),
        resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
    )


if __name__ == "__main__":
    main()
