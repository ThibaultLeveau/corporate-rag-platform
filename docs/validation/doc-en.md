# Check a binary Word document

## Sources and reproduction

Run `make check` in a working copy with the Python environment activated. The synthetic files in `tests/data` require no office suite for testing. The first command below is only needed to rebuild them from two fictitious FODT documents and an RTF file. LibreOfficeDev 26.8 alpha converts the three sources using a temporary profile. SHEETJS points to the standalone xlsx.full.min.js from SheetJS CE 0.20.3 (Apache 2.0). The script checks its hash, removes the properties and thumbnail and compares the WordDocument, 1Table and Data streams byte for byte. Open only the synthetic fixtures in an isolated LibreOffice environment to check PDF renders before and after cleanup.

```sh
python -m docs.validation.fixtures.make_doc "$SHEETJS"
for file in support capture; do
  for reader in native textutil; do
    python -m docs.validation.fixtures.bench_doc "$reader" "$file"
  done
done
```

## Evidence

1. In `support.doc` (11,776 bytes), check 14 passages including two regional response times, the INC-0427 footnote, the endnote and four cells including 12 hours in B2. Hidden text and bytes outside the active story must be absent. In `capture.doc` (20,480 bytes), the image uses a SHAPE field and a placement record. In `inline.doc` (18,944 bytes) it is embedded directly. The reference render retains “P1 sous 15 minutes” and excludes the top and right margins. On the first illustrated file, Tesseract FR/EN on the arm64 worker returned this exact text in passage 3, part 2. The opened region measures 1,587 × 245 pixels.
2. Upload failed before 0058. After indexing, the section and picture questions in `test_word_sources` and `test_slide_capture` require the right evidence at rank one in French and English for both lexical and hybrid search. A sibling team publishes a misleading delay. Verify its absence from context and denials after revocation. In `word-sections.spec.ts` check both notes and the return to the passage. In `camera-scans.spec.ts` check the picture region before and after publication.
3. In `test_binary_word.py` shift a formatting boundary by one byte, alter the drawing instruction or replace an identifier. Each error must produce `invalid_file`. Check encryption, resource limits and incomplete attachment reading separately.

## Comparison

Apple M5 Pro Mac, macOS 27.2.1, Python 3.12. One warm-up followed by 50 reads of the same buffer with a stable result, excluding OCR and network. The native reader runs in Python with the existing olefile 0.47 (BSD) dependency. The proprietary system tool textutil starts once per read. Elapsed time includes startup and CPU includes child processes. Peak resident memory covers Python for the first reader and the children for the second. These measurements reflect two distinct usage patterns.

| File and reader | CPU ms | Median ms | p95 ms | Peak bytes |
| --- | --- | --- | --- | --- |
| support.doc · native | 25.88 | 0.505 | 0.572 | 39 944 192 |
| support.doc · textutil | 787.34 | 48.280 | 50.607 | 7 798 784 |
| capture.doc · native | 14.68 | 0.284 | 0.345 | 39 698 432 |
| capture.doc · textutil | 776.54 | 48.215 | 49.733 | 7 831 552 |

Both readers skip the hidden marker and retrieve the note. Plain text from textutil loses cell coordinates and the picture region for recognition. This macOS tool stays outside the Linux application. The local arm64 worker image including UI and documentation grew from 252,868,750 to 253,670,889 bytes at the first illustrated check. Request a verified DOCX or PDF export for complex or earlier files.

[Word (.doc) Binary File Format](https://learn.microsoft.com/openspecs/office_file_formats/ms-doc/ccd7b486-7881-484c-a137-51170af7cc22) · [Retrieving Text](https://learn.microsoft.com/en-us/openspecs/office_file_formats/ms-doc/01d5d8c4-cf9c-4ef9-80fd-439e763cfe01) · [Character Properties](https://learn.microsoft.com/en-us/openspecs/office_file_formats/ms-doc/7022285b-9621-42e9-ad4d-4e02c115ef18) · [PICFAndOfficeArtData](https://learn.microsoft.com/en-us/openspecs/office_file_formats/ms-doc/dedb7505-8cc4-4053-aa2d-431b18d4bd97) · [PlcfSpa](https://learn.microsoft.com/en-us/openspecs/office_file_formats/ms-doc/e98fe93c-d57f-4d9b-a519-30e6acbdd414) · [olefile 0.47](https://pypi.org/project/olefile/0.47/)
