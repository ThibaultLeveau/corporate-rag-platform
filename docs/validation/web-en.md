# Check web sources and EPUB chapters

## Data and independent checks

The generator creates three identical 1,069-byte pages and a 3,482-byte EPUB. Both chapters contain “Atlas France › Escalade” and an Opale cell at B2. Chapter 1 includes OPS-001 and 48 hours. Chapter 2 includes INC-0427 and 12 hours. The 15-minute support time belongs to block 6 of chapter 2, line 11. Support in Belgium specifies 45 minutes.

After `make install`, run these commands only on the synthetic fixtures. The Chromium scenario intercepts all three pages and blocks every other request. Each page contains six invisible MASKED markers. The test checks each in the actual page layout, then compares screenshots. The book follows [EPUB reading order](https://www.w3.org/TR/epub-33/) with a style sheet declared in its manifest. [EPUBCheck 5.4.0](https://github.com/w3c/epubcheck/releases/tag/v5.4.0) validated the file with no errors or warnings. The tool uses a three-clause BSD license and stays outside application images.

```sh
set -eu
mkdir -p .local
.venv/bin/python docs/validation/fixtures/make_web.py
shasum -a256 -c - <<'HASHES'
2e7041f3b30dbf101a163c257d1d85676f20c9a28be1444b296676cfeff2dbe3  tests/data/support.html
2e7041f3b30dbf101a163c257d1d85676f20c9a28be1444b296676cfeff2dbe3  tests/data/support.htm
2e7041f3b30dbf101a163c257d1d85676f20c9a28be1444b296676cfeff2dbe3  tests/data/support.xhtml
ba6b7368c24e2c4a4237ced62963e6195539084975ebe885d282dc4a21260131  tests/data/support.epub
HASHES
node docs/validation/fixtures/render_web.cjs
cmp .local/ref-html.png .local/ref-htm.png
cmp .local/ref-html.png .local/ref-xhtml.png
curl --proto '=https' --proto-redir '=https' -fsSL --connect-timeout 12 --max-time 180 -o .local/epubcheck.zip https://github.com/w3c/epubcheck/releases/download/v5.4.0/epubcheck-5.4.0.zip
echo "33350c61038e71dfb3d45a76aed04bf5481e6d5500cb780f6e98db8bbd15a28c  .local/epubcheck.zip" | shasum -a256 -c -
.venv/bin/python -m zipfile -e .local/epubcheck.zip .local
docker run --network none --cpus=1 --memory=768m --pids-limit=100 --rm --read-only --tmpfs /tmp:rw,noexec,size=32m --user 10001 --entrypoint java -v "$PWD/.local/epubcheck-5.4.0:/tools:ro" -v "$PWD/tests/data:/evidence:ro" ghcr.io/verapdf/cli@sha256:01c91e29779e26f387c58c281240d0e0188e398855c7802f4c8e9c593e9f45c8 -Xmx412m -jar /tools/epubcheck.jar /evidence/support.epub
```

## Reading time and fidelity

On an Apple M5 Pro Mac with Python 3.12.16, use a checkout with full history. Each series includes 250 reads from the same buffer after warm-up, excluding startup, storage and indexing. The 95th percentile is rank 238. CPU gives total process time across the series. The last column gives peak resident bytes.

```sh
set -eu
scratch=$(mktemp -d .local/web.XXXXXX)
first=$(git log -1 --format=%H --diff-filter=A -- service/web_tree.py)
test -n "$first"
git worktree add --detach "$scratch/old" "$first^"
for fmt in html htm xhtml epub; do
  PYTHONPATH="$scratch/old" .venv/bin/python -P docs/validation/fixtures/bench_web.py "$fmt" before
  PYTHONPATH=. .venv/bin/python -P docs/validation/fixtures/bench_web.py "$fmt"
done
git worktree remove "$scratch/old"
rmdir "$scratch"
```

| Format | Passages | Median µs | p95 µs | CPU ms | Peak |
| --- | --- | --- | --- | --- | --- |
| HTML · before | 5 | 166.54 | 244.33 | 45.22 | 40009728 |
| HTML · after | 17 | 410.83 | 528.33 | 113.67 | 42254336 |
| HTM · before | 5 | 172.6 | 221.29 | 45.65 | 39960576 |
| HTM · after | 17 | 390.25 | 479.88 | 105.85 | 42352640 |
| XHTML · before | 5 | 239.02 | 253.38 | 60.97 | 40124416 |
| XHTML · after | 17 | 328.0 | 421.08 | 94.57 | 42303488 |
| EPUB · before | 10 | 586.75 | 711.21 | 150.66 | 40321024 |
| EPUB · after | 34 | 786.42 | 922.25 | 217.88 | 42582016 |

The first reader kept five of the six markers per page and no line numbers. Static reading drops all six. The new check uses [tinycss2 1.5.1](https://doc.courtbouillon.org/tinycss2/stable/api_reference.html) and webencodings 0.6.1 (three-clause BSD) to parse style syntax without loading resources. The local arm64 worker image including UI and guides grew from 259,619,644 to 260,067,791 bytes at the first illustrated check.

## Search and limits

In `make check` follow `tests/test_web_sources.py`, `tests/test_word_sources.py`, `tests/test_word_migration.py`, `tests/upgrade.py`, `web/tests/word-sections.spec.ts` and the cURL examples. For “Quel délai pour le support P1 France ?” and “France P1 support delay?” the exact passage was missing from the first five results in all four formats. After indexing, all eight searches return the expected block first in lexical and hybrid modes. Check cell B2 on line 22, its context within the same chapter and denial after withdrawal. The common corpus retains 5/6 and 6/6.

The reader checks simple concealment rules including class, ID, tag and descendant selectors. It can skip text made visible by an override. Conditional styles, merged tables and resources outside the publication require a verified static export. It does not guarantee pixel-level visibility. Check originals for private data before publishing. Use preview only or a redacted file.
