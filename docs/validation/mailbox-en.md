# Verify the message and file in an MBOX mailbox

## Fixture

Run `python docs/validation/fixtures/make_mbox.py`. Both messages in `tests/data/support.mbox` (2,747 bytes) have the same visible header information and each has two attachments named Délais.txt. Only message 2 contains the delay for France. Check the first line of its second attachment and ticket INC-0427 without tickets INC-0008 or INC-0472. The mailbox shares one version and audience.

The reader checks [message separators](https://www.rfc-editor.org/rfc/rfc4155.html#section-2) and applies the [mboxrd convention](https://manpages.debian.org/bookworm/mutt/mbox.5.en.html) to body lines starting with angle brackets before From. For other conventions or a Content-Length header, export EML files. Transport envelopes and recipients play no part in search. Test both LF and CRLF endings. An unreadable or encrypted message stops the operation. Publish verified items separately.

## Measurements

After `make install` run from the root of a full checkout.

```sh
set -eu
mkdir -p .local
shasum -a256 -c - <<'HASH'
b27903653cdefcd309107526815e1b35b469cbaa770ec9063cbf35b06cf2013a  tests/data/support.mbox
HASH
first=$(git log -1 --format=%H --diff-filter=A -- service/mbox.py)
test -n "$first"
scratch=$(mktemp -d .local/mbox.XXXXXX)
git worktree add --detach "$scratch/old" "$first^"
bench=docs/validation/fixtures/bench_mbox.py
PYTHONPATH="$scratch/old" .venv/bin/python -P "$bench" before
PYTHONPATH=. .venv/bin/python -P "$bench" stdlib
PYTHONPATH=. .venv/bin/python -P "$bench" current
git worktree remove "$scratch/old"
rmdir "$scratch"
```

The previous version rejects MBOX. Its timing measures that rejection. The [Python 3.12 mailbox.mbox](https://docs.python.org/3.12/library/mailbox.html#mbox) baseline under the PSF license reads the local file and the email module recognizes both attachments. The product reader uses only the supplied bytes, uses email and also produces verified anchors. No new dependency. To validate an anchor the script requires message and attachment numbers, name, format and line with no private marker or transport address. Mac measurements cover 250 warm reads, excluding OCR and inference. Peak RSS includes Python.

| Mode | Text | Anchor | Median µs | P95 µs | Total CPU ms | Peak RSS bytes |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| before | 0 | 0 | 0.83 | 0.96 | 0.24 | 44761088 |
| stdlib | 1 | 0 | 2204.17 | 2693.29 | 565.75 | 39829504 |
| current | 1 | 1 | 5412.69 | 6391.92 | 1383.01 | 43466752 |

The local arm64 worker image including the interface and guides grew from 267,417,603 to 267,681,880 bytes at the first browser check.

## Retrieval and access

In `make check`, check `tests/test_mbox.py`, `tests/test_mail_parts.py`, migration 0074, cURL examples and `web/tests/data-values.spec.ts`. Recall@5 for the expected file rises from 0/2 to 2/2. The correct delay ranks first for lexical and hybrid retrieval. Common corpus scores remain 5/6 and 6/6. Verify pagination before opening the PDF region on the second results page. Preview-only mode and revocation block access to the region.
