# Finding evidence in a tagged PDF

## Protocol

On an Apple M5 Pro Mac, compare the SQL query from `8746bd4` with this revision on the same data and profile. PostgreSQL 17 with pgvector runs in a local container. Both French and English questions in [test_tag_search.py](../../tests/test_tag_search.py) concern a two-page PDF. Only the tag connects the question term to the document. The first page contains the company name and the second gives the response time. A sibling team has a competing document. Check the expected page in the top five, the text sent, the citation and denial after revocation. Both profiles use deterministic generation.

## Results

| Profile | Page 2 in top five, before → after | Correct citations, before → after | Median, before → after | p95, before → after | Searches/s, before → after |
| --- | --- | --- | --- | --- | --- |
| Deterministic | 0/2 → 2/2 | 0/2 → 2/2 | 11.70 → 11.86 ms | 12.37 → 12.45 ms | 86.01 → 84.86 |
| Multilingual MiniLM, quantized ONNX, CPU | 2/2 → 2/2 | 2/2 → 2/2 | 13.75 → 13.59 ms | 17.39 → 15.46 ms | 70.38 → 72.34 |

Each timing covers 40 sequential warm searches per variant. Measurements include authentication, authorization, encoding and search filtered to the single document, excluding HTTP and generation. Peak resident memory of the Python process across the comparison was 1,083.69 MiB. These small samples cannot establish a speed improvement. They do not measure VPS load.

## Regression checks and limitations

Across six questions on the [eight reference documents](../../tests/test_knowledge.py), hybrid Recall@5 stays at 6/6 with fixture vectors. MiniLM stays at 5/6 without tags. The query “urgent” alone misses both P1 procedures. Adding that tag to both gives 6/6 before and after. A short first page can contain a genuine answer. Ranking preserves direct matches. Never treat a tag as evidence.

Run `make check` on the disposable instance. For the workflow, see `/aide?lang=en#tag-query` and operations `/docs/api?lang=en#search` and `/docs/api?lang=en#get_citation`. The retrieval check does not exercise a live generation provider.
