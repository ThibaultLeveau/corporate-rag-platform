"""Read the second page with the checkout selected by PYTHONPATH."""

import resource
import sys
import time
from pathlib import Path
from statistics import median

from service.blocks import CaptureSettings, Cell
from service.pdf_regions import pdf_page


def measure(path: Path) -> None:
    raw = path.read_bytes()
    settings = CaptureSettings(enabled=False)
    page = pdf_page(raw, settings, 2, 0)
    timings = []
    cpu = time.process_time()
    for _ in range(50):
        start = time.perf_counter()
        result = pdf_page(raw, settings, 2, 0)
        timings.append(1000 * (time.perf_counter() - start))
        assert result == page and result.status == "native"
    elapsed = 1000 * (time.process_time() - cpu)
    expected = "France\nSupport P1 sous 15 minutes.\nRéférence INC-0427"
    if path.name == "fields.pdf":
        print(
            "fields",
            sum("field" in (c.model_dump()["location"] or {}) for c in page.chunks),
        )
        assert not any("EXCLUDED" in c.body for c in page.chunks)
        expected = "Délai P1 France / P1 delay\n15 minutes"
    if path.name == "tables.pdf":
        print(
            "Cells",
            sum(isinstance(c.location, Cell) for c in page.chunks),
            "correct price",
            sum(
                isinstance(c.location, Cell)
                and c.location.table == "2"
                and c.location.address == "B2"
                and c.location.value == "149 € HT"
                for c in page.chunks
            ),
        )
        expected = "2 · Pro France · Tarif / Price 2026\n149 € HT"
    print(
        "Passages",
        len(page.chunks),
        "exact",
        sum(c.body == expected for c in page.chunks),
    )
    print("ms median, p95, CPU", median(timings), sorted(timings)[47], elapsed)
    print("pages/s", len(timings) * 1000 / sum(timings))
    print("peak RSS", resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)


if __name__ == "__main__":
    measure(Path(sys.argv[1]))
