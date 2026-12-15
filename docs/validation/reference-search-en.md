# Retrieval on the released V1 publications

## Repeat the comparison

Use a clone with full history. After `make install`, make local port 55484 available and start Docker. The last command downloads and verifies the local weights if missing. No questions go to a remote service.

```sh
git cat-file -e dd68192247b986197e18221edb157b23ea82455b^{commit}
make measure-reference
REFERENCE_PROFILE=minilm make measure-reference
```

The script exports the specified V1 revision to a temporary directory, installs its uv lock and copies only the protocol and corpus into that directory. Each revision migrates a separate PostgreSQL 17 database with pgvector and publishes the eight untagged [reference texts](../../tests/reference_set.py). The [test](../../tests/test_reference_search.py) checks all eight passages, uses the same six questions and exercises answers through each API. CI runs only the current code with test doubles and no model download.

## Retrieved sources

Ranks from comparing schemas 0004 and 0088 with the concurrent membership check. Each pair follows source order. A dash means no match among the eight results. Equal scores can change order across databases because the IDs are new. All ten repetitions on unchanged data must return the same order.

| Question | Sources | Lexical V1 → V2, test | Hybrid V1 → V2, test | Lexical V1 → V2, MiniLM | Hybrid V1 → V2, MiniLM |
| --- | --- | --- | --- | --- | --- |
| REF-7421 | Guide | 1 → 1 | 1 → 1 | 2 → 1 | 2 → 1 |
| Incident P1 | Guide, Revision | 1,2 → 2,1 | 1,2 → 2,1 | 2,1 → 1,2 | 2,1 → 1,2 |
| contacts | Contacts | – → 1 | 1 → 1 | – → 1 | 2 → 1 |
| urgent | Guide, Revision | – → – | 1,2 → 2,1 | – → – | 6,7 → 6,7 |
| escalade | Escalation | 1 → 1 | 1 → 1 | 1 → 1 | 1 → 1 |
| sales | Sales | – → 1 | 1 → 1 | – → 1 | 1 → 1 |
| Recall@5 | Mean | 50 → 83.3% | 100 → 100% | 50 → 83.3% | 83.3 → 83.3% |

Recall@5 averages the fraction of expected sources found in the first five results for each question. Title indexing finds Contacts and Sales despite the French body text. The test double associates “urgent” with P1. MiniLM does not link them strongly enough from this text alone. The effect of [local tags](tagged-search-en.md) is measured separately without changing this baseline.

## Answers and access

Both versions with each profile return the two conflicting times for the French and English questions. All four citations open the correct passage, version and byte-identical file. All nine cross-organization reads or searches are denied. All four abstention checks pass without citations for Mars, an imported instruction, an invented source and a fabricated quote. All runs use deterministic generation. These checks do not measure writing quality from a remote model.

## Time and memory

Apple M5 Pro Mac arm64, Python 3.12, local database in Docker, quantized multilingual MiniLM on CPU. After one warm-up pass, each row and mode uses ten rounds of six questions. Each request runs from opening a SQL session to validating the ordered passages. This includes identity, access checks, any vector computation and ranking. HTTP, generation and citation opening are excluded. V1 computes a vector even in lexical mode. V2 skips it there. The p95 is the 57th of 60 times in ascending order. Sequential throughput uses summed durations. Peak resident memory covers the whole Python run, excluding PostgreSQL.

| Revision and profile | Lexical median / p95 (ms) | Requests/s | Hybrid median / p95 (ms) | Requests/s | Peak (MiB) |
| --- | ---: | ---: | ---: | ---: | ---: |
| V1 test | 4.533 / 4.696 | 219.26 | 5.107 / 5.231 | 196.25 | 227.9 |
| V2 test | 4.291 / 4.931 | 228.81 | 5.226 / 7.158 | 181.09 | 210.9 |
| V1 MiniLM | 5.890 / 6.868 | 165.86 | 5.694 / 7.456 | 170.32 | 836.2 |
| V2 MiniLM | 4.644 / 6.685 | 203.59 | 7.466 / 8.678 | 133.44 | 1099.1 |

Concurrent checks on the same host affect timings. Before grouping reads, hybrid V2 search used twelve SQL requests. It uses six for this corpus. The test median dropped from 8.913 to 5.226 ms. Hybrid V2 also evaluates long windows, titles and structured locations. The MiniLM memory increase and latency gap need a separate check. Eight texts cannot establish installation capacity.
