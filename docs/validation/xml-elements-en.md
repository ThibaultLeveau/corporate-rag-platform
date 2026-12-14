# Check a repeated XML value

## Samples and anchors

In the 594-byte `tests/data/support.xml`, the first zone gives 45 minutes for Belgium, the second hides an old value and the third gives 15 minutes for France. Check lines 12 and 13 of the third delay and its INC-0427 ticket. The draft inside the Atlas heading must stay out of the answer, path and context.

[Expanded XML names](https://www.w3.org/TR/REC-xml-names/) distinguish namespaces even if the prefix changes. The anchor uses [qualified name notation](https://www.w3.org/TR/xpath-31/) in the form Q{urn:atlas:delai}delai[1]. This is a reading address. No XPath expression from the file or client is executed.

## Reproduction and measurements

After `make install`, run from the root of a full checkout. The script compares the original and a 43,659-byte version repeating the three zones one hundred times under the same root.

```sh
set -eu
mkdir -p .local
echo '042bacdd5315d7aff5da781e510fc5da6c0cd4dc674aab3f0d3265dc14aa792b  tests/data/support.xml' | shasum -a256 -c -
first=$(git log -1 --format=%H --diff-filter=A -- service/xml_sources.py)
test -n "$first"
scratch=$(mktemp -d .local/xml.XXXXXX)
git worktree add --detach "$scratch/old" "$first^"
bench=docs/validation/fixtures/bench_xml.py
PYTHONPATH="$scratch/old" .venv/bin/python -P "$bench" before
PYTHONPATH=. .venv/bin/python -P "$bench" dom
PYTHONPATH=. .venv/bin/python -P "$bench" current
git worktree remove "$scratch/old"
rmdir "$scratch"
```

All three readers use [defusedxml 0.7.1](https://pypi.org/project/defusedxml/) under the PSF license. The previous ElementTree walker mixed values and copied a comment into the heading. The minidom comparison selects known nodes in this fixture alone and verifies the value without providing lines. The [SAX event](https://docs.python.org/3.12/library/xml.sax.handler.html) reader keeps the path, headings and physical lines. No additional dependencies.

On an Apple M5 Pro Mac with Python 3.12.16, warm up once then read the small file 250 times and the large file 15 times. Measure median and p95 per in-memory read, CPU for the loop and peak resident memory per process. An exact anchor requires the value, correct heading, full path and both line bounds. The large sample gives 701 passages compared with 301 previously. Timings exclude embeddings.

| Reader | Repetitions | Exact values | Exact anchors | Median µs | p95 µs | CPU ms | Peak bytes |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| before | 1 | 0 | 0 | 38.02 | 44.88 | 10.12 | 43 483 136 |
| before | 100 | 0 | 0 | 2399.67 | 6140.96 | 39.78 | 44 220 416 |
| dom | 1 | 1 | 0 | 36.75 | 42.67 | 9.47 | 41 418 752 |
| dom | 100 | 100 | 0 | 3049.12 | 6675.88 | 49.68 | 41 713 664 |
| current | 1 | 1 | 1 | 121.87 | 156.21 | 31.81 | 41 828 352 |
| current | 100 | 100 | 100 | 10587.33 | 16607.75 | 169.36 | 47 071 232 |

The local arm64 worker image including the interface and guides grew from 266,216,340 to 266,426,438 bytes at the first browser check.

## Retrieval and denials

In `make check`, verify `tests/test_xml_sources.py`, migrations in `tests/upgrade.py` and `tests/test_word_migration.py`, the cURL commands and `web/tests/data-values.spec.ts`. Ask about the France P1 support delay in both languages. Recall@5 for the expected element rises from 0/2 to 2/2. The correct delay ranks first for both lexical and hybrid retrieval. Common corpus scores remain 5/6 and 6/6. Check denial after revocation and sealed attachments. Business attributes do not supply indexed values. Processing instructions and ambiguous visibility styles are rejected. Migration 0069 withdraws potentially unsafe earlier headings.
