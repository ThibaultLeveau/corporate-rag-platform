# Distinguish a DITA instruction from a map label

## Fixtures and anchors

In `tests/data/support.dita`, locate the France paragraph of topic support on line 14. In `tests/data/support.ditamap`, locate the [navigation title](https://docs.oasis-open.org/dita/dita/v1.3/os/part1-base/langRef/base/topicref.html) on line 11. Both have identifier fr and mention 15 minutes. Their text is identical. A map label may be outdated. Never present it as an excerpt from the linked topic.

Check the Atlas › France path and nearby ticket INC-0427. Verify that the 45 minutes for Belgium, drafts, destination paths and private resources stay out of context. A [local identifier](https://docs.oasis-open.org/dita/dita/v1.3/os/part1-base/archSpec/base/uri-based-addressing.html) may occur in two different topics. An ambiguous duplicate within a topic is rejected.

## Reproduction and measurements

After `make install`, run from the root of a full checkout.

```sh
set -eu
mkdir -p .local
shasum -a256 -c - <<'HASH'
48251e0f17629cf5f668fa0e9078d17d6a374e4303fa1219ba41952debb567fe  tests/data/support.dita
0b8846d2c62ea52101ca05f664131b7fae6294df82a123cd76f48555d9ccb929  tests/data/support.ditamap
HASH
first=$(git log -1 --format=%H --diff-filter=A -- service/dita_tree.py)
test -n "$first"
scratch=$(mktemp -d .local/dita.XXXXXX)
git worktree add --detach "$scratch/old" "$first^"
bench=docs/validation/fixtures/bench_dita.py
PYTHONPATH="$scratch/old" .venv/bin/python -P "$bench" before
PYTHONPATH=. .venv/bin/python -P "$bench" dom
PYTHONPATH=. .venv/bin/python -P "$bench" current
git worktree remove "$scratch/old"
rmdir "$scratch"
```

All three readers use [defusedxml 0.7.1](https://pypi.org/project/defusedxml/) under the PSF license. The previous reader merged paragraphs. The minidom comparison only selects fr in the two known structures after dropping the public declaration. It lacks line information. The SAX reader preserves blocks, steps and lines without new dependencies. To validate an anchor, the script requires the isolated text, correct identifier, headings and both line boundaries. It also checks for excluded hidden decoys.

On an Apple M5 Pro Mac running Python 3.12.16, warm up once then run 250 in-memory reads per file and mode. Measure median and p95 per read, CPU across the loop and peak resident memory per process. Timings exclude embeddings.

| Reader | Format | Bytes | Exact text | Exact anchor | Median µs | p95 µs | CPU ms | Peak bytes |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| before | dita | 773 | 0 | 0 | 49.79 | 101.08 | 14.69 | 38912000 |
| before | ditamap | 970 | 0 | 0 | 40.46 | 64.33 | 10.89 | 38912000 |
| dom | dita | 773 | 1 | 0 | 41.1 | 67.21 | 11.48 | 41451520 |
| dom | ditamap | 970 | 1 | 0 | 41.25 | 46.75 | 10.53 | 41451520 |
| current | dita | 773 | 1 | 1 | 172.46 | 260.62 | 46.17 | 40828928 |
| current | ditamap | 970 | 1 | 1 | 163.38 | 287.62 | 45.31 | 40828928 |

The local arm64 worker image including the interface and guides grew from 266,426,438 to 266,668,518 bytes at the first browser check.

## Retrieval and denials

In `make check`, inspect `tests/test_dita_sources.py`, migrations in `tests/upgrade.py` and `tests/test_word_migration.py`, cURL commands and `web/tests/data-values.spec.ts`. Ask about the France P1 support delay in both languages. Recall@5 for the expected passage rises from 0/4 to 4/4. Both readers rank the expected proof first in lexical and hybrid retrieval. Common corpus scores remain 5/6 and 6/6. Check preview-only access, attachments, denial after revocation and withdrawals in 0070. Entities and custom DTDs are rejected. No target is downloaded.
