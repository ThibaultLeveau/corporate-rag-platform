# Check a log citation

## Data

The 219-byte synthetic log contains three events. The first two share the exact same timestamp. The Belgian event gives 45 minutes for INC-0472. The second gives 15 minutes for INC-0427 in France on lines 5 to 7. Line 8 belongs to SYS-0442. The large 22,300-byte sample combines one hundred copies with alternating LF and CRLF line endings. Check the 100 independent occurrences of the second event and their boundaries, counting blank lines.

After `make install`, run in a complete checkout on a Mac.

```sh
set -eu
mkdir -p .local
echo 'd93b25abe016690361b8b1ad9bfb0a1d38931ae7379e1552cdbf92c4d60dbd06  tests/data/support.log' | shasum -a256 -c -
first=$(git log -1 --format=%H --diff-filter=A -- service/log_events.py)
test -n "$first"
scratch=$(mktemp -d .local/log-events.XXXXXX)
git worktree add --detach "$scratch/old" "$first^"
PYTHONPATH="$scratch/old" .venv/bin/python -P docs/validation/fixtures/bench_logs.py before
PYTHONPATH=. .venv/bin/python -P docs/validation/fixtures/bench_logs.py current
git worktree remove "$scratch/old"
rmdir "$scratch"
```

## Measurements

On an Apple M5 Pro, Python 3.12.16, after a warm-up, run 250 in-memory reads of the small file followed by 25 of the large one. The median and p95 cover one read, CPU the loop and peak memory the whole process. An exact passage contains the complete French event and no other event.

| Reader | Events | Passages | Exact | Median µs | p95 µs | CPU ms | Peak bytes |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Before | 3 | 1 | 0 | 7.33 | 7.92 | 1.91 | 38846464 |
| After | 3 | 3 | 1 | 32.12 | 40.71 | 8.68 | 38862848 |
| Before | 300 | 40 | 0 | 606.25 | 735.79 | 15.72 | 39272448 |
| After | 300 | 300 | 100 | 3287.25 | 4382.25 | 87.25 | 41861120 |

The local arm64 worker image including the interface and guides grew from 261,175,779 to 261,573,846 bytes at the first browser check. The reader only uses the standard library. The large file needs more passages for indexing. These timings exclude upload, embeddings and database work.

## Checks and limits

In `make check`, inspect `tests/test_log_events.py`, cURL examples and `web/tests/data-values.spec.ts`. Ask about the P1 support delay for France in both languages. Recall@5 for the exact event rises from 0/2 to 2/2. The second event ranks first for both lexical and hybrid retrieval. Common corpus scores remain 5/6 and 6/6. Verify denials across teams and organizations, revocation, two attachments with the same event number and a message spanning multiple passages.

Continuation lines rely on indentation. Unindented logs can produce several events for a single operation. Interleaved traces require a delimited export. A timestamp is neither a unique key nor proof of a time zone. Never supply an actual log to this scenario.
