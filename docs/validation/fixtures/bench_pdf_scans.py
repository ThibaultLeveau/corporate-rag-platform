"""Compare synthetic PDF price cells in the same isolated Linux OCR worker."""

import re
import resource
import time
from pathlib import Path
from statistics import median

from service import pdf_regions as p
from service.blocks import CaptureSettings, Region

raw = Path("/evidence/scan-tables.pdf").read_bytes()


def distance(a: str, b: str) -> int:
    row = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        new = [i]
        for j, y in enumerate(b, 1):
            new.append(min(row[j] + 1, new[j - 1] + 1, row[j - 1] + (x != y)))
        row = new
    return row[-1]


def cpu() -> float:
    return sum(
        sum(resource.getrusage(k)[0:2])
        for k in (resource.RUSAGE_SELF, resource.RUSAGE_CHILDREN)
    )


start = cpu()
timings = []
for trial in range(5):
    error = chars = correct = nums = digit_count = typed = kept = weak = 0
    with p.open_pdf(raw) as (doc, reader):
        for i in [1, 2]:
            at = time.monotonic()
            page = p.inspect_page(doc, reader, CaptureSettings(), i, i - 1)
            timings.append(round((time.monotonic() - at) * 1000, 1))
            cells = {}
            for c in page.chunks:
                z = c.location
                if not isinstance(z, Region) or z.confidence is None:
                    continue
                for table, y in enumerate((537, 1059), 1):
                    if z.top * 1650 < y or z.bottom * 1650 > y + 324:
                        continue
                    row = int((z.top * 1650 - y) // 108) + 1
                    column = "ABC"[int(z.left * 1860 > 672) + int(z.left * 1860 > 1260)]
                    cells[table, column + str(row)] = c.body
                    grid = getattr(z, "grid", None)
                    if grid:
                        assert grid.table == table and grid.address == column + str(row)
                        typed += 1
                    weak += int(bool(c.uncertain_values) or z.confidence < 80)
            for table, country, price, term in (
                (1, "Belgique", 139 + i * 20, 18),
                (2, "France", 89 + i * 30, 12),
            ):
                expected = [
                    "Offre",
                    f"Tarif / Price {2024 + i}",
                    "Engagement",
                    "Pro " + country,
                    f"{price} € HT",
                    f"{term} mois",
                    "Essentiel " + country,
                    "85 € HT",
                    "6 mois",
                ]
                for addr, target in zip(
                    ("A1", "B1", "C1", "A2", "B2", "C2", "A3", "B3", "C3"),
                    expected,
                    strict=True,
                ):
                    actual = cells.get((table, addr), "")
                    correct += int(actual == target)
                    kept += int(bool(actual))
                    chars += len(target)
                    error += distance(target, actual)
                    if re.search(r"\d", target):
                        digit_count += 1
                        nums += int(
                            re.findall(r"\d+", actual) == re.findall(r"\d+", target)
                        )
    print((trial, correct, kept, typed, weak, error, chars, nums, digit_count))
print(
    timings,
    median(timings),
    max(timings),
    round((cpu() - start) * 1000, 1),
    resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
)
