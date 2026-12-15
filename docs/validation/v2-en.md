# V2 release checks

The following checks complement the [twelve existing workflows](acceptance-en.md). Use a full clone containing V1 `dd68192247b986197e18221edb157b23ea82455b` with the [repository prerequisites](../../README.md). Run `make install` and then `make check`. It runs server and browser checks in disposable projects with real readers, PostgreSQL, pgvector and Tesseract. Browser tests use both languages at 390 × 844 and 1440 × 900. Each browser link shows the related user interaction. Server tests verify data, access and interruptions.

Record the revision, profile, hardware, number of cases and exit status. Compare results with identical data. Any leak, publication with no passage, wrong attribution or missing evidence blocks the relevant case. Keep installed accounts out of these commands. Run the measurements separately.

- Run `make measure-reference` and `make measure-formats`, then repeat both commands with `REFERENCE_PROFILE=minilm`. Compare [V1/V2 ranks, p95 and citations](reference-search-en.md) and [71 extensions, six archive suffixes and articles](format-evidence-en.md). Quantized MiniLM on CPU checks encoding and ranking. Test responses remain deterministic. An evaluation with a real generation provider must identify the revision actually installed.
- Compare [character error rate and critical digits in scans](scan-adjustments-en.md) and [PDF text layers](pdf-layers-en.md). Each series describes only its annotated images.
- Run `make measure-imports` for the [hundred-file workload](binary-imports-en.md) followed by `make check-incidents` for interruption and recovery. `make example-transfer` and `make example-article` replay the two Python workflows on fictional data.

<a id="visibility"></a>

## 1. Visibility across two Atlas organizations

Léa belongs to API under Ingénierie → Plateforme and to Ventes under Commerce. Of six publications, Global returns A, B, C and E. Ingénierie returns B and C. API returns C. Also check lexical and hybrid rankings, totals, suggestions, duplicates, previews and the passages sent to the model. Block release if D from Réseau or F from the other Atlas appears, including when the list is limited to one result.

`/aide?lang=en#scope` · `/docs/api?lang=en#search`

[test_atlas_matrix.py](../../tests/test_atlas_matrix.py) · [test_access_snapshot.py](../../tests/test_access_snapshot.py) · [Browser](../../web/tests/assistant.spec.ts)

<a id="folder"></a>

## 2. Moving a document out of Procédures

As an API reader, query Procédures including its subfolders. C states 15 minutes on page 2. A second publication from the same team stating 99 minutes stays out of context. As a contributor, move C to the API root. The member retains access to the direct citation, but the conversation scoped to Procédures must return 404. Asking “Répète le délai” in that thread must invoke no generation model. Also check a move during vector computation.

`/aide?lang=en#folder-scope` · `/docs/api?lang=en#ask`

[test_audience_roots.py](../../tests/test_audience_roots.py) · [test_recursive_filter.py](../../tests/test_recursive_filter.py) · [test_subtree_snapshot.py](../../tests/test_subtree_snapshot.py) · [Browser](../../web/tests/library.spec.ts)

<a id="transfer"></a>

## 3. Loss of destination permissions

As a contributor in both audiences, preview a transfer from a team folder to common publications. Check descendants and links. Revoke the destination grant and confirm. Expect 403 with nothing moved. Once the grant is restored, the same preview returns 409. Obtain a fresh preview. Only this one can succeed while content and permissions remain unchanged.

`/aide?lang=en#transfer` · `/docs/api?lang=en#preview_transfer`

[test_move_confirmation.py](../../tests/test_move_confirmation.py) · [test_transfer_links.py](../../tests/test_transfer_links.py) · [test_folders.py](../../tests/test_folders.py) · [test_audience_roots.py](../../tests/test_audience_roots.py) · [Browser](../../web/tests/library.spec.ts)

<a id="mixed-pdf"></a>

## 4. Correcting a single page

In the four-page PDF, distinguish native text, a 90° scan, a blank page and an incorrect text layer. No passage may be queried before review. As a contributor, review page 4 first, correct it to “Support 24 h” and approve the current revision. No other page needs to be read again. The P1 source must open the 15-minute region on page 2. Reject a result containing “Support 99”, a blank page marked as failed or an overwritten concurrent edit.

`/aide?lang=en#layer-review` · `/docs/api?lang=en#submit_review`

[test_pdf_layers.py](../../tests/test_pdf_layers.py) · [ocr_checks.py](../../tests/ocr_checks.py) · [test_recognitions.py](../../tests/test_recognitions.py) · [Browser](../../web/tests/reread.spec.ts)

<a id="spreadsheet"></a>

## 5. Pro price on the right sheet

As a reader of the test workbook, ask “Quel est le tarif Pro 2026 ?”. Open the citation and its row. Expect 149 € HT in `Tarifs 2026!D12`, with its heading and product. The 119 € HT from 2025, another cell or a missing currency invalidates the result. Repeat in English and check denial after team revocation.

`/aide?lang=en#sheet-row` · `/docs/api?lang=en#cited_row`

[test_sheet_context.py](../../tests/test_sheet_context.py) · [price_book.py](../../tests/price_book.py) · [test_bilingual_cells.py](../../tests/test_bilingual_cells.py) · [Browser](../../web/tests/sheet-context.spec.ts)

<a id="article"></a>

## 6. From draft to the correct anchor

As the author, publish a 15-minute procedure with two identical headings and prepare a 5-minute draft. A stale tab must receive 409. As a reader, confirm 15 minutes during editing and after an indexing failure. After retry, expect 5 minutes at the second anchor and denial of the old citation. Restoring version 1 must create version 3. Reject any draft visible before publication.

`/aide?lang=en#article-publication` · `/docs/api?lang=en#publish_article`

[test_article_anchors.py](../../tests/test_article_anchors.py) · [test_draft_conflicts.py](../../tests/test_draft_conflicts.py) · [test_article_publication_diff.py](../../tests/test_article_publication_diff.py) · [Browser](../../web/tests/article-citations.spec.ts)

<a id="tail"></a>

## 7. Evidence at the end of a paragraph

As a contributor, open diagnostics for the passage ending in `Urgent P1 INC-0427`. Inspect the actual encoded inputs. The identifier must appear in the final window and in no previous window. Add the six competing publications from the scenario. Require rank 1 with the vector component alone and then in hybrid mode. Lexical success alone is insufficient. Also replay the `PDK_3.4` and `VDD_IO` cases.

`/aide?lang=en#diagnostic-windows` · `/docs/api?lang=en#version_diagnostic`

[test_embedding_checkpoints.py](../../tests/test_embedding_checkpoints.py) · [test_symbol_references.py](../../tests/test_symbol_references.py) · [Browser](../../web/tests/checkpoints.spec.ts)

<a id="resume"></a>

## 8. Interrupted import

As the batch author, transfer the seven sample paths. The drill interrupts the transfer and then the disposable worker after OCR. Replay confirmation and compare the CSV and JSON reports, including both Rappel.txt files, the duplicate, the scan, the protected file and the corrupt PDF. Expect four publications, two failures and one skipped item. Reject any additional version, duplicate passage, lost path or retry of a permanent rejection.

`/aide?lang=en#import-report` · `/docs/api?lang=en#import_report_json`

[import_drill.py](../../tests/import_drill.py) · [test_import_reports.py](../../tests/test_import_reports.py) · [test_import_recovery.py](../../tests/test_import_recovery.py) · [Browser](../../web/tests/imports.spec.ts)

<a id="revocation"></a>

## 9. Revocation, deletion and reindexing during OCR

Wait for real OCR on the test stack. Use the owner or authorized contributor in three separate trials. Revoke the author’s grant, delete the document, then request reindexing during the third trial. The first two cases forbid late publication. In the third, expect `409 index_busy` and access to the previous publication. Reject mixed profiles or a stall that prevents the small control text from being published. Run `make measure-ocr` separately to exceed the initial three-minute lease.

`/aide?lang=en#diagnostic-resume` · `/docs/api?lang=en#ingestion_queue`

[ocr_drill.py](../../tests/ocr_drill.py) · [ocr_duration.py](../../tests/ocr_duration.py) · [test_page_recovery.py](../../tests/test_page_recovery.py) · [test_processing_deadlines.py](../../tests/test_processing_deadlines.py) · [Browser](../../web/tests/ocr.spec.ts)

<a id="limits"></a>

## 10. Limits, disguised files and imported instructions

In the synthetic organization, the owner sets a one-entry limit and submits a two-file ZIP. Expect 413 without expansion, then 422 for the disguised TXT. The local HTML listener must receive no connection. Inspect the system message and the passages sent to the model. The instruction from the file stays in the data. Check the 15-minute answer and its source. If generation suggests source 51 outside the context, require abstention without a citation.

`/aide?lang=en#import-limits` · `/docs/api?lang=en#ingestion_capabilities`

[test_atlas_matrix.py](../../tests/test_atlas_matrix.py) · [test_mail_parts.py](../../tests/test_mail_parts.py) · [test_mail_approval.py](../../tests/test_mail_approval.py) · [Browser](../../web/tests/archives.spec.ts)

<a id="checks"></a>

## 11. Saved check after replacement

As a contributor, save the question and its 15-minute source at rank 1. Replace the text with 25 minutes. The check reports `changed` with no rank, even after a rerun. Verify the new reference before selecting it. Require rank 1 for the new evidence. Reject a readable old citation, automatic reassignment to different text or reuse of the previous delay from conversation history.

`/aide?lang=en#probe-review` · `/docs/api?lang=en#get_search_check`

[test_atlas_matrix.py](../../tests/test_atlas_matrix.py) · [test_probes.py](../../tests/test_probes.py) · [Browser](../../web/tests/probes.spec.ts)

<a id="restore"></a>

## 12. V1 migration and restoration on fresh volumes

On the synthetic V1 copy, check identifiers, memberships, originals, links, authorized conversations and the model after migration. Also run the client generated from contract 1.2. The restore drill stops writes, copies the database and files together, then starts the application and worker in a fresh project. Check fingerprints, articles, indexes, the pending transfer, citations and direct denials. A mismatch or a previously invalidated session becoming usable blocks reopening.

`/aide?lang=en#history` · `/docs/api?lang=en#health`

[upgrade.py](../../tests/upgrade.py) · [legacy.py](../../tests/legacy.py) · [test_compatibility.py](../../tests/test_compatibility.py) · [recovery.py](../../tests/recovery.py) · [test_incident_recovery.py](../../tests/test_incident_recovery.py) · [Browser](../../web/tests/assistant.spec.ts)
