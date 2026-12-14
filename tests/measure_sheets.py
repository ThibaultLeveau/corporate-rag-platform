"""Check physical spreadsheet locations in a dedicated worker cgroup."""

import base64
import json
import sys
import time
from pathlib import Path
from statistics import median


def fixtures() -> None:
    from tests import excel, office, price_book, xlsb

    print(
        json.dumps(
            {
                fmt: base64.b64encode(data).decode("ascii")
                for fmt, data in {
                    "xlsx": price_book.workbook(),
                    "xlsb": xlsb.workbook(),
                    "numbers": Path(__file__)
                    .with_name("data")
                    .joinpath("atlas.numbers")
                    .read_bytes(),
                    "xls": excel.binary(),
                    "ods": office.odf("ods"),
                    "csv": b"Items,Values\nAtlas,15 minutes",
                    "tsv": b"Items\tValues\nAtlas\t15 minutes",
                }.items()
            }
        )
    )


def measure() -> None:
    from service.blocks import Cell
    from service.ingestion import extract

    expected = {
        "xlsx": ("Tarifs 2026", "D12", "149 € HT"),
        "xlsb": ("Tarifs 2026", "D12", "149 € HT"),
        "numbers": ("Tarifs 2026", "D12", "149 €"),
        "xls": ("Atlas", "B2", "15 %"),
        "ods": ("Atlas", "AA5", "Atlas"),
        "csv": (None, "B2", "15 minutes"),
        "tsv": (None, "B2", "15 minutes"),
    }
    files = {
        fmt: base64.b64decode(raw, validate=True)
        for fmt, raw in json.load(sys.stdin).items()
    }
    assert files.keys() == expected.keys()
    times = []
    group = Path("/sys/fs/cgroup")

    def cpu() -> int:
        for line in (group / "cpu.stat").read_text().splitlines():
            if line.startswith("usage_usec "):
                return int(line.split()[1])
        raise RuntimeError("Missing cgroup usage counter")

    before = cpu()
    for _ in range(5):
        for fmt, data in files.items():
            started = time.monotonic_ns()
            parts = extract(fmt, data)
            times.append((time.monotonic_ns() - started) / 1e6)
            matches = [
                p
                for p in parts
                if isinstance(p.location, Cell)
                and (fmt != "numbers" or p.location.table == "France")
                and (p.location.sheet, p.location.address, p.location.value)
                == expected[fmt]
            ]
            assert len(matches) == 1 and "MASKED" not in str(parts)
    print(
        "Verified",
        len(times),
        "locations",
        "median/p95 ms",
        round(median(times), 1),
        round(sorted(times)[(95 * len(times) - 1) // 100], 1),
        "files/s",
        round(len(times) * 1000 / sum(times), 2),
        "CPU ms",
        (cpu() - before) // 1000,
        "peak bytes",
        (group / "memory.peak").read_text().strip(),
    )


if __name__ == "__main__":
    if sys.argv[1:] == ["fixtures"]:
        fixtures()
    else:
        measure()
