# Verify a binary PowerPoint file

## Source and result

1. Run `make check`. The `tests/data/atlas.ppt` fixture comes from the same three-page document as its ODP and PPTX counterparts. To rebuild it, run `python docs/validation/fixtures/make_ppt.py "$SHEETJS"` in a working copy. LibreOfficeDev 26.8.0.0.alpha0 writes a synthetic PPT. The standalone SheetJS CE 0.20.3 distribution (Apache 2.0) referenced by SHEETJS is checked by digest. It strips the thumbnail and file properties. The PowerPoint and current user streams remain identical. CI uses the checked-in 20,480-byte file.
2. Check for 15 passages. The hidden second slide, notes and deleted shapes supply no evidence. Block 2 on slide 3 lists the Belgian price of 179 € HT. Cell B2 in block 3 must show **149 € HT** for France with a term of 12 months in the same row. The most recent edit directory supersedes old references. A cycle or ambiguous grid stops extraction.
3. In `tests/test_presentations.py`, ask for the 2026 Pro price in France in both languages. Before this change, the file was rejected and no source could be retrieved. With the new reader, the expected B2 ranks first for both questions in lexical and hybrid search (Recall@5 of 2/2 per mode). `tests/test_powerpoint.py` checks original download denial in preview-only mode and direct access from a different organization. `web/tests/slide-tables.spec.ts` opens the evidence by keyboard.

## Picture on the first slide

1. To reproduce the second 31,744-byte file, run `PYTHONPATH=. .venv/bin/python docs/validation/fixtures/make_ppt.py "$SHEETJS" capture`. This mode converts the presentation from `tests/slide_capture.py` and also compares the picture stream before and after compaction. The LibreOffice rendering of the PPT was checked with a temporary profile. The line “P1 sous 15 minutes” is visible. The crop excludes 999 and a white rectangle covers 777. The second slide is hidden.
2. Run `make check`. In `tests/test_ppt_capture.py`, check the identity, index and range of each reference. Verify that the second identifier takes precedence for JPEG and that inconsistent payloads and type declarations cause rejection. On the two questions in `tests/test_slide_capture.py`, Recall@5 rises from 0/2 to 2/2. The source ranks first in both lexical and hybrid search. The sibling team's document stays out of the context.
3. In `web/tests/camera-scans.spec.ts`, approve the transcript, reopen block 2 of slide 1, then revoke access with the panel open. On the same Mac with a 4-vCPU arm64 worker, French and English Tesseract took 308 ms to read this slide including subprocess startup. The three pages produced 2, 0 and 14 passages respectively. The worker group reached 230,625,280 bytes of memory including the complete read and preview. This single run used a clean image without remote inference.

[Pictures](https://learn.microsoft.com/en-us/openspecs/office_file_formats/ms-ppt/150a72bc-487f-467e-994e-01270dfaf9bf) · [pib](https://learn.microsoft.com/en-us/openspecs/office_file_formats/ms-odraw/a12e8c5e-a764-49d5-b407-c27bf933920d) · [OfficeArtFBSE](https://learn.microsoft.com/en-us/openspecs/office_file_formats/ms-odraw/2f2d7f5e-d5c4-4cb7-b230-59b3fe8f10d6) · [OfficeArtBlipPNG](https://learn.microsoft.com/en-us/openspecs/office_file_formats/ms-odraw/7af7d17e-6ae1-4c43-a3d6-691e6b3b4a45) · [OfficeArtBlipJPEG](https://learn.microsoft.com/en-us/openspecs/office_file_formats/ms-odraw/704b3ec5-3e3f-425f-b2f7-a090cc68e624)

## Comparison

Run these commands separately on the Apple M5 Pro Mac with Python 3.12.16. The second method converts only this synthetic presentation to ODP in LibreOfficeDev and reads the ODP output. Cells converted to lists remain addressable. The service runs no external conversion.

```sh
PYTHONPATH=. .venv/bin/python docs/validation/fixtures/bench_ppt.py ppt
PYTHONPATH=. .venv/bin/python docs/validation/fixtures/bench_ppt.py odp
```

Use a fresh process for each method. Perform one warm-up followed by ten timed reads from disk. CPU covers all ten reads with result verification, including the converter when present. The peak is the highest resident memory of an individual process reported on macOS, including start-up. The p95 is the nearest rank, here the maximum of ten measurements.

| Reader | CPU ms | Median ms | p95 ms | Peak RSS in bytes |
| --- | --- | --- | --- | --- |
| olefile 0.47 · BSD + Corporate RAG | 7.828 | 0.778 | 1.150 | 39 157 760 |
| LibreOfficeDev · MPL 2.0 + ODP | 5 207.008 | 553.334 | 611.032 | 120 569 856 |

Both methods recovered the expected cells. The direct reader reuses the existing olefile dependency. The arm64 worker image, including the interface and documentation, changed from 241,030,036 to 241,410,144 bytes according to Docker image inspect. LibreOfficeDev occupies 423,908 KiB on this Mac and is absent from the image. These timings describe one file and exclude embeddings. These measurements cover the native text and tables. The screenshot run above measures OCR separately.

[MS-PPT](https://learn.microsoft.com/en-us/openspecs/office_file_formats/ms-ppt/5bda8009-6612-4679-a6eb-6fb83cbcf195) · [SlideShowSlideInfoAtom](https://learn.microsoft.com/en-us/openspecs/office_file_formats/ms-ppt/10dc4455-c5d8-4720-8646-8cde8644a040) · [MS-ODRAW](https://learn.microsoft.com/en-us/openspecs/office_file_formats/ms-odraw/376e9c97-16df-45f2-bd6b-a67ba657ef4c) · [LibreOffice](https://www.libreoffice.org/about-us/licenses/)
