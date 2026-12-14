# Verify a value and its path in a data file

## Fixtures and comparison

The six files, 165 to 205 bytes each, contain the same five values. For the Support P1 key the response time is 45 minutes in Belgium and 15 in France. The French ticket is INC-0427. Check the [pointer](https://www.rfc-editor.org/rfc/rfc6901) `/Atlas France/Support P1`, line 7 for JSON, 2 for [JSON Lines](https://jsonlines.org/) and 6 for the remaining files. The JSONL record is 2. MASKED markers from configuration comments must stay out of context and previews.

The script compares the former reading, the new blocks and a semantic reference. The references use json, [tomllib](https://docs.python.org/3.12/library/tomllib.html), [configparser](https://docs.python.org/3.12/library/configparser.html) and safe PyYAML loading exclusively on fixed fixtures. They confirm values without reporting physical positions. The application consumes [YAML events](https://pyyaml.org/wiki/PyYAMLDocumentation) before any object construction. MIT-licensed [PyYAML 6.0.4](https://pypi.org/project/PyYAML/6.0.4/) was already installed through tokenizers dependencies. The project pins it as a direct dependency and uses types-PyYAML only for type checking.

After `make install`, run in a complete checkout on a Mac.

```sh
set -eu
mkdir -p .local
shasum -a256 -c - <<'HASHES'
dbba12288f317c8e458f9b12d658363b2f77e2fe4718ea5141bb1df870bc0a33  tests/data/support.json
4fa765cf83579c9ab0741a519efb63bfb92623070a2d35d551c8c516a00eb8bb  tests/data/support.jsonl
9c3cb99d6fad1a556acc3ffc62afbb6cbb01312152a5374bd0286520218decaa  tests/data/support.yaml
9c3cb99d6fad1a556acc3ffc62afbb6cbb01312152a5374bd0286520218decaa  tests/data/support.yml
e895601d17269dae1be01be327c0db2149a6a06298dd7c24b5c09e4823d6b652  tests/data/support.toml
c849ef94286fd5d1ed53698e4dd8e09f1cb1f5d809d427be509b81bb166a7408  tests/data/support.ini
HASHES
first=$(git log -1 --format=%H --diff-filter=A -- service/data_sources.py)
test -n "$first"
scratch=$(mktemp -d .local/data-values.XXXXXX)
git worktree add --detach "$scratch/old" "$first^"
for fmt in json jsonl yaml yml toml ini; do
  PYTHONPATH="$scratch/old" .venv/bin/python -P docs/validation/fixtures/bench_data.py before "$fmt"
  PYTHONPATH=. .venv/bin/python -P docs/validation/fixtures/bench_data.py current "$fmt"
  PYTHONPATH=. .venv/bin/python -P docs/validation/fixtures/bench_data.py reference "$fmt"
done
git worktree remove "$scratch/old"
rmdir "$scratch"
```

## Measured cost

Apple M5 Pro, Python 3.12.16. After one warm-up, each process runs 250 in-memory reads. The median and p95 cover one read, CPU the entire loop and peak memory the whole process. The semantic reference loads fewer modules. These timings exclude worker startup, indexing and model calls.

| Reader | Items | Median µs | p95 µs | CPU ms | Peak bytes |
| --- | --- | --- | --- | --- | --- |
| json · before | 1 | 8.46 | 9.79 | 2.28 | 39256064 |
| json · current | 5 | 73.52 | 80.0 | 18.68 | 39256064 |
| json · reference | 5 | 1.17 | 1.33 | 0.34 | 17514496 |
| jsonl · before | 1 | 8.71 | 9.21 | 2.25 | 39174144 |
| jsonl · current | 5 | 69.81 | 73.79 | 17.76 | 39272448 |
| jsonl · reference | 5 | 1.96 | 2.21 | 0.54 | 17612800 |
| yaml · before | 1 | 6.92 | 7.38 | 1.8 | 39469056 |
| yaml · current | 5 | 186.92 | 199.33 | 47.44 | 40550400 |
| yaml · reference | 5 | 136.58 | 147.04 | 34.59 | 18743296 |
| yml · before | 1 | 6.88 | 7.25 | 1.79 | 39239680 |
| yml · current | 5 | 187.79 | 198.96 | 47.49 | 40615936 |
| yml · reference | 5 | 139.46 | 161.96 | 35.93 | 18792448 |
| toml · before | 1 | 20.08 | 21.17 | 5.13 | 39141376 |
| toml · current | 5 | 96.69 | 196.5 | 27.23 | 39256064 |
| toml · reference | 5 | 12.12 | 12.58 | 3.1 | 17596416 |
| ini · before | 1 | 30.42 | 56.92 | 8.57 | 39190528 |
| ini · current | 5 | 93.27 | 125.25 | 24.73 | 39387136 |
| ini · reference | 5 | 26.38 | 52.67 | 7.48 | 17711104 |

The local arm64 worker image including the interface and guides grew from 260,624,830 to 261,175,779 bytes at the first browser check.

## Retrieval and limits

In `make check`, inspect `tests/test_data_readers.py`, `tests/test_data_paths.py`, `tests/test_word_migration.py`, `tests/upgrade.py`, `web/tests/data-values.spec.ts` and the cURL checks. For “Quel délai pour le support P1 France ?” and “France P1 support delay?”, the block isolating the French value was missing from the first five results in all six formats. The former result combined all countries. With structured readers, the correct value ranks first in all twelve searches in both lexical and hybrid modes. Common corpus Recall@5 stays at 5/6 for lexical and 6/6 for hybrid. The sibling team document remains absent.

Verify loss of access during a session, including to context. Two records sharing a path retain their own neighbors. Check zero-based indices, ~1 for slashes and ~0 for tildes. TOML assignments share their line range with all nested values. YAML scalars are read as text without executing tags. An export without aliases, INI inheritance or duplicate keys may be needed. Always remove secrets before import.
