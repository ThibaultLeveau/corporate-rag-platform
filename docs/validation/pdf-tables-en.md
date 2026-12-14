# Verify a price in the correct PDF table

## Reproduce

On an Apple M5 Pro Mac with 64 GiB and Python 3.12.16, the [column fixture](columns-en.md) generator also creates `tests/data/tables.pdf`. Two builds gave 43,108 bytes with the same SHA-256 `913536f2314f23624c0f6ec315f67bc1eeb43f6ef62841ca17c58cb044155203`. Both pages rendered with pdftoppm have the label T-04. The first page lists 2025 prices and the second 2026 prices. The first grid on each page covers Belgium and the second France. Cell B2 therefore reads 159, 119, 179 and 149 € HT in turn.

```sh
uv run --locked --script docs/validation/fixtures/make_columns.py
for sample in tables columns
do
  PYTHONPATH=. .venv/bin/python docs/validation/fixtures/bench_columns.py "tests/data/$sample.pdf"
done
```

For the baseline, replace the dot in PYTHONPATH with a checkout of #166. Measure each second page in a fresh process following a warm-up read, with the file in memory and OCR off. The 50 reads include rendering and character checks. Throughput excludes startup, database and generation. Peak RSS includes Python and its libraries. No new service dependencies.

| Page and reader | Median / p95 in ms | Pages/s | Total CPU in ms | Peak RSS in bytes |
| --- | --- | --- | --- | --- |
| Prices before | 6.00 / 6.30 | 164.7 | 304.8 | 73,203,712 |
| Prices after | 9.30 / 9.57 | 107.3 | 467.6 | 82,132,992 |
| Columns before | 5.14 / 5.33 | 194.2 | 257.9 | 68,042,752 |
| Columns after | 6.45 / 6.98 | 154.0 | 325.1 | 72,384,512 |

Line detection adds a pixel pass in each direction when three horizontal rules are present. Reader limits apply before binding the cells. All 25 price passages remain present with 18 identified cells on this page, up from zero. The 7 passages and INC-0427 remain unchanged on the two-column sample.

## Inspect the evidence

Run `make check`. In `tests/test_pdf_tables.py`, use the two questions from `tests/test_presentations.py` on Pro France 2026. Recall@5 requiring the exact page, grid, address and value goes from 0/2 to 2/2 in lexical and hybrid search. The target ranks first. The shared corpus stays at 5/6 and 6/6. In `web/tests/pdf-columns.spec.ts`, open the citation and row A2:C2 by keyboard. Check the 12-month term without mixing pages or two attachments of the same article. Check image denial with 404 in preview-only mode and denial of every read after revocation.

A text region crossing a separator, missing label or incomplete grid prevents reliable assignment. Keep the ordinary passage in that case. Check overpainted text, private review and limits on busy graphics separately. These measurements cover two synthetic fixtures and do not predict performance on scans, nested tables or arbitrary page sizes.
