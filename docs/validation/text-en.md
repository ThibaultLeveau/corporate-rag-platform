# Line numbers in TXT files

## Sample and method

The 290 bytes of `tests/data/support.txt` describe a fictional support agreement. Two chapters share a subheading. Line 5 sets a 45-minute response time in Belgium. Line 11 gives the 15 minutes for France and line 13 gives the reference INC-0427. Line 23 preserves the technical identifier, signs and decimal comma.

After `make install`, run these commands with full Git history. The first read uses the revision preceding the dedicated TXT reader. Each process checks the same source before timing 500 in-memory reads.

```sh
set -eu
echo 'f5e05a6da09b68bae0fc66e2a5734b2e680e16a68451e9e5f9ecba6d3391af2d  tests/data/support.txt' | shasum -a 256 -c -
mkdir -p .local
scratch=$(mktemp -d .local/text.XXXXXX)
first=$(git log -1 --format=%H --diff-filter=A -- service/plain_text.py)
test -n "$first"
git worktree add --detach "$scratch/old" "$first^"
PYTHONPATH="$scratch/old" .venv/bin/python docs/validation/fixtures/bench_text.py before
PYTHONPATH=. .venv/bin/python docs/validation/fixtures/bench_text.py
git worktree remove "$scratch/old"
rmdir "$scratch"
```

## Measurements

On an Apple M5 Pro Mac with Python 3.12.16, the initial reader returns 7 blocks without line numbers. The new reader returns 12 with physical ranges, including block 6 at line 11. Medians were 24.71 and 115.08 µs and 95th percentiles at rank 475 were 27.71 and 159.25 µs. Cumulative CPU times were 14.80 and 68.23 ms and process memory peaks were 39,206,912 and 39,108,608 bytes. These local measurements exclude process startup, storage and indexing. No additional package.

On PostgreSQL with the test model, “Quel délai pour le support P1 France ?” and “France P1 support delay?” target the single passage on line 11 under Atlas France › Escalade. Previously the chapter and sentence were grouped. The useful text was present but the exact evidence was missing from the first five for both queries. With the new locations it ranks first in both languages in lexical and hybrid search. The shared corpus stays at 5/6 and 6/6.

## Reproduction and limits

In `make check`, follow `tests/test_word_sources.py`, `tests/test_text_sources.py`, `tests/test_source_blocks.py` and `web/tests/word-sections.spec.ts`. Verify denial outside the team and after revocation. Also check plain paragraphs, mixed line endings, long passages, invalid bytes, moved then restored copies and attachments with matching content. Line ranges cover the full block. Tags stay literal. Other heading conventions, formatting and embedded content are not interpreted.
