# Finding a cell at the end of a wide row

## Protocol

On an Apple M5 Pro Mac with PostgreSQL 17 and pgvector in a container, run `make check` after installation. The [scenario](../../tests/test_bilingual_cells.py) publishes one 42-column CSV per question. Column A identifies a P1 incident and a P10 incident. Forty other columns repeat the term Incident. AP2 contains the expected answer with its original label and value. Passage identifiers vary between databases and can break score ties.

To isolate the comparison, keep the same tests in two worktrees, before and after the change to `service/retrieval.py`. In each disposable test script environment with migrations applied and no other work in this database, run `python -m pytest -q -s tests/test_bilingual_cells.py`. Repeat on a fresh stack after `bash scripts/local-model.sh`, with `MODEL_DIR="$PWD/.local/minilm"` and `EMBEDDING_MODEL=paraphrase-multilingual-MiniLM-L12-v2` exported. The second pass uses quantized local embeddings on CPU. No generation calls. The check fails on the previous reader.

## Ranks before and after

A dash means absent from all eight results. All four series use the same originals. The two lexical columns can differ on ties due to allocated identifiers. Lexical ranking uses no vectors.

| Heading | Question | Test lexical | Test hybrid | MiniLM lexical | MiniLM hybrid |
| --- | --- | ---: | ---: | ---: | ---: |
| Delay | Quel délai pour un incident P1 ? | — → 1 | — → 1 | — → 1 | — → 1 |
| Délai | What is the P1 incident delay? | — → 1 | — → 1 | — → 1 | — → 1 |
| Taux | Incident P1 rate? | — → 1 | — → 1 | — → 1 | — → 1 |
| Taux de remise | Incident P1 discount rate? | — → 1 | — → 1 | — → 1 | — → 1 |
| Rate | Quel taux pour l’incident P1 ? | — → 1 | — → 1 | — → 1 | — → 1 |
| Délai | Quel délai pour un incident P1 ? | 1 → 1 | 1 → 1 | 2 → 1 | 1 → 1 |
| Price | What is the price for incident P1? | 1 → 1 | 1 → 1 | 1 → 1 | 1 → 1 |
| Recall@5 | 7 | 2/7 → 7/7 | 2/7 → 7/7 | 2/7 → 7/7 | 2/7 → 7/7 |

## Interpretation and limits

A tie between the label and the value can also put A2 above B2 in two columns. The CSV and TSV cases check the B2 citation, row, saved rank, replacement of 15 by 35 minutes and denial of the previous source. A sibling team and another folder supply the same terms. The test requires all their passages to stay outside the selection.

Equivalents apply to explicitly covered headings with at least one row term and the remaining criteria in the same cell. A generic rate alone cannot give a discount rate this ranking signal. A year appearing only in the value cannot supply it either. Other search criteria can still suggest related passages. Check the sheet, date and unit before using a figure. This small series targets row ambiguity. For the V1 corpus, see the [separate comparison](reference-search-en.md).
