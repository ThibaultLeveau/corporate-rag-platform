# Reading degraded scans

## Sample and reproduction

The [OCR scenario](../../tests/ocr_checks.py) draws “P1 sous 15 minutes” and “P1 within 15 minutes” on a 1,400 × 320 pixel image. For each language it produces a clean PNG, a faint PNG, a faint PDF rotated 90°, a noisy PNG skewed 3°, a noisy PDF and a faint, noisy PNG. The faint text spans grayscale values 242 to 255. Noise adds 2% black dots with a fixed seed.

Run `make check`. The twelve `DEGRADED` lines show language, variant, angle, format, status, edit count and milliseconds. `SCORES` gives the totals. To compare with the previous reader, run the same scenario with `measure_degraded(check=False)` on the previous worker. This parameter allows measuring errors before correction. CI requires the expected text, both numbers, methods and locations. Levenshtein distance covers the entire transcript including spaces. Both numbers on a page count as correct when the full numeric sequence matches.

## Measurements

Apple M5 Pro Mac, arm64 Docker, 4 vCPUs and 8,308,359,168 allocated bytes. Local CPU Tesseract with French and English. One run per reader in a fresh container. Timing includes isolated parsing, rendering and recognition. The p95 is the maximum of these twelve observations. Peak memory comes from the worker control group's `memory.peak`.

| Measure | Before | With adjustments |
| --- | ---: | ---: |
| Edits over 228 characters | 194 | 0 |
| Character error rate | 85.09% | 0% |
| Exact numeric sequences | 2/12 | 12/12 |
| Faint pages mistaken for blank | 4 | 0 |
| Median | 372 ms | 291 ms |
| p95 | 603 ms | 584 ms |
| Total time | 4,580 ms | 4,091 ms |
| Throughput | 2.62 pages/s | 2.93 pages/s |
| Peak memory | 148,549,632 bytes | 148,897,792 bytes |

## Verification and limitations

The page check also tests reading direction and coordinates mapped back to the original. A separate set of thirteen clean image pages has zero errors over 240 characters. In the [browser flow](../../web/tests/values.spec.ts), the contributor compares the views and approves. A question limited to this file cites the correct page with 15 minutes. The other session without access receives a denial for both views. The flow also runs with local MiniLM and test generation.

All 61 targeted tests pass before and after. On six reference questions, lexical Recall@5 remains 5/6 and hybrid remains 6/6 with test models. The corrected scan, titles and sections, technical identifier, tagged PDF page and citation still score 1 on their respective checks.

These synthetic examples do not represent handwriting, charts, complex backgrounds or optical defects. Noise reduction can erase punctuation. Review is required after adjustment. Variation in time and memory over twelve pages is insufficient for VPS sizing.
