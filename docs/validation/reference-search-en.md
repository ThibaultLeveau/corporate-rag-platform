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

## Shared MiniLM vocabulary

Segmentation, inference and usage accounting now read one vocabulary per process. The [startup test](../../tests/test_shared_tokenizer.py) starts three splits and three encodings concurrently. It counted four reads before the fix and one afterwards. It checks padding and its mask, special tokens, evidence at the end of the text and rejection of an unsplit input longer than 128 tokens.

To compare vectors, keep this revision’s script and run it in each source tree with the same verified local weights. All five texts are synthetic. The test contacts neither a database nor a provider.

```sh
bash scripts/local-model.sh
export MODEL_DIR="$PWD/.local/minilm"
.venv/bin/python - < tests/measure_vocabulary.py
```

On the same Mac, the ten windows produce 384-dimensional vectors. SHA-256 fingerprints match across revisions for both windows (`5618135b5b01f762e8b7d38515c36e29b755ef3925ec24e962c744e838a1aa9b`) and vectors (`6b848e57c5ace38082d35d1cd8edec92c3abc182e33000e6430fd28503467609`). Peak memory for this standalone check drops from 1,044.1 to 772.5 MiB. Compare fingerprints on the same architecture and inference runtime version.

A new run of the eight-publication protocol used the same hardware and budgets. Tied pairs can change order. Per-question Recall@5 stayed unchanged. Every series produced four correct citations, four abstentions and nine denials.

| Revision and profile | Lexical median / p95 (ms) | Requests/s | Hybrid median / p95 (ms) | Requests/s | Peak (MiB) |
| --- | ---: | ---: | ---: | ---: | ---: |
| V1 test | 4.906 / 7.638 | 186.01 | 4.638 / 5.692 | 208.92 | 228.4 |
| V2 test | 5.147 / 7.033 | 186.06 | 5.665 / 8.328 | 162.41 | 216.2 |
| V1 MiniLM | 6.844 / 10.435 | 137.11 | 6.931 / 9.501 | 139.23 | 836.8 |
| V2 MiniLM | 4.604 / 8.322 | 200.79 | 6.795 / 7.176 | 146.54 | 828.1 |

With real embeddings, peak memory returns to the V1 level. The hybrid median remains close to V1 in this run. The deterministic series, which does not use this vocabulary, retains some ranking overhead. Do not extrapolate this difference to remote requests. The change preserves index profiles and checkpoints.

## Ranking cost and rank verification

On the same Mac, repeat the two commands at the top three times. For each series below, each column is the median of its three independent measurements, with 60 warm hybrid queries per measurement. “Before” uses V2 with bilingual headings and migration 0090. A and B use the same optimizations. Concurrent load varies. V1 provides a control. Peak memory covers the Python process for the eight-document corpus.

| Series | Profile | V1 hybrid median / p95 (ms) | V2 hybrid median / p95 (ms) | Requests/s V1 → V2 | Peaks V1 → V2 (MiB) |
| --- | --- | ---: | ---: | ---: | ---: |
| Before | test | 4.762 / 5.645 | 5.775 / 7.939 | 201.73 → 163.70 | 228.2 → 211.3 |
| Before | MiniLM | 6.253 / 7.773 | 7.113 / 10.052 | 153.11 → 133.40 | 837.0 → 829.1 |
| After A | test | 5.472 / 8.609 | 5.276 / 9.997 | 167.24 → 162.76 | 228.4 → 212.7 |
| After A | MiniLM | 6.949 / 9.981 | 6.586 / 7.948 | 131.91 → 148.67 | 837.5 → 830.2 |
| After B | test | 4.816 / 5.343 | 4.364 / 4.951 | 196.64 → 227.07 | 228.4 → 212.6 |
| After B | MiniLM | 7.139 / 7.891 | 6.285 / 7.910 | 135.47 → 155.72 | 837.4 → 830.2 |

Recall@5 is unchanged for both revisions in all three series, including ranks 6 and 7 for “urgent” with MiniLM without a tag. All four citations, four abstentions and nine denials remain correct. Both optimized series show a lower V2 hybrid median than V1 in the same series. Test p95 increases in A and decreases in B. For MiniLM in B, p95 differs by 0.019 ms. These measurements do not guarantee an upper latency bound.

In an instrumented run on the historical corpus, building the SQL text each time took an average of 115.45 µs over 500 calls. Looking up the prepared text took 0.02 µs. For 132 rankings including warm-up, median SQL execution time went from 1.655 to 1.489 ms. Checking profiles and the active model takes one read instead of two. Only SQL structure is shared. IDs, permissions and question vectors are request-specific.

The [folder test](../../tests/test_search_plan.py) also measures ten inputs over 262 passages, with 120 sections, 126 cells and 16 passages from a guide. One copy remains outside the folder. Timing starts after identity and membership checks. A first pass compares results including ties with full ranking on the same data. The test then repeats the ten questions five times.

In a focused run of 50 MiniLM hybrid searches, converting each query vector window once in PostgreSQL reduced median latency from 11.869 to 4.653 ms and p95 from 13.609 to 6.310 ms. Sequential throughput went from 87.20 to 205.41 searches/s. In series B with all optimizations, hybrid searches in this folder took 3.003 / 4.165 ms with test doubles and 5.087 / 6.894 ms with MiniLM.

Across [71 extensions](format-evidence-en.md), every `make measure-formats` run retains 142 out of 142 sources at rank 1 in both modes, 71 verified originals and 146 denials. For the 426 warm hybrid searches, a control run before optimization gave 6.780 / 9.558 ms with test doubles and 8.717 / 12.307 ms with MiniLM. The first run after optimization rose to 7.292 / 11.873 and 8.947 / 14.990 ms. The next run gave 5.626 / 6.828 and 7.578 / 8.728 ms. The variation between runs also affects extraction time. Repeat these measurements on the target hardware.

## Technical references without digits

The [reference test](../../tests/test_symbol_references.py) publishes three texts stating 15 minutes against 40 sections stating 99 minutes. For each reference it submits the bare identifier, a French question and an English question with a lowercase identifier. On the same files and Mac, lexical and hybrid ranking gave the following ranks with both profiles. Missing means the source is absent from all eight results.

| Reference | Schema 0090, three ranks | Schema 0091, three ranks |
| --- | --- | --- |
| INC-0427 | 1, 1, 1 | 1, 1, 1 |
| PDK_3.4 | 1, 1, 1 | 1, 1, 1 |
| VDD_IO | missing, missing, missing | 1, 1, 1 |
| Recall@5 | 6/9 | 9/9 |

The access case checks the actual model payload. Only the selected team’s 15 minutes reach the model. The 35 minutes for VDD IO, 45 minutes for VDD_IO_AUX and two forbidden publications stay out. A question that also mentions a missing symbol triggers no generation call. Numeric validation rejects a quantity from another row. Renaming or replacing the source during generation blocks the response. Alphabetic symbols made of ASCII letter groups separated by underscores must be at least four characters long in total.

On the eight V1 texts, three new runs per profile confirm the relevant ranks, four citations, four abstentions and nine denials. For the 60 hybrid searches, medians and p95s are 4.648 / 5.493 ms in V1 and 4.771 / 6.622 ms in V2 with test doubles. With MiniLM they are 6.149 / 8.934 ms in V1 and 5.887 / 7.871 ms in V2. In the 262-passage folder, 50 MiniLM hybrid searches give 4.985 / 6.948 ms at 192.69 searches/s. Migration tests compare the refreshed columns and the vector of an existing publication on upgrade and downgrade. The cost of rewriting large tables depends on their size.
