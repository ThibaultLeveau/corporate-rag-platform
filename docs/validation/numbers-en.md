# Check two Numbers tables

## Scenario

1. Run `make check`. The synthetic file `tests/data/atlas.numbers` was produced with numbers-parser 4.23.2. To regenerate the data from the root of a working copy, use `uv run --locked --script docs/validation/fixtures/make_numbers.py`. Internal identifiers may change. The generator and its lock file stay outside the image and CI.
2. On Tarifs 2026, read D12 in Belgique and then France. Expect **179 €** and **149 €**. The reader returns 26 visible cells. Column C and row 13 in both tables produce no passages. The test also covers hidden sheets, positions by identifier, duplicate table names, a formula without a result, a saved zero, encryption, duplicates and decompression lengths.
3. Before this reader, both questions in `tests/test_numbers.py` failed at upload. After indexing, France D12 ranks first in French and English in lexical and hybrid search. Reference Recall@5 remains 5/6 and 6/6. The sibling team stays out of the context. In `web/tests/sheet-context.spec.ts`, open the citation and row A12:F12. Check 12 months, the date 2026-01-01 and the 15 % discount. Removing team membership closes the source.

## Comparison

Apple M5 Pro Mac, Python 3.12.16, one fresh process per reader. Open the file from disk, warm up once, then run 50 reads and verify each result. Time `Document(path)` and `rows(values_only=True)` for both tables, or `service.extract.parse("numbers", path.read_bytes())` followed by table, address and value tuples. The first call returns 149 without its unit and includes hidden markers. The second builds typed passages, keeps the currency and filters the cells. CPU covers 50 reads and peak resident memory includes dependencies. These numbers do not predict the cost of complex files.

| Reader | CPU ms | Median ms | p95 ms | Peak resident bytes |
| --- | --- | --- | --- | --- |
| numbers-parser · MIT | 405.9 | 7.717 | 8.554 | 101 433 344 |
| Corporate RAG | 722.6 | 14.363 | 15.522 | 40 271 872 |

The native reader uses more CPU time on this file. It bounds decoding before building cells, processes sparse rows and adds no worker libraries. Local arm64 images measure 240,059,253 then 240,280,787 bytes including UI and documentation. Run `make measure-sheets` to measure seven formats in the isolated process. Export pivot, filtered or grouped tables as simple tables first. Conditional formatting cannot enforce access control.

[iWork](https://github.com/obriensp/iWorkFileFormat/blob/master/Docs/index.md) · [Snappy](https://github.com/google/snappy/blob/main/format_description.txt) · [Protocol Buffers](https://protobuf.dev/programming-guides/encoding/) · [numbers-parser 4.23.2](https://pypi.org/project/numbers-parser/4.23.2/)
