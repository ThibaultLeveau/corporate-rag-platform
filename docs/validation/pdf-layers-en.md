# PDF text layer checks

## Files and measurement

The [OCR scenario](../../tests/ocr_checks.py) creates two synthetic PDFs with a native heading, a 90° rotated page, a blank page and a final page with a heading, image and incorrect invisible text. Expected readings for pages 2 and 4 are “P1 sous 15 minutes” or “P1 within 15 minutes”, followed by “Atlas Support 24 h”. The image contains 24 h. The invisible layer says 99 h. The final heading is part of the expected text.

In `make check`, inspect the four `Annotated` lines from the Linux worker. They report the document language, page number, Levenshtein distance, expected character count, exact number match, milliseconds, method and match ignoring spaces. Character error rate divides the sum of distances by the total expected length, including spaces. Headings, spaces and numbers remain in the comparison.

## Before and after

On an Apple M5 Pro Mac with arm64 Docker, 4 virtual CPUs and 8,308,359,168 allocated bytes, the same test compares the revision 0029 per-page reader with the revision 0030 reader. Local CPU Tesseract with French and English together. One pass per page per variant. Timings include isolated parser startup, rendering and OCR. The p95 uses the nearest rank.

| Metric across four readings | Before | After |
| --- | ---: | ---: |
| Errors over 74 characters | 24 | 2 |
| Character error rate | 32.43% | 2.70% |
| Readings with all numbers correct | 2/4 | 4/4 |
| Median time | 927 ms | 757 ms |
| p95 | 955 ms | 876 ms |
| Pages per second | 1.08 | 1.32 |

A separate regression case places white, invisible or covered digits beside a visible word. The parser checks ink within each glyph. It now rejects the unreliable line and requires a visual reading. The raw result still has one spacing error on each final page. “24h” becomes “24 h” during review. The French and English [browser flow](../../web/tests/ocr.spec.ts) checks this change, unchanged page timings after approval and opening the upright region on page 2. The [access test](../../tests/test_pdf_layers.py) checks the context sent to the test generator, absence of the hidden number and the effect of revocation.

A separate run of the same flows with local quantized multilingual MiniLM and Tesseract passed in French on desktop and English on mobile. Generation remains deterministic. Both rotated page citations were correct. Peak worker container memory from `memory.peak` after both flows, which also exercise an image and a tiled PDF, reached 1,026,715,648 bytes.

## Limitations

Two documents cannot establish performance on a real collection. The visual check targets hidden glyphs, overlaps and degraded encodings. It cannot verify the meaning of visible text or all font encodings. A warning on a usable version requires review. Existing publications stay unchanged.
