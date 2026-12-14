# Word and Writer sections

## Reproduce with synthetic data

From the repository root in the project Python environment on macOS, use `tests/data/support.docx` and `tests/data/support.odt`. Both come from one flat ODT source. Rebuild them with `python docs/validation/fixtures/make_word.py` on a test machine with LibreOffice. Internal identifiers, fonts and thumbnails can vary. A PDF export with LibreOffice 26.8 alpha shows both response times, both notes and the 12-hour cell without the text hidden by style. LibreOffice is only used to generate and inspect the two files.

```sh
python -m docs.validation.fixtures.bench_word docx
python -m docs.validation.fixtures.bench_word odt
make check
```

The test in `tests/test_word_sources.py` checks fourteen visible blocks or cells including paragraphs 3 and 6, notes 7 and 10 and cell B2 in the first table. The questions “Quel délai pour le support P1 France ?” and “France P1 support delay?” target the single paragraph “Support P1 sous 15 minutes.” under “Atlas France › Escalade”. A passage mixing both countries or missing that path fails. A competing 400-minute result belongs to a sibling team.

## Results

Across two files and two questions, Recall@5 for this precise evidence rises from 0/4 to 4/4 for lexical and from 0/4 to 4/4 for hybrid retrieval with deterministic embeddings. After splitting the blocks, before changing ranking, the passage was second or third in lexical search and first in hybrid search. After adding independent text and heading matches, it ranks first on all eight searches. The common reference set stays at 5/6 for lexical and 6/6 for hybrid retrieval. Context checks verify the exclusion of hidden material and the sibling team. Both the source and its neighbors become inaccessible on revocation.

On an Apple M5 Pro Mac with 64 GiB, each measurement runs the isolated extractor with the bytes already in memory. Timings include subprocess startup and response validation. CPU and memory refer to cumulative child process CPU time and maximum resident memory reported by macOS. The 95th percentile is the 19th of 20 sorted times. Measurements exclude database access, generation and embeddings.

| Format | Bytes | Verified reads | Median ms | 95th percentile ms | CPU ms | Peak bytes |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| DOCX | 7,565 | 20/20 | 108.5 | 112.5 | 2,084.5 | 40,173,568 |
| ODT | 10,860 | 20/20 | 110.3 | 115.2 | 2,127.2 | 40,091,648 |

## Limits

Both readers use the existing protected XML dependency. They follow body order, declared headings, list items, text and referenced notes. Paragraphs have no printed page number. Floating objects, headers and footers, comments and dynamic field results are excluded. Use a verified PDF for graphical columns and unsupported pictures. Recognized hidden styles are excluded from search. Graphic masks and character colors cannot prove that an original has been redacted. Choose a verified copy before uploading.

Structural references for [outline levels](https://learn.microsoft.com/en-us/dotnet/api/documentformat.openxml.wordprocessing.outlinelevel?view=openxml-3.0.1), [run properties](https://learn.microsoft.com/en-us/dotnet/api/documentformat.openxml.wordprocessing.runproperties?view=openxml-3.0.1), [notes](https://learn.microsoft.com/en-us/dotnet/api/documentformat.openxml.wordprocessing.footnote?view=openxml-3.0.1), [rows](https://learn.microsoft.com/en-us/dotnet/api/documentformat.openxml.wordprocessing.tablerowproperties?view=openxml-3.0.1) and the [ODF schema](https://docs.oasis-open.org/office/OpenDocument/v1.3/os/part3-schema/OpenDocument-v1.3-os-part3-schema.html).

## Inline pictures

Run `python -m docs.validation.fixtures.make_word_pictures` on a test machine with LibreOffice. Both `tests/data/capture.docx` and `tests/data/capture.odt` contain the same three parts. The 1,400 × 640 pixel PNG includes two synthetic markers in the cropped margins and a separate description. An independent PDF export confirms the 15 minute line. In `tests/test_word_pictures.py`, the 2,600 × 990 preview matches every pixel of the resized reference crop. External links, unknown alternatives and unverifiable layouts are rejected.

Run `make check`. For “Quel délai pour P1 ?” and “P1 response time?”, passage 3 was absent from the top five for both files. It now ranks first in all four lexical cases and all four hybrid cases, with no margins, description or private 90 minute delay. Checks include download and region access under preview only, correction, revocation and a partial publication whose answer retains the warning about the omitted part.

In an isolated arm64 Linux worker on the same Mac with French and English Tesseract and the files in memory, three consecutive per-part reads took 916 ms in total for DOCX and 962 ms for ODT. One run per file. Each part starts a separate process. The pictures took 348 and 352 ms respectively. Both 1,587 × 245 pixel regions yielded exactly “P1 sous 15 minutes”. The worker control group peaked at 246,112,256 bytes including image checks and the second full decoding. These two clean samples do not measure general accuracy.

See [source rectangle](https://learn.microsoft.com/en-us/dotnet/api/documentformat.openxml.drawing.sourcerectangle?view=openxml-3.0.1) and [inline drawing](https://learn.microsoft.com/en-us/dotnet/api/documentformat.openxml.drawing.wordprocessing.inline?view=openxml-3.0.1).
