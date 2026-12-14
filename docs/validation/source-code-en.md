# Check a cited source code declaration

## Corpus

The 17 support files total 6,344 bytes. Each sample contains a Belgian delay of 45 minutes, the French 15-minute delay for INC-0427, an old 999-minute delay in a comment and a URL literal in another block. Check the lines of support_france, the SQL alias or the CSS selector. The comment must disappear and the URL must remain text. No program is run.

## Reproduction

After `make install`, run from the root of a full checkout. The temporary directory lets the previous reader inspect the same bytes.

```sh
set -eu
mkdir -p .local
set -- tests/data/support.py tests/data/support.js tests/data/support.ts tests/data/support.tsx tests/data/support.jsx tests/data/support.sql tests/data/support.java tests/data/support.sh tests/data/support.css tests/data/support.go tests/data/support.rs tests/data/support.c tests/data/support.cpp tests/data/support.h tests/data/support.cs tests/data/support.php tests/data/support.rb
test "$(shasum -a256 "$@" | shasum -a256 | cut -c1-64)" = "1d89bdc25594f4ec53904a18933ed62678cfb6a8ae6806be6d1b9704320ad64d"
first=$(git log -1 --format=%H --diff-filter=A -- service/source_code.py)
test -n "$first"
scratch=$(mktemp -d .local/source.XXXXXX)
git worktree add --detach "$scratch/old" "$first^"
bench=docs/validation/fixtures/bench_code.py
PYTHONPATH="$scratch/old" .venv/bin/python -P "$bench" before
PYTHONPATH=. .venv/bin/python -P "$bench" pygments
PYTHONPATH=. .venv/bin/python -P "$bench" current
git worktree remove "$scratch/old"
rmdir "$scratch"
```

## Readers and measurements

[Tree-sitter](https://tree-sitter.github.io/py-tree-sitter/) reads syntax and byte ranges without building the project. Local MIT-licensed packages are pinned in uv.lock. JavaScript also covers JSX, TypeScript covers TSX and C covers .h headers.

`tree-sitter==0.27.0`, `tree-sitter-python==0.25.0`, `tree-sitter-javascript==0.25.0`, `tree-sitter-typescript==0.23.2`, `tree-sitter-sql==0.3.13`, `tree-sitter-java==0.23.5`, `tree-sitter-bash==0.25.1`, `tree-sitter-css==0.25.0`, `tree-sitter-go==0.25.0`, `tree-sitter-rust==0.24.2`, `tree-sitter-c==0.24.2`, `tree-sitter-cpp==0.23.4`, `tree-sitter-c-sharp==0.24.0`, `tree-sitter-php==0.25.2`, `tree-sitter-ruby==0.23.1`.

[Pygments](https://pygments.org/docs/quickstart/) 2.21.0 under the two-clause BSD license provides a lexical baseline in the development environment. It identifies the comments in these samples. The token stream alone does not delimit the enclosing block. Installed Tree-sitter packages including their supporting files occupy 37,237,412 bytes on this Mac.

On Apple M5 Pro with Python 3.12.16, warm up once then read the corpus in memory a hundred times per process. The first count requires the decoy to be absent and the URL preserved. The second requires the correct declaration, exact lines, the French delay in isolation and the right identifier. Median and p95 measure one corpus read. CPU covers all hundred reads and peak memory covers the process.

| Reader | Decoy absent | Exact anchors | Median ms | p95 ms | CPU ms | Peak bytes |
| --- | --- | --- | --- | --- | --- | --- |
| before | 0 | 0 | 0.190 | 0.195 | 19.17 | 39 092 224 |
| pygments | 17 | 0 | 1.630 | 1.738 | 164.53 | 50 085 888 |
| current | 17 | 17 | 1.250 | 1.433 | 128.07 | 47 988 736 |

The local arm64 worker image including the interface and guides grew from 261,573,846 to 266,216,340 bytes at the first browser check.

## Retrieval and limits

In `make check`, inspect `tests/test_source_code.py`, `tests/test_word_migration.py`, `tests/upgrade.py`, the cURL examples and `web/tests/data-values.spec.ts`. Ask about the France P1 support delay in both languages. Previously the text mixed both delays with the comment in all 34 cases. Recall@5 for the exact declaration rises from 0/34 to 34/34. The right function, rule or statement ranks first for both lexical and hybrid retrieval. Common corpus scores remain 5/6 and 6/6.

Check denial after revocation and unavailability of withdrawn versions. Nested declarations stay inside the outermost declaration. Spaces replace comments while preserving lines. Documentation strings remain readable. A syntactically complete file may remain ambiguous depending on the SQL dialect or preprocessor. This check does not validate compilation or runtime behavior. Remove secrets from the file before uploading it.
