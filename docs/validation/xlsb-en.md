# Verify an XLSB workbook

## Files and checks

1. Run `make check`. SheetJS CE 0.20.3 (Apache 2.0) writes the synthetic `tests/data/atlas.xlsb` with implicit column positions. To regenerate from the repository root, run `node scripts/make-xlsb.cjs /path/to/package/dist/xlsx.full.min.js`. The script checks the distribution SHA-256. The optional generator is excluded from the application and CI.
2. `tests.xlsb.workbook()` writes the same cells with explicit columns. D12 now contains a calculation of 100 + 200 with a deliberately different saved result. Check all 22 visible cells in both variants in `tests/test_xlsb.py`. Column C, row 13, the hidden format in G12 and the 2027 sheet do not appear in passages. F12 holds an error.
3. Run `tests/test_sheet_context.py` and `web/tests/sheet-context.spec.ts`. The API previously rejected the file. With the new reader, D12 on Tarifs 2026 ranks first for both French and English questions in lexical and hybrid search. Row A12:E12 shows **149 € HT**. No passage from the sibling team or wrong folder reaches the model. Revocation prevents access. On the six reference questions, Recall@5 remains 5/6 for lexical and 6/6 for hybrid search.

## Comparison

Apple M5 Pro Mac, Python 3.12.16. Start a fresh process for each reader, load the bytes in memory, warm up once and run 50 reads per file, compact first and standard second. Read the first two sheets using `CalamineWorkbook.from_filelike` and `to_python(skip_empty_area=False)`, `open_workbook` and `rows()`, or `service.extract.parse("xlsb", data)`. Check D12 and the presence of the MASKED marker. Both candidate libraries return a missing amount for compact input and 149 without its unit for standard input. Both return hidden values through these calls. The selected reader handles both variants, removes hidden values and builds typed passages.

Pairs indicate compact / standard. CPU time covers all 50 reads. Peak resident memory includes the entire process and its dependencies. The comparison applies to these calls and files only. Do not extrapolate to large workbooks.

| Reader | CPU ms | Median ms | p95 ms | Peak resident bytes |
| --- | --- | --- | --- | --- |
| python-calamine · MIT | 2.5 / 2.4 | 0.044 / 0.047 | 0.086 / 0.062 | 19 546 112 / 19 890 176 |
| pyxlsb · LGPLv3+ | 39.2 / 38.3 | 0.826 / 0.754 | 1.099 / 1.212 | 18 497 536 / 18 513 920 |
| Corporate RAG | 19.3 / 18.9 | 0.357 / 0.365 | 0.564 / 0.498 | 39 600 128 / 39 600 128 |

No additional worker dependencies. The local arm64 worker image measured 240,045,033 bytes before and 240,059,253 bytes after adding the reader, including the interface and documentation. Run `make measure-sheets` for the isolated six-format measurement. Conditional formatting, drawings and special sheets are outside coverage. When in doubt, verify values in a trusted copy and produce a redacted export.

[MS-XLSB](https://learn.microsoft.com/en-us/openspecs/office_file_formats/ms-xlsb/acc8aa92-1f02-4167-99f5-84f9f676b95a) · [BrtRowHdr](https://learn.microsoft.com/en-us/openspecs/office_file_formats/ms-xlsb/b68fcd32-e1bc-4c2f-8a39-26ff10c646f5) · [python-calamine 0.10.0](https://pypi.org/project/python-calamine/0.10.0/) · [pyxlsb 1.0.10](https://pypi.org/project/pyxlsb/1.0.10/) · [SheetJS CE 0.20.3](https://cdn.sheetjs.com/xlsx-0.20.3/xlsx-0.20.3.tgz)
