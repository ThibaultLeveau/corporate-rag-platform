# Cite an imported Markdown file

## Method

The synthetic 462-byte `tests/data/support.md` file contrasts two support delays under matching subheadings. The five MASKED markers occur in front matter, a comment, a link target, its title and an image. Only the INC-0427 label should remain from the link. The expected reference for France is block 6 at line 11 under Atlas France › Escalade. Cell B2 on line 30 gives 12 hours for Opale.

After `make install`, run from a checkout with full history. Both processes check the same file and perform 500 in-memory reads after an initial read. The previous version is the parent of the commit adding the dedicated Markdown reader.

```sh
set -eu
echo '9582465d7d1f495e96ed35028c3b9d18c46ea09343e817aba0ffddc9163ec899  tests/data/support.md' | shasum -a 256 -c -
mkdir -p .local
scratch=$(mktemp -d .local/markdown.XXXXXX)
first=$(git log -1 --format=%H --diff-filter=A -- service/markdown_source.py)
test -n "$first"
git worktree add --detach "$scratch/old" "$first^"
PYTHONPATH="$scratch/old" .venv/bin/python docs/validation/fixtures/bench_markdown.py before
PYTHONPATH=. .venv/bin/python docs/validation/fixtures/bench_markdown.py
git worktree remove "$scratch/old"
rmdir "$scratch"
```

## Extraction and search

On an Apple M5 Pro Mac with Python 3.12.16, regular expression splitting produced 5 passages without line numbers and retained the five private markers. The 16 passages produced with `markdown-it-py` 4.3.0 (MIT, already used for articles) contain no marker. Median time went from 25.54 to 363.54 µs and the 95th percentile at rank 475 from 27.92 to 492.17 µs. Cumulative CPU time went from 14.62 to 200.56 ms and peak process resident memory from 39,223,296 to 42,516,480 bytes. Figures exclude process startup, storage and indexing. No additional library is required.

With PostgreSQL and deterministic models, “Quel délai pour le support P1 France ?” and “France P1 support delay?” target the single sentence on line 11 with the correct heading path. The earlier reader included the text but the exact evidence was missing from the first five results for both queries. The new reader places that evidence first for both queries in lexical and hybrid search. The shared corpus stays at 5/6 and 6/6.

## Checks and limits

In `make check`, follow `tests/test_markdown_sources.py`, `tests/test_word_sources.py`, `tests/test_word_migration.py`, `tests/upgrade.py` and `web/tests/word-sections.spec.ts`. Check withdrawn versions, drafts with and without originals, access after revocation and earlier answers. The reader produces no HTML. Literal code can include example instructions and remains readable. Images, HTML comments and link targets never become evidence text. For pages with active HTML or uneven tables submit a verified static copy.
