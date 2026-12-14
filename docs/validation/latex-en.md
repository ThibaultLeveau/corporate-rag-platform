# Locate evidence in a LaTeX report

## Fixture and method

`tests/data/support.tex` is a synthetic 561-byte source. Read it under both .tex and .latex extensions. Two chapters use the same Escalade heading. The French paragraph contains bold styling, a nonbreaking space and a footnote reference. Also check list order, the second note and the formula. Metadata, a comment and a label contain three distinct decoys.

After `make install`, run both readers in separate processes without a TeX engine. The optional [pylatexenc 2.10](https://pypi.org/project/pylatexenc/2.10/) comparator (MIT) uses [LatexNodes2Text](https://pylatexenc.readthedocs.io/en/v2.10/latex2text/) defaults. Reserve it for this fixture with no included file access. The service uses the standard library and the existing block reader.

```sh
set -eu
echo 'e345e082ca48faed267d718e4df24711109b2f7849ec850ab315f11292082d77  tests/data/support.tex' | shasum -a 256 -c -
mkdir -p .local
scratch=$(mktemp -d .local/latex.XXXXXX)
uv venv --python 3.12 "$scratch/venv"
echo 'pylatexenc==2.10 --hash=sha256:3dd8fd84eb46dc30bee1e23eaab8d8fb5a7f507347b23e5f38ad9675c84f40d3' >"$scratch/requirements.txt"
uv pip install --require-hashes --python "$scratch/venv/bin/python" -r "$scratch/requirements.txt"
"$scratch/venv/bin/python" docs/validation/fixtures/bench_latex.py reference
PYTHONPATH=. .venv/bin/python docs/validation/fixtures/bench_latex.py
```

## Results and limitations

On an M5 Pro Mac with 64 GiB and Python 3.12.16, each tool performs one warmup followed by 100 in-memory reads. Per-read timing excludes comparison to the initial output. CPU time includes equality checks. Peak resident memory covers the full process including loaded modules. Measurements exclude startup, indexing and generation. The local arm64 worker image grows from 258,855,965 to 259,351,794 bytes with no new dependency.

| Reader | Median | p95 at rank 95 | Cumulative CPU | Peak bytes |
| --- | ---: | ---: | ---: | ---: |
| pylatexenc text | 0.903 ms | 0.987 ms | 89.4 ms | 27,770,880 |
| Service blocks | 0.195 ms | 0.222 ms | 21.3 ms | 39,256,064 |

The comparator text retains both response times and excludes all three decoys. It omits INC-0427 in the note, converts the fraction and loses line numbers. The service reader produces 13 blocks including both notes and the static formula. Printed layout, tables and custom macros require a checked export. These results cover this report only.

## Verification

Run `make check`. Across the four language and extension combinations in `tests/test_word_sources.py`, initial rejection with 422 gave 0/4 within the top five. Block 6 in the France chapter ranks first in lexical and hybrid search. Check lines 13 and 14, the 15 minutes and the INC-0427 note. Neither the 45 minutes for Belgium nor the sibling team’s 400 minutes should appear in the section. The shared corpus retains 5/6 and 6/6. Verify limits, the requested title, long text, linked files and attachments in `tests/test_latex.py`. Check denial after revocation and preview-only keyboard navigation in `web/tests/word-sections.spec.ts` and `tests/test_word_sources.py`.
