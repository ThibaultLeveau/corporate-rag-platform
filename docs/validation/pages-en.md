# Check a Pages document

## Sources and reproduction

Run `make check` in a working copy. The synthetic files use a hash-checked blank MIT template from python-pages. See [pages-license.txt](fixtures/pages-license.txt) for attribution. To regenerate the fixtures use the first two commands. The worker image excludes the generator and comparison libraries. To check logical rendering, install the libetonyek tools in an isolated environment and run the last two commands only on these files.

```sh
curl -fsS --max-time 30 -o default.pages https://raw.githubusercontent.com/isoparametric/python-pages/21a19f4b9f3db9fcfa1d5443add84f13d0f13710/src/pages/data/default.pages
uv run --locked --script docs/validation/fixtures/make_pages.py default.pages
pages2raw tests/data/support.pages
pages2raw tests/data/capture.pages
```

1. For `support.pages` (50,232 bytes), check both Escalade sections, the “Référence INC-0427” and “Conservation 90 jours” notes, both list items, the Opale row and 12 hours in B2. This document uses footnotes. The endnote setting is tested separately. For `capture.pages` (55,187 bytes), check the PNG object between the Escalade and Contacter la permanence paragraphs. Both files were reproduced byte for byte on the test machine. Their objects were read with pages2raw and python-pages. Opening the files in the Apple application remains unverified.
2. Before 0059, upload was rejected. In `test_word_sources` and `test_slide_capture`, both English and French questions require the right section and picture at rank one in lexical and hybrid search. Check sibling team denials, revocation, preview only and two attachments with identical block numbers. In `test_pages`, check broken references, revisions, encryption, damaged resources and limits. The reader follows no external links.
3. On desktop and mobile, check the expanded format list, the section and both notes in `word-sections.spec.ts`, then the region in `camera-scans.spec.ts`. On the arm64 worker Tesseract FR/EN reads “P1 sous 15 minutes” in part 2. Passage 3 opens a 1,587 × 245 pixel region. The alternative text marker 888 stays out of the answer.

## Measurement

Apple M5 Pro Mac, isolated offline arm64 Linux containers with one virtual CPU and 256 MiB each. Run each combination in a fresh container with a read-only mount of the repository and `PYTHONPATH` set to its root. Use the worker environment for native and Python 3.12 with libetonyek-tools 0.1.12-1 for pages2text. One warm-up followed by 50 verified reads from disk. Elapsed time includes launching the external command for each read. CPU includes parent and children. Peak memory is measured at the control group. OCR and indexing excluded.

```sh
for file in support capture; do
  for reader in native pages2text; do
    python docs/validation/fixtures/bench_pages.py "$reader" "tests/data/$file.pages"
  done
done
```

| File and reader | CPU ms | Median ms | p95 ms | Peak bytes |
| --- | --- | --- | --- | --- |
| support.pages · Corporate RAG | 778.5 | 15.76 | 16.92 | 25 333 760 |
| support.pages · pages2text | 8346.7 | 167.76 | 180.13 | 54 706 176 |
| capture.pages · Corporate RAG | 775.6 | 15.88 | 16.97 | 25 387 008 |
| capture.pages · pages2text | 7983.9 | 160.05 | 170.91 | 54 726 656 |

The pages2text tool (libetonyek, MPL 2.0) keeps the note and time in the table. Plain text loses coordinates and the PNG content. The built-in reader preserves the locations without additional libraries. The generator reuses the MIT-licensed keynote-parser schemas. Worker image including UI and documentation at the first illustrated check, 253,670,889 to 254,467,590 bytes. These measurements do not predict the cost of long files. Complex layouts require a verified export.

[python-pages](https://github.com/isoparametric/python-pages/blob/21a19f4b9f3db9fcfa1d5443add84f13d0f13710/README.md) · [TSWP](https://github.com/isoparametric/python-pages/blob/21a19f4b9f3db9fcfa1d5443add84f13d0f13710/schema/TSWP_partial.proto) · [TP](https://github.com/isoparametric/python-pages/blob/21a19f4b9f3db9fcfa1d5443add84f13d0f13710/schema/TP_partial.proto) · [keynote-parser](https://pypi.org/project/keynote-parser/1.14.5.0/) · [libetonyek](https://github.com/LibreOffice/libetonyek)
