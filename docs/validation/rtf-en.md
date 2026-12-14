# Check the RTF reader

## Reproduce with synthetic data

In the project Python environment, from the repository root, use `tests/data/support.rtf` (8,256 bytes) and `tests/data/capture.rtf` (20,954 bytes). The optional first command rebuilds both on a test machine with LibreOffice. Exported bytes may vary. Open only synthetic files on an isolated machine. In LibreOffice 26.8 alpha, the PDF export of the first file shows both regional response times, the INC-0427 footnote, the endnote and cell B2. The second shows the 15 minute P1 response time without the two other markers outside the crop.

```sh
python -m docs.validation.fixtures.make_rtf
uv venv --python 3.12 .local/rtf-eval
uv pip install --python .local/rtf-eval/bin/python striprtf==0.0.35
for file in support capture; do
  .local/rtf-eval/bin/python -m docs.validation.fixtures.bench_rtf striprtf "$file"
  .venv/bin/python -m docs.validation.fixtures.bench_rtf native "$file"
done
make check
```

## Source checks

In `tests/test_word_sources.py`, ask “Quel délai pour le support P1 France ?” and “France P1 support delay?”. Only paragraph 6 under Atlas France › Escalade qualifies. In `tests/test_slide_capture.py`, ask “Quel délai pour P1 ?” and “P1 response time?” for illustration 1 in part 2. Exact evidence goes from 0/4 to 4/4 in the top five lexical and hybrid results with test models. Each target ranks first. Checks include model context and revocation. `tests/test_rich_text.py` reproduces inherited hidden formatting whose text previously reached the passage.

## Comparison

Apple M5 Pro Mac, 64 GiB, Python 3.12.16. Use a fresh process for each reader and file. Warm up once, then read the bytes in memory 50 times excluding OCR and startup. The built-in reader produces structured blocks with the picture ready for recognition. The text converter [striprtf 0.0.35](https://pypi.org/project/striprtf/0.0.35/) (BSD-3-Clause) returns the hidden marker in the first file, omits the note and returns no image for the second file. These calls measure different outputs. Peak resident memory includes the process and its dependencies. No extra worker dependency. The arm64 test images including the interface measured 252,855,475 and 252,868,750 bytes before and after the reader change.

| Reader | File | Median ms | p95 ms | Total CPU ms | Peak bytes |
| --- | --- | ---: | ---: | ---: | ---: |
| striprtf | support | 0.355 | 0.378 | 18.00 | 22 233 088 |
| Corporate RAG | support | 0.914 | 1.014 | 46.37 | 38 846 464 |
| striprtf | capture | 2.322 | 2.394 | 116.40 | 22 020 096 |
| Corporate RAG | capture | 0.620 | 0.680 | 31.45 | 40 615 936 |

In a separate worker run the three isolated per-part calls, including French and English Tesseract, took 961 ms in total. The picture took 362 ms. The 1,587 × 244 region yielded “P1 sous 15 minutes”. This clean sample does not measure general accuracy. Floating shapes, nested grids and ambiguous pictures require a verified export. See the [RTF format overview](https://www.loc.gov/preservation/digital/formats/fdd/fdd000473.shtml) and [picture destinations and controls](https://www.biblioscape.com/rtf15_spec.htm).
