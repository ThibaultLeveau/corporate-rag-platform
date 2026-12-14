# Verify two Outlook attachments with the same name

## Fixture

Run `python -m tests.outlook_files` to rebuild `tests/data/support.msg` (5,120 bytes). This synthetic CFB v3 container has an IPM.Note message, two [attachment storages](https://learn.microsoft.com/en-us/openspecs/exchange_server_protocols/ms-oxmsg/8590d60d-4173-4ca8-9cb2-190aae006fbd) and a private recipient. The subject is Atlas · Permanence. The [declared submission time](https://learn.microsoft.com/da-dk/office/client-developer/outlook/mapi/pidtagclientsubmittime-canonical-property) is March 17, 2026 at 08:00 UTC. The declared author is Léa Martin. The first Délais.txt gives 45 minutes for Belgium and the second gives 15 minutes for France and ticket INC-0427.

Check the [storage method](https://learn.microsoft.com/en-us/office/client-developer/outlook/mapi/pidtagattachmethod-canonical-property) and [hidden flag](https://learn.microsoft.com/en-us/office/client-developer/outlook/mapi/pidtagattachmenthidden-canonical-property) before reading bytes. Linked files, embedded objects, nested messages and layout resources must supply no text. Only their number and exclusion reason can appear. A child object's properties must never supply the main body.

## Measurements

After `make install`, run this online independent check from the root of a full checkout using only the synthetic sample. The printed directory contains the comparison installation and stays outside the product.

```sh
set -eu
mkdir -p .local
shasum -a256 -c - <<'HASH'
4a4434669f7002dee595ffe9152e609cf5b6d7d6cbef3f663c148fa7f6730e21  tests/data/support.msg
HASH
first=$(git log -1 --format=%H --diff-filter=A -- tests/outlook_files.py)
test -n "$first"
scratch=$(mktemp -d .local/msg.XXXXXX)
git worktree add --detach "$scratch/old" "$first^"
bench=docs/validation/fixtures/bench_outlook.py
PYTHONPATH="$scratch/old" .venv/bin/python -P "$bench" before
npm install --prefix "$scratch" --ignore-scripts --no-fund --no-audit @kenjiuno/msgreader@1.29.0
NODE_PATH="$PWD/$scratch/node_modules" node docs/validation/fixtures/bench_outlook.cjs
PYTHONPATH=. .venv/bin/python -P "$bench" current
git worktree remove "$scratch/old"
printf "%s\n" "$scratch"
```

The previous reader uses [olefile 0.47](https://pypi.org/project/olefile/0.47/) under the BSD license to read the main text. [MsgReader 1.29.0](https://github.com/HiraokaHyperTools/msgreader), Apache-2.0, confirms the subject, author, date and both files in the expected order. Its role is container reading. The application reuses olefile and also checks text, the first line, name, format, position and absence of the private marker. No new service dependency. Opening in Outlook is unverified.

Mac measurements for 250 warm reads. Processes and language runtimes differ. CPU includes all threads. Peak RSS includes the language runtime. Timings exclude OCR and inference.

| Mode | Text | Anchor | Median µs | P95 µs | Total CPU ms | Peak RSS bytes |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| before | 0 | 0 | 92.21 | 148.75 | 25.20 | 39796736 |
| msgreader | 1 | 0 | 72.73 | 161.58 | 35.71 | 51806208 |
| current | 1 | 1 | 353.27 | 454.25 | 92.52 | 43794432 |

The local arm64 worker image including the interface and guides grew from 267,177,672 to 267,417,603 bytes at the first browser check.

## Retrieval and access

In `make check`, verify both questions in `tests/test_mail_parts.py`, rejections in `tests/test_outlook_files.py`, migration 0073 and cURL examples. Recall@5 for the expected file rises from 0/2 to 2/2. The correct delay ranks first for lexical and hybrid retrieval. Common corpus scores remain 5/6 and 6/6. Open the second attachment in `web/tests/data-values.spec.ts` and the main body in `web/tests/formats.spec.ts`. An article with a non-downloadable attachment grants no access to the region of its embedded PDF.
