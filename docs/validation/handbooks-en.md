# Check an AsciiDoc or reStructuredText procedure

## Independent readers

Both AsciiDoc extensions carry the same 478 bytes. The 509-byte reStructuredText file gives the same instructions. In each, two Escalade headings belong to different countries. The 15-minute response time comes from Atlas France at block 6, line 14 for AsciiDoc and 15 for reStructuredText. For Opale check “12 heures” in B2 on line 30. The three MASKED markers and the link target are absent from passages.

[Asciidoctor 2.0.26](https://rubygems.org/gems/asciidoctor/versions/2.0.26), under the MIT license, provides HTML conversion and source positions. The Ruby script checks lines and converted text for this fixture in [secure mode](https://docs.asciidoctor.org/asciidoctor/latest/safe-modes/). [Docutils 0.23.1](https://pypi.org/project/docutils/0.23.1/) is mostly in the public domain with exceptions detailed in COPYING. Its tree can include comments. The test selects paragraphs, titles and literal blocks, excluding reader messages. It disables external configuration, raw content and [file insertion](https://docutils.sourceforge.io/docs/howto/security.html). Use these scripts only with the supplied fixtures.

After `make install`, run the following in a full checkout on a Mac without an existing `.local/docs-check` directory.

```sh
set -eu
mkdir -p .local
mkdir .local/docs-check
(
cd .local/docs-check
curl -fsSL --proto '=https' --proto-redir '=https' --max-time 60 -o asciidoctor-2.0.26.gem https://rubygems.org/gems/asciidoctor-2.0.26.gem
echo '16e3accf1fc206bbd6335848649d7fd65f31d2daa60d85af13d47a8ee4b071c1  asciidoctor-2.0.26.gem' | shasum -a256 -c -
gem unpack --quiet asciidoctor-2.0.26.gem
printf '%s\n' 'docutils==0.23.1 --hash=sha256:08633ce67a7bf227823a363043f0b0e7b6d731e473276349f3a44f5cba39b0e4' > reader.txt
uv venv --python 3.12 env
uv pip install --python env/bin/python --only-binary=:all: --require-hashes -r reader.txt
)

shasum -a256 -c - <<'HASHES'
08c3f6d0541d3bb7303aac448671863022dd09083b1b6d1113aa34073d198b03  tests/data/support.adoc
08c3f6d0541d3bb7303aac448671863022dd09083b1b6d1113aa34073d198b03  tests/data/support.asciidoc
fed86e7afa454d7ca074b18a7267a829a3b882cadf279e942db25b9712f71067  tests/data/support.rst
HASHES
first=$(git log -1 --format=%H --diff-filter=A -- service/handbook.py)
test -n "$first"
scratch=$(mktemp -d .local/handbooks.XXXXXX)
git worktree add --detach "$scratch/old" "$first^"
for fmt in adoc rst; do
  PYTHONPATH="$scratch/old" .venv/bin/python -P docs/validation/fixtures/bench_handbooks.py before "$fmt"
  PYTHONPATH=. .venv/bin/python -P docs/validation/fixtures/bench_handbooks.py current "$fmt"
done
PYTHONPATH=. .venv/bin/python -P docs/validation/fixtures/bench_handbooks.py current asciidoc
DOCUTILSCONFIG=/dev/null .local/docs-check/env/bin/python -P docs/validation/fixtures/bench_handbooks.py docutils rst
/usr/bin/time -l ruby -I.local/docs-check/asciidoctor-2.0.26/lib docs/validation/fixtures/check_handbook.rb
git worktree remove "$scratch/old"
rmdir "$scratch"
```

## Measurements and scope

On an Apple M5 Pro with Python 3.12.16 and Ruby 2.6.10, each process runs a warm-up followed by 250 in-memory reads. The median and p95 measure a single read. CPU covers the full loop and peak process memory includes the interpreter.

| Reader | Items | Median µs | p95 µs | CPU ms | Peak bytes |
| --- | --- | --- | --- | --- | --- |
| adoc · before | 1 | 10.29 | 10.83 | 2.65 | 39223296 |
| adoc · current | 16 | 141.75 | 152.38 | 36.2 | 39206912 |
| asciidoc · current | 16 | 146.1 | 182.75 | 37.9 | 39436288 |
| Asciidoctor | 16 | 313.0 | 498.0 | 87.0 | 36798464 |
| rst · before | 1 | 10.46 | 11.54 | 2.7 | 39174144 |
| rst · current | 16 | 141.54 | 237.75 | 38.06 | 39354368 |
| Docutils | 16 | 1262.29 | 2015.54 | 355.73 | 24346624 |

The reference readers also produce a conversion or build a complete tree. The 16 items counted by each reference reader corroborate the positions checked in this fixture. The readers perform different tasks, which limits timing comparisons. The worker uses the standard library and ships neither Ruby nor Docutils. The local arm64 worker image including the interface and guides grew from 260,067,791 to 260,624,830 bytes at the first browser check.

## Retrieval and limits

In `make check`, inspect `tests/test_handbooks.py`, `tests/test_word_sources.py`, `tests/test_word_migration.py`, `tests/upgrade.py`, `web/tests/word-sections.spec.ts` and the cURL checks. For “Quel délai pour le support P1 France ?” and “France P1 support delay?”, the expected passage was absent from the top five for .adoc and .rst and the long extension returned HTTP 422. After migration and ingestion all six searches put the exact passage first in lexical and hybrid retrieval. The common corpus retains 5/6 and 6/6. Verify that B2 points to the right row and that revocation immediately closes access to both the citation and its context.

The former raw text block included comments and the destination. The static reader separates lists, quotations and code blocks. It follows no includes and expands no substitutions. Unsupported directives, ambiguous headings or irregular tables may require a standalone export. Check originals before publication or choose preview only. Migration 0066 withdraws uncertain legacy readings. Check the originals and follow the manual to review them.
