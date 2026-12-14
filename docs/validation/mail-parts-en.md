# Check email attachments with identical names

## Synthetic message

Rebuild `tests/data/support.eml` with `python docs/validation/fixtures/make_mail.py`. The 1,315-byte message contains two body alternatives and two files named Délais.txt. Find the P1 support delay for France in message 1, attachment 2, line 1. The 15 minutes and ticket INC-0427 are in the same file. The 45 minutes and INC-0472 are in the first. MAIL-782 comes from the body. The second file's context should contain only its two paragraphs.

The [declared author](https://www.rfc-editor.org/rfc/rfc5322.html#section-3.6.2) and date are unauthenticated. The reader prefers plain text among [MIME alternatives](https://www.rfc-editor.org/rfc/rfc2046.html#section-5.1.4) and selects the [related root](https://www.rfc-editor.org/rfc/rfc2387.html#section-3.2). It never fetches remote resources. The [filename](https://www.rfc-editor.org/rfc/rfc2183.html#section-2.3) is never used as a path. Skipped files retain a number and reason. The original message can still contain their data.

## Reproduce the measurements

After `make install`, run from the root of a full checkout.

```sh
set -eu
mkdir -p .local
shasum -a256 -c - <<'HASH'
21a20a17bb6cf5831eb58e18573b35120b26d0f1ac13b1815a57b1b9b4030cc4  tests/data/support.eml
HASH
first=$(git log -1 --format=%H --diff-filter=A -- service/rfc822.py)
test -n "$first"
scratch=$(mktemp -d .local/mail.XXXXXX)
git worktree add --detach "$scratch/old" "$first^"
bench=docs/validation/fixtures/bench_mail.py
PYTHONPATH="$scratch/old" .venv/bin/python -P "$bench" before
PYTHONPATH=. .venv/bin/python -P "$bench" stdlib
PYTHONPATH=. .venv/bin/python -P "$bench" current
git worktree remove "$scratch/old"
rmdir "$scratch"
```

All three methods use [Python 3.12 email](https://docs.python.org/3.12/library/email.message.html), PSF license. The previous reader ignored attachments. The stdlib baseline reads the selected text and top-level files with get_body and iter_attachments. It does not produce product anchors. The selected reader checks structure, signatures and limits before calling existing adapters, with no new dependency. For a valid anchor the script requires the correct number, name, format and line with no private marker. Local macOS results for 250 warm reads exclude process startup. RSS includes the interpreter. These timings do not predict the OCR cost of an attachment.

| Mode | Text | Anchor | Median µs | P95 µs | Total CPU ms | Peak RSS bytes |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| before | 0 | 0 | 980.04 | 1176.88 | 252.26 | 40615936 |
| stdlib | 1 | 0 | 1195.33 | 1444.33 | 308.39 | 39419904 |
| current | 1 | 1 | 2633.46 | 3761.96 | 697.75 | 43204608 |

The local arm64 worker image including the interface and guides grew from 266,587,071 to 267,177,672 bytes at the first browser check.

## Retrieval and access

In `make check`, check `tests/test_mail_parts.py`, migrations in `tests/upgrade.py` and `tests/test_word_migration.py`, cURL examples and `web/tests/data-values.spec.ts`. Recall@5 for the expected attachment rises from 0/2 to 2/2. Lexical and hybrid retrieval rank the first line first. Common corpus scores remain 5/6 and 6/6. Also check colliding cells in two CSV files, access to a PDF region inside an article attachment and denials for replaced versions and preview-only originals.
