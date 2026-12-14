# Verify prices in a scanned PDF

## Two readings of the same printed material

The [grid generator](pdf-tables-en.md) also produces `tests/data/scan-tables.pdf`, 133,280 bytes, SHA-256 `cc41f25fda127190be346f5d694905c77159360067f77e4dd7cdd3bb3f0fe832`. Physical page 1 is a single image. Page 2 retains a native title band. The four nine-cell grids reproduce the Belgian and French plans. Inspect both pages with `pdftoppm -png`.

```sh
uv run --locked --script docs/validation/fixtures/make_columns.py
docker build -t local-pdf-grid-test .
docker run --rm --network none --read-only --memory=768m --cpus=1 --pids-limit=100 \
  -v "$PWD/tests/data:/evidence:ro" -i local-pdf-grid-test \
  python - < docs/validation/fixtures/bench_pdf_scans.py
```

## Quality and cost

The script compares each cell with its expected transcript using its physical position. It counts character edits including spaces and separately compares digit sequences. Timings cover PDFium processing and local OCR on an already open file. Five readings of two pages in a Linux arm64 worker with French and English Tesseract 5.5 on an Apple M5 Pro Mac with 64 GiB. For the baseline, also mount the `service` directory from the #169 forms revision read-only on `/app/service` with the same input and script.

| Measure | Before | With rules removed |
| --- | ---: | ---: |
| Cells with text and address | 0/36 | 36/36 |
| Exact cells | 0/36 | 35/36 |
| Character errors | 356/356 | 1/356 |
| Exact numeric values | 0/20 | 20/20 |
| Median per page | 233.3 ms | 304.0 ms |
| p95 per page, nearest rank | 259.7 ms | 334.9 ms |
| CPU including child processes, ten pages | 2,325.4 ms | 3,037.6 ms |
| Python reader peak resident memory | 81,760 KiB | 81,404 KiB |

Counts were identical on all five readings. One space is missing between 179 and € in table 1 on page 2. Two cells have a low score or flagged value. Check the currency and save the correction before approval. This test does not estimate quality for tilted photos or degraded documents. Skewed lines, empty or multiline cells and rules touching text may prevent cell addressing.

## Evidence and denials

Run `make check`. In `tests/test_pdf_tables.py`, ask both Pro France 2026 price questions with deterministic OCR. Exact-cell Recall@5 rises from 0/2 to 2/2 in lexical and hybrid search. The target ranks first in both languages. The worker test and `web/tests/pdf-columns.spec.ts` use the real OCR engine. Check passage 44, row A2:C2 and the 12-month term. In `tests/test_scan_tables.py`, check correction, reopening, restoration and attachment isolation. Forbidden documents, withdrawn versions and protected original regions must remain inaccessible.
