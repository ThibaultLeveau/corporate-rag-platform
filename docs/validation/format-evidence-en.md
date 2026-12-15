# From file to evidence in 71 formats

Both runs on 14 December 2026 ranked the expected passage first in hybrid search for 142 of 142 questions. Each stack located the evidence in all 71 files with no empty publications. All 71 citations opened the correct passage and version, and all 71 downloads matched the original bytes. All 146 forbidden direct reads returned 404. The [V1 comparison](reference-search-en.md) uses a separate corpus.

## Reproduce the results

After `make install`, run `make measure-formats` followed by `REFERENCE_PROFILE=minilm make measure-formats`. Reserve local ports 55484 and 18521 for these disposable Docker stacks with cgroup v2. The second profile installs pinned weights for local inference. CI and `make check` verify results with test vectors. Each `evidence` line shows the suffix, work in milliseconds, memory in bytes and the lexical and hybrid ranks, French then English. Zero means missing. Evidence outside the top five in either search fails the check.

- The [corpus](../../tests/format_cases.py) specifies one fact per suffix and its location before search. The [scenario](../../tests/measure_formats.py) checks suffixes against the capabilities published by the API and the server’s document type. HTTP uploads use four fictional organizations, an API team and titles without search terms. Tesseract reads French and English with a threshold of 60. Each batch has a 180-second monitoring window after submission.
- Each organization contains the same six competing publications and a decoy published by the Réseau team. Without a file selection, lexical and hybrid searches check that every returned passage belongs to a readable document. A second account tries to open each citation and each original. The first account tries to read all four decoys.
- Measured ranks use a selection of the target document and the six competitors to avoid copies of the same procedure in multiple formats. Two questions per file give 142 opportunities to find the evidence in the top five for each mode. The search API is also checked in French for each file. The measurements exclude generated answers.

## Files and limits

| Suffixes | Expected location and sample limits |
| --- | --- |
| `.pdf` | Page 2, top region and native text. Separate evaluations for [scans and digits](pdf-scans-en.md) and [layers](pdf-layers-en.md). |
| `.docx` `.doc` `.odt` `.rtf` `.pages` | Block 6, Atlas France then Escalade. Separate checks cover [notes and tables](word-en.md). |
| `.xlsx` `.xlsb` `.numbers` `.xls` `.ods` `.csv` `.tsv` | D12 and 149 € HT in the first two, 149 € in the France table in Numbers. B2 at 15 % in XLS, AA5 in ODS, B2 at 15 minutes in both delimited files. [Bilingual headings](bilingual-cells-en.md). |
| `.pptx` `.ppt` `.odp` `.key` | B2 at 149 € HT on slide 3, or 2 in [Keynote](keynote-en.md). The reference identifies the table, with no animation playback. |
| `.png` `.jpg` `.jpeg` `.webp` `.tif` `.tiff` `.bmp` `.gif` `.heic` `.heif` | Page 1, position, confidence and 15-minute text. Each [image](images-en.md) in this set is clear and upright. |
| `.svg` `.drawio` `.vsdx` | Shape fr-escalation on page 1, response and 5 on page 2. Labels only, no inference about [connections](visio-en.md). |
| `.txt` `.md` `.html` `.htm` `.xhtml` `.adoc` `.asciidoc` `.rst` `.tex` `.latex` `.epub` | Same block and path as word processing. [Structured excerpts](handbooks-en.md) without compiling or executing content. |
| `.json` `.jsonl` `.yaml` `.yml` `.ini` `.toml` `.xml` `.dita` `.ditamap` `.log` | [Pointer and line](data-values-en.md) for the first six, element path for XML and DITA, lines 5–7 for the log. No external resolution. |
| `.py` `.js` `.ts` `.tsx` `.jsx` `.sql` `.java` `.sh` `.css` `.go` `.rs` `.c` `.cpp` `.h` `.cs` `.php` `.rb` | Language, line range and INC-0427 identifier. [Source files](source-code-en.md) read as text without execution. |
| `.eml` `.msg` `.mbox` | Line 1 of Délais.txt in the second attachment of the first message, or the second message for [MBOX](mailbox-en.md). No mail service access. |

The six import suffixes [ZIP](archive-zip-en.md), [TAR, TAR.GZ, TGZ and GZ](archive-tar-en.md) and [7Z](archive-7z-en.md) produce entries for review before publication. [Articles](../../examples/article.py) have their own revisions. DOCM, XLSM and PPTM are explicitly rejected. These three categories are outside the 71 documents.

## Failure and correction

Before the [heading fix](bilingual-cells-en.md), “Incident P1 rate?” on XLS returned Atlas!B2 at rank 6 in both lexical and hybrid search with test vectors. With MiniLM, the ranks were 7 and 4. The check therefore failed on both stacks. Recall@5 reached 141/142 in both lexical runs, 141/142 in hybrid search with test vectors and 142/142 in hybrid search with MiniLM. After the fix, all four searches rank the cell first. All other expected passages remain in the top five.

In exploratory runs, the English question mentioned a discount absent from the “Taux” heading. Both versions in the comparison use the same question without that qualifier. The wide table check retains a separate example with “Taux de remise”. In CSV and TSV, a tie could also place the row label before the expected cell.

## Interpret the timings

Apple M5 Pro Mac, 64 GiB, ARM64 Linux Docker on Colima with 4 virtual CPUs and 7.74 GiB, Python 3.12, PostgreSQL 17.12 with pgvector, Tesseract 5.5.0. Other checks were running on the same host. Short inputs and a single file per suffix limit generalization. The p95 is the value at position ⌈0.95 × count⌉ in the sorted sample, the maximum in small groups. Rates divide the number of operations by their combined durations.

Work sums the timed diagnostic stages, excluding transfer and queue time. Reader peak reports the highest per-file resident memory recorded during isolated processing. For full transfer timings, see the [100-file run](binary-imports-en.md). Search times cover three additional hybrid calls per question after the first, for 426 measurements including session, access, vector computation and ranking from the Mac, excluding HTTP transport. All three ranks must be stable.

### Test vectors

| Family | Files | Lexical ≤5 | Hybrid ≤5 | Hybrid first | Work median / p95 (ms) | Files/s | Reader peak (MiB) | Search median / p95 (ms) | Queries/s |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Code | 17 | 34 | 34 | 34 | 223.0 / 231.0 | 4.47 | 44.2 | 6.509 / 7.862 | 150.55 |
| Data and XML | 10 | 20 | 20 | 20 | 232.0 / 465.0 | 3.61 | 45.3 | 6.431 / 7.350 | 154.18 |
| Diagrams | 3 | 6 | 6 | 6 | 382.0 / 412.0 | 2.58 | 52.1 | 6.432 / 8.034 | 153.22 |
| Images | 10 | 20 | 20 | 20 | 342.0 / 368.0 | 2.92 | 52.6 | 6.320 / 7.479 | 154.77 |
| Mail | 3 | 6 | 6 | 6 | 273.0 / 283.0 | 3.66 | 49.6 | 7.006 / 8.241 | 143.61 |
| PDF | 1 | 2 | 2 | 2 | 569.0 / 569.0 | 1.76 | 73.4 | 6.753 / 7.261 | 147.04 |
| Spreadsheets | 7 | 14 | 14 | 14 | 243.0 / 272.0 | 4.05 | 43.2 | 6.198 / 8.642 | 152.47 |
| Presentations | 4 | 8 | 8 | 8 | 661.0 / 731.0 | 1.60 | 42.8 | 6.837 / 7.456 | 147.04 |
| Text and publishing | 11 | 22 | 22 | 22 | 256.0 / 279.0 | 4.02 | 46.2 | 6.819 / 11.831 | 135.50 |
| Word processing | 5 | 10 | 10 | 10 | 242.0 / 268.0 | 4.05 | 43.2 | 6.680 / 7.851 | 147.18 |
| All | 71 | 142 | 142 | 142 | 243.0 / 569.0 | 3.42 | 73.4 | 6.563 / 8.241 | 148.56 |

### Quantized multilingual MiniLM on CPU

| Family | Files | Lexical ≤5 | Hybrid ≤5 | Hybrid first | Work median / p95 (ms) | Files/s | Reader peak (MiB) | Search median / p95 (ms) | Queries/s |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Code | 17 | 34 | 34 | 34 | 231.0 / 256.0 | 4.29 | 44.2 | 8.527 / 11.345 | 111.94 |
| Data and XML | 10 | 20 | 20 | 20 | 234.0 / 477.0 | 3.56 | 45.3 | 8.247 / 10.947 | 112.96 |
| Diagrams | 3 | 6 | 6 | 6 | 377.0 / 399.0 | 2.61 | 52.1 | 8.311 / 13.404 | 109.86 |
| Images | 10 | 20 | 20 | 20 | 352.0 / 373.0 | 2.86 | 52.4 | 8.006 / 9.228 | 120.72 |
| Mail | 3 | 6 | 6 | 6 | 314.0 / 342.0 | 3.21 | 49.6 | 8.828 / 11.746 | 107.70 |
| PDF | 1 | 2 | 2 | 2 | 559.0 / 559.0 | 1.79 | 73.4 | 7.890 / 9.836 | 120.45 |
| Spreadsheets | 7 | 14 | 14 | 14 | 265.0 / 284.0 | 3.95 | 43.2 | 8.367 / 9.869 | 117.62 |
| Presentations | 4 | 8 | 8 | 8 | 684.5 / 742.0 | 1.55 | 42.9 | 8.567 / 9.554 | 114.88 |
| Text and publishing | 11 | 22 | 22 | 22 | 273.0 / 306.0 | 3.74 | 46.2 | 9.313 / 12.964 | 100.70 |
| Word processing | 5 | 10 | 10 | 10 | 258.0 / 287.0 | 3.75 | 43.2 | 8.636 / 10.074 | 115.04 |
| All | 71 | 142 | 142 | 142 | 258.0 / 559.0 | 3.30 | 73.4 | 8.511 / 11.435 | 112.03 |

Peak memory for the API, worker and database containers respectively reached 171.7 / 178.0 / 172.3 MiB with test vectors and 734.6 / 720.3 / 150.9 MiB with MiniLM. The cgroup counters include setup and HTTP requests, exclude the client and measurement process on the Mac and may peak at different times. Adding these maxima would overstate concurrent usage if the peaks occurred at different times.
