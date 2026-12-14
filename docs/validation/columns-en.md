# Check PDF columns and page labels

## Reference file

The synthetic `tests/data/columns.pdf` file is 43,678 bytes. Physical pages 1 and 2 have labels i and A-12. Page 2 draws two procedures by interleaving their lines beneath a shared heading. Belgium on the left has 45 minutes and code INC-0472. France on the right has 15 minutes and code INC-0427. A footer runs across the gutter.

CI uses the checked-in file. To regenerate it on an arm64 Mac with Python 3.12.16, run these commands from the repository root. ReportLab 4.4.9 draws the document, Pillow generates the sRGB profile and pypdf writes the labels and metadata. The locked script and validator remain outside the service. The [Bitstream Vera font license](fixtures/vera-license.txt) accompanies the embedded subsets.

```sh
uv run --locked --script docs/validation/fixtures/make_columns.py
docker run --rm --network none --cpus=1 --memory=768m --pids-limit=100 \
  -v "$PWD/tests/data:/evidence:ro" \
  ghcr.io/verapdf/cli@sha256:01c91e29779e26f387c58c281240d0e0188e398855c7802f4c8e9c593e9f45c8 \
  --flavour 2b --format text /evidence/columns.pdf
PYTHONPATH=. .venv/bin/python docs/validation/fixtures/bench_columns.py tests/data/columns.pdf
```

Two identical builds produced SHA-256 `c9895d2f216f2914be3967329d591a7e8833f134d4cc8b1ee2aaea4e83509ff2`. [veraPDF CLI](https://docs.verapdf.org/cli/validation/) 1.31.258 confirmed PDF/A-2b using automatic detection and the explicit profile. Both pages were inspected visually with `pdftoppm -r 85 -png tests/data/columns.pdf /tmp/columns`. The service makes no certification claim about uploaded files.

## Retrieval and reading

1. Run `make check`. In `tests/test_pdf_columns.py`, ask for the France P1 support delay in both languages and search for INC-0427. Previously one passage contained both times and codes. Now the exact passage contains the country, response time and French reference. Across these three distinct queries, Recall@5 for this passage changes from 0/3 to 3/3 in lexical and hybrid search. A strongly matching sibling-team document remains absent. Also check denials in preview-only mode and after revocation.
2. With identical vectors from ten competing procedures, hybrid ranks depended on UUIDs. In the run before correcting tie resolution, the French passage ranked fifth in both languages. At equal distance, lexical rank within the same authorized candidates now puts it first. Fusion weights are unchanged.
3. In `tests/ocr_checks.py`, check both codes and times after forced recognition. On the arm64 Linux worker, an isolated read of page 2 took 237 ms with native text and 507 ms with French and English Tesseract. All seven native blocks or fifteen OCR lines keep their page label. Each OCR line remains independently editable. Peak container memory for both reads was 247,603,200 bytes.
4. In `web/tests/pdf-columns.spec.ts`, open the citation by keyboard. Check physical page 2, label A-12 and column 2. The highlighted region must exclude the Belgian response time. The downloaded original must be byte-identical.

## Cost comparison

On an Apple M5 Pro Mac, run the final command with PYTHONPATH pointing first to the preceding revision and then to this one. The script runs a warm-up and fifty in-memory reads of page 2 in a fresh process for each revision. Times exclude startup, OCR and embeddings. The p95 is the 48th sorted time. Peak resident memory includes startup.

| Reader | Exact passages | Median ms | p95 ms | Total CPU ms | Peak bytes |
| --- | --- | --- | --- | --- | --- |
| Before | 0 of 6 | 4.94 | 5.81 | 249.64 | 68 091 904 |
| After | 1 of 7 | 5.28 | 6.88 | 269.96 | 68 337 664 |

These measurements cover one file. Missing or unsafe labels are omitted and irregular columns can remain unnumbered. Tables and forms require separate checks.
