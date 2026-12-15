# Document acceptance tests

For release requirements, also follow the [twelve V2 checks](v2-en.md).

From a clone containing revision `dd68192247b986197e18221edb157b23ea82455b`, follow the prerequisites in the [README](../../README.md), then run `make install` and `make check`. Use free test ports and a disposable instance. Checks use PostgreSQL, pgvector and deterministic models. Browser tests exercise related workflows in French and English at 390 × 844 and 1440 × 900. Each server test adds direct checks to the corresponding browser workflow.

Help and API paths below are relative to your instance origin. Open them after signing in with the role specified in the guide. Use fictional data only. For each issue record the Git revision, scenario, language, dimensions, HTTP status and correlation ID if available. Keep questions, excerpts and secrets out of the report. Separately check the configured embedding and generation models before an authorized deployment.

For each new operation, verify the [access policy](../../tests/test_api_policy.py) and [cURL workflow](../../scripts/check_examples.py). Replaying a private request without a session or with a revoked session must return 401. Expect 403 for a write without a CSRF token and 404 for requests targeting another organization’s resources. Verify the error code and request ID without saving request bodies.

In `/docs/api?lang=en`, search for `document_ids /answers` and press Tab followed by Enter. The title receives focus. Verify the path parameter `org_id`, required `question` field and optional `document_ids` selection. Switch to French and check that the operation remains selected. See the [scenario](../../web/tests/api-guide.spec.ts), [desktop view](api-en-desktop.png) and [mobile view](api-en-mobile.png).

In `/docs/api?lang=en`, search for `examples.transfer`, press Tab then Enter. Check the [desktop](transfer-python-en-desktop.png) and [mobile](transfer-python-en-mobile.png) views. After `make install`, run `make example-transfer`. The [script](../../examples/transfer.py) checks that only part two is missing after sign-in, that the report moves from review to two published files and that the citations resolve to the corrected region and Tarifs 2026!D12. Check denials for the report, regions and evidence. Answers and embeddings are deterministic. OCR uses the local engine.

Next search for `examples.article` and open the [walkthrough](../../examples/article.py) in the guide on [desktop](article-python-en-desktop.png) and [mobile](article-python-en-mobile.png). Run `make example-article` and check the revision conflict, the 15-minute response time while the edit remains private and 5 minutes in the second edition. The heading anchor stays the same. Both paragraphs survive. Removal from the team ends access in the open session.

Open `/docs/api?lang=en#upload_illustration` on [desktop](editor-form-en-desktop.png) and [mobile](editor-form-en-mobile.png). Check for the binary field in the form and the base64 field for JSON clients. Test `import_markdown` too. The [form tests](../../tests/test_editor_uploads.py) check replay with the same key, file integrity and access removal during conversion.

In `/docs/api?lang=en#guide-interface`, check all 159 operations. Choose **User action** and search for `Idempotency-Key` on [desktop](interface-map-en-desktop.png) and [mobile](interface-map-en-mobile.png). Replace the search with **Send question** and press Enter. Compare the `ask` identifier with the contract, then return to the table. The filter should persist. Separately check the five **API only** operations and the automatic `health` call.

In `/aide?lang=en#library-ingestion`, navigate the nine chapters using the keyboard. Check the contents on [desktop](library-guide-en-desktop.png) and [mobile](library-guide-en-mobile.png). Search for “import a directory” and compare steps on [desktop](library-import-en-desktop.png) and [mobile](library-import-en-mobile.png). Open the preview step, reload and switch to French. The chapter, step and role should remain the same. Check the screenshot language and return to the duplicate step with Previous.

## 1. Replay version 1.2 requests

Sign in, publish a TXT file without metadata and ask about P1. Find the conversation and open its source. A strict client accepts the document without empty filing fields. A signed-out session can no longer read it. On the test stack also check the [V1 client build](../../web/check-v1.js) and its [execution](../../web/compat/consumer.ts). The same library contains an XLSX rendered as text with 149 € HT and a pending scan which cannot be downloaded. In the current application the workbook retains its format and bytes.

`/aide?lang=en#history` · `/docs/api?lang=en#ask` · [Server](../../tests/test_compatibility.py) · [Browser](../../web/tests/assistant.spec.ts)

## 2. Combine restrictions

In Global, choose Organization-wide publications only. Ask about Accueil Atlas and open the 27-minute citation on page 2. Compare it with the API team’s 15-minute document. After moving a file outside the folder, verify that the previous thread is unavailable. Replay `tests/test_audience_roots.py` to check attempts after revocation. See `/aide?lang=en#audience-roots` and `/docs/api?lang=en#folder_path`.

Select a team, a folder including descendants and a tagged document. Only the 15-minute response time reaches the model. Adding a sibling team's document blocks the whole request before vector computation.

In the synthetic [Atlas matrix](../../tests/test_atlas_matrix.py), Léa belongs to API under Ingénierie → Plateforme and to Ventes under Commerce. In both languages, lexical and hybrid search return A/B/C/E for Global, B/C for Ingénierie and C for API. Both find every expected source in the top five. D belongs to Réseau and F to a different company called Atlas. Check for zero leaks in results, model context, totals, tags, previews and duplicate hints. Removing API access must hide all three dependent threads.

`/aide?lang=en#scope` · `/aide?lang=en#filter-library` · `/docs/api?lang=en#search` · [Server](../../tests/test_acceptance.py) · [Browser](../../web/tests/library.spec.ts)

## 3. Check a move

Compare readers before and after the folder transfer. Change a membership and confirm with the previous preview. Confirmation must fail. Repeat with a fresh preview and check both audiences.

`/aide?lang=en#transfer` · `/docs/api?lang=en#preview_transfer` · [Server](../../tests/test_folders.py) · [Browser](../../web/tests/library.spec.ts)

## 4. Resume an import

Interrupt a transfer, resend the same manifest and resume the batch. Check version counts. Retrying an accepted item under the same reference creates no extra version. A conflict requires an explicit decision.

`/aide?lang=en#import-resume` · `/docs/api?lang=en#submit_item` · [Server](../../tests/test_imports.py) · [Browser](../../web/tests/imports.spec.ts)

## 5. Isolate a failure

Open a failed item's diagnostics. Check the stage, cause and version number. Retry only the affected file. A user without contribution rights cannot read diagnostics.

The [safety check](../../tests/test_atlas_matrix.py) limits the batch to one file before submitting a two-entry ZIP. Expect 413 without expansion, then 422 for a disguised TXT upload. For HTML, the local monitor receives zero connections. The document instruction stays in the data, the deterministic model cites the actual passage and a fabricated reference leads to abstention.

`/aide?lang=en#diagnostic-retry` · `/docs/api?lang=en#version_diagnostic` · [Server](../../tests/test_diagnostics.py) · [Browser](../../web/tests/imports.spec.ts)

## 6. Review a scan

Compare the image with the OCR text, correct the region and approve the current revision. A stale revision is rejected. The published citation opens the permitted region.

`/aide?lang=en#scan-review` · `/docs/api?lang=en#submit_review` · [Server](../../tests/test_review.py) · [Browser](../../web/tests/ocr.spec.ts)

## 7. Check an Excel value

Import Tarifs.xls and open cell B2 in the Atlas sheet. Check 15 %, the service and column. The sample's hidden cells stay out of context. After revocation the citation is unavailable.

`/aide?lang=en#excel-rate` · `/docs/api?lang=en#get_citation` · [Server](../../tests/test_excel.py) · [Browser](../../web/tests/formats.spec.ts)

## 8. Read structured publications

Check the DITA topic steps, EPUB chapter order and Outlook message body. Readable, approved attachments have their own location in the index. Skipped attachments must supply no excerpts. External links trigger no downloads.

In the [three sample mail files](../../tests/test_mail_parts.py), check line 1 of Délais.txt in attachment 2 of message 1 for EML and MSG, or message 2 for MBOX. The section gives 15 minutes and INC-0427. Reject the first attachment’s 45 minutes and ticket INC-0008 from a different message. Revocation must also block direct access to the section.

`/aide?lang=en#mail-attachment` · `/aide?lang=en#outlook-attachment` · `/aide?lang=en#mailbox-source` · `/docs/api?lang=en#cited_section`

`/aide?lang=en#topic-source` · `/docs/api?lang=en#preview_document` · [Server](../../tests/test_publications.py) · [Browser](../../web/tests/formats.spec.ts)

## 9. Publish an article

Resume a draft containing a table and an image. Another person can access neither the draft nor its image. After publication check the cited passage and Markdown file.

In [the draft](../../web/public/guide/article-publication-en-desktop.png), replace 15 with 5 minutes and check the underlined values [on mobile](../../web/public/guide/article-publication-en-mobile.png). The publication must still say 15 minutes until the new version is ready, including after a failure. Verify reader and reviewer denials with [the comparison test](../../tests/test_article_publication_diff.py).

`/aide?lang=en#article-publication` · `/docs/api?lang=en#compare_publication` · `/aide?lang=en#article-publish` · `/docs/api?lang=en#publish_article` · [Server](../../tests/test_articles.py) · [Browser](../../web/tests/articles.spec.ts)

## 10. Switch versions

Replace a document, compare passages and restore a ready version. Readers can use the document during processing. A concurrent restore with a stale version number fails.

`/aide?lang=en#restore` · `/docs/api?lang=en#restore_version` · [Server](../../tests/test_versions.py) · [Browser](../../web/tests/assistant.spec.ts)

## 11. Replay a search check

Save the expected passage and switch indexes. Check its rank in the top five. When the passage changes, the changed state flags it for review. Another author cannot see the question.

In the [Atlas scenario](../../tests/test_atlas_matrix.py), verify the 15-minute passage at rank 1. Replacing it with 25 minutes sets the check to changed, still with no rank after a rerun. The manually verified new reference ranks first. Only the new instruction reaches the model context. Test embeddings cover retrieval and denials. Deterministic generation checks the contract and citations.

`/docs/api?lang=en#get_search_check` · `/aide?lang=en#probe-result` · `/docs/api?lang=en#list_search_checks` · [Server](../../tests/test_probes.py) · [Browser](../../web/tests/probes.spec.ts)

## 12. Withdraw and renew a publication

Expire the document from scenario 2. Check lists, counts, conversations and downloads in an open session. Explicitly renew it and then remove the member from the team. Access disappears again. After deletion verify that both versions were purged.

Start with an active publication. Save its dates, confirm the review as the steward, expire it immediately and renew it. In the [isolated scenario](../../web/tests/maintenance.spec.ts), interrupt each response after the server returns HTTP 200. Switch back to the tab. Check the connection warning and the dates you entered. The revision should have advanced once and the browser should have sent no automatic retry. Press Enter to repeat the action. Verify a second success with the same fields and key and no further revision. Between reads, change the date in another session. Reload the details before making a new decision.

`/aide?lang=en#renew-recovery` · `/docs/api?lang=en#confirm_review` · `/docs/api?lang=en#expire_document` · [Concurrent decisions](../../tests/test_maintenance_requests.py)

`/aide?lang=en#review-renew` · `/docs/api?lang=en#schedule_maintenance` · [Server](../../tests/test_acceptance.py) · [Browser](../../web/tests/maintenance.spec.ts)
