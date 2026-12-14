"""Run from the root with PYTHONPATH=. Only the synthetic PPT is sent to LibreOffice."""

import resource
import subprocess
import sys
import time
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory

from service.blocks import Cell
from service.extract import parse


def usage() -> tuple[float, int]:
    own = resource.getrusage(resource.RUSAGE_SELF)
    child = resource.getrusage(resource.RUSAGE_CHILDREN)
    return (
        own.ru_utime + own.ru_stime + child.ru_utime + child.ru_stime,
        max(own.ru_maxrss, child.ru_maxrss),
    )


def measure(mode: str) -> None:
    assert mode in ("ppt", "odp")
    source = Path("tests/data/atlas.ppt")
    timings: list[float] = []
    with TemporaryDirectory() as directory:
        folder = Path(directory)
        for iteration in range(11):
            if iteration == 1:
                cpu = usage()[0]
            start = time.perf_counter()
            path = source
            if mode == "odp":
                path = folder / "atlas.odp"
                path.unlink(missing_ok=True)
                subprocess.run(
                    [
                        "soffice",
                        "-env:UserInstallation=" + (folder / "profile").as_uri(),
                        "--headless",
                        "--convert-to",
                        "odp",
                        "--outdir",
                        directory,
                        str(source),
                    ],
                    check=True,
                    timeout=45,
                    stdout=subprocess.DEVNULL,
                )
            passages = parse(mode, path.read_bytes())
            assert len(passages) == 15 and "MASKED" not in str(passages)
            cell = passages[-3].location
            assert isinstance(cell, Cell)
            assert (cell.slide, cell.block, cell.address, cell.value) == (
                3,
                3,
                "B2",
                "149 € HT",
            )
            if iteration:
                timings.append(1000 * (time.perf_counter() - start))
        used, peak = usage()
        print(mode, "CPU ms", (used - cpu) * 1000, "median", median(timings))
        print("nearest rank p95", max(timings), "peak RSS", peak)


if __name__ == "__main__":
    measure(sys.argv[1])
