# Operations

<!-- architecture -->
## Architecture and flows

The browser loads React from FastAPI. JSON requests use /api/v1. SQLAlchemy opens one transaction per request on PostgreSQL 17 with pgvector. The image serves the compiled client and keeps the manual outside the static directory. The /private-files volume is private. The worker shares code, database and volume with the API. Generation keys are never used for embeddings.

<!-- data -->
## Data and concurrency

Each users account has a unique address. memberships contains role, suspension and language per organization. sessions retains a random identifier digest for 12 hours, the selection and CSRF protection. invitations stores a digest and expires after 48 hours. Consumption and membership creation are atomic. Failed attempts do not consume a link. attempts limits attempts per one-minute window.

Composite foreign keys in branches, teams, assignments and grants enforce isolation. Mutations lock the organization before rereading roles. The preview compares the ancestors of all teams for each active member. Changed effects invalidate confirmation. Cycles and deletion of referenced items are rejected.

<!-- rights -->
## Access controls

The first operator is created once locally. Operators create organizations and invite their first owners without implicit business access. This manual requires an operator session at the direct URL /docs/technique?lang=en or ?lang=fr. The server verifies the role on every read and prevents shared caching. No external resources.

Only the active owner manages the models, connections, keys, language and name of their active organization. Administrators manage members, grants, invitations, branches and teams without changing the owner role. Members view their access and set their own language. Suspension preserves their other organizations. Branch access requires membership in a direct or descendant team. Elevated roles and grants do not open restricted teams. Server checks still apply to open sessions.

When investigating a denial, record `X-Request-ID` and the HTTP status. Match them to `request`, `status` and `reason` in the logs without collecting the cookie or token. Check the session for `401 unauthorized`, the cookie and token pair for `403 csrf`, and the role for `403 forbidden`. Keep the same scope after `404 not_found`.

On a disposable instance, `make check` compares the served contract with the reference and replays private requests without a session and after logout. It also checks writes without a token and cross-organization requests with the example resource IDs. Each denial must have a distinct request ID and prohibit caching.

<!-- config -->
## Configuration and secrets

Run `make init` once. Protect .env with mode 600. DB_PASSWORD protects the dedicated database. ENCRYPTION_KEY is a 32-byte hexadecimal value generated outside the database. Back it up in a separate vault. AES-256-GCM binds each key to its organization, provider and exact endpoint. Never regenerate this secret on an existing installation. If the endpoint changes or this secret is lost, the owner must replace the key. Removal disables generation from the next call.

After backup, run `make enable-providers` if all three services are approved, then restart the API and worker with the same configuration. The command only fills missing variables. AI_PROVIDERS accepts a JSON list of names from OpenAI, Mistral and Claude. OpenAI and Mistral use Chat Completions and Embeddings. Claude uses Messages with x-api-key and anthropic-version headers for generation only. Official destinations are fixed. A custom entry with the same name in GENERATION_PROVIDERS takes precedence for generation. Restrict models according to your contracts.

Migration 0004 preserves the active generation provider, model and sealed_key columns and their authenticated data. Switching providers moves only ciphertext, in one transaction, to or from provider_keys. Every connection is bound to an organization, purpose and destination. The worker receives EMBEDDING_ENCRYPTION_KEY (a separate 32-byte hexadecimal value), never ENCRYPTION_KEY. Back up both outside the database. Removal blocks that purpose without fallback. To check or rotate a connection, the owner opens Settings → Providers.

GENERATION_PROVIDERS is an empty JSON object by default. Set full HTTPS endpoints and model identifiers accepted by each Chat Completions compatible provider. token_field is max_tokens or max_completion_tokens. Redirects and environment proxies are disabled. The probe has a 12-second total deadline. No fallback. See .env.example for a fictional example.

Opening settings or saving as the owner triggers POST generation/models, limited to 12 requests per minute per organization. The server replaces the /chat/completions, /messages or /embeddings suffix with /models on the same HTTPS destination and issues a GET using the bound key. Limits are 12 s and 1 MiB. It keeps approved identifiers present in data unless chat support is explicitly false. If listing fails, the local catalog remains available with a warning. Discovery never changes settings. The separate generation test is limited to 6 requests per minute. For a 424, check the internal reason code in the audit log to distinguish authentication, permissions, region, model, quota and rate failures. Never collect raw responses.

<!-- ingestion -->
## Library and indexing

Each version stores the digest of the bytes received in `versions.sha256`. The browser also computes a digest before encoding. A mismatch on receipt returns `checksum_mismatch` (422) without creating a version. Older clients remain compatible. Never log document digests.

The worker checks size and digest before extraction, then verifies the queue under lock before publishing. It syncs the private temporary file, reads it back and renames it on the same volume before committing. A reclaimed lease clears any partial copy. Purging removes both paths. On `integrity_failed`, replace the file using a verified copy. Retrying the same bytes is rejected (409). Authorized downloads recheck the bytes and reject any mismatch (503). Compare the database and volume with the latest trusted backup. Never reset a digest using the suspect file.

Migration 0003 adds documents, versions, passages and the purge queue. Composite foreign keys keep relationships within an organization. No audience identifier means organization. Only one branch or team identifier can be set. Contribution requires both an explicit grant on that audience and effective read access, except for administrators managing common publications.

Legacy uploads accept a single base64-encoded file of up to 8 MiB per request. After initial validation, the transaction temporarily stores content in versions.pending. The worker claims a version using FOR UPDATE SKIP LOCKED and checks its author. An isolated offline subprocess reads PDF text layers, office packages and text formats. It rejects encrypted files, XML with a DTD and files without usable text. Limits are 300 pages or slides, 160,000 indexed characters, 1,200 passages, 8 CPU seconds and 12 seconds overall outside of PDFs and images, 768 MiB on Linux. Passages of up to 550 characters respect headings, paragraphs and sentence boundaries. A forced split repeats up to 55 characters within the same block.

The lease expires three minutes after its last renewal. Processing verifies access before every batch, limits automatic attempts to three and rejects stale leases. Under lock, it writes the file using an opaque UUID, inserts passages and publishes the version number in a transaction. Failures leave the previous version available. Deletion removes derived rows and dependent turns within the transaction and populates file_purges. The worker deletes files before acknowledging purges. Check the queue and volume after an incident.

From 0026, claims favor organizations with the fewest active jobs, then the least recently served. Documents of up to 1 MiB get a thirty-second head start within their organization. Claims do not preempt running jobs. Phase transitions and embedding calls renew a lease if the holder remains authorized and the version current. Isolated extraction and worker network calls run without an open transaction. Temporary failures allow two retries after five then ten seconds.

After successful extraction outside review, `extraction_checkpoints` holds up to 4 MiB of text and coordinates per version in the private database. The profile binds organization, document, version number, file digest, format, parser revision and capture policy. Increment the revision when content interpretation changes. A retry verifies permissions and the original. A changed profile requires fresh extraction. A checksum mismatch fails before sending passages. Approved review data follows its own path. Publication, entering review, supersession and removal delete the temporary copy. It becomes unusable after 24 hours and the worker removes up to one hundred expired entries per turn.

During an embedding outage, check the provider and version diagnostics. `extraction_saved` indicates a recent result. After retrying, verify `extraction_reused` and the run count. Reused extraction time reflects the initial read. Monitor retention with `SELECT count(*),sum(octet_length(payload)),min(created) FROM extraction_checkpoints` without inspecting text. Stop writes and the worker, back up the database and files together, then run `alembic upgrade head`. Restart matching service versions. Check health and the previous publication. Rolling back with `alembic downgrade 0025` removes intermediate results, dispatch history and reuse indicators. Plan for extraction from the originals or restore the paired backup.

From 0027, the worker stages vectors in the private `embedding_batches` table. Each row holds 1 to 16 validated windows. Limits are 64 MiB per version and 4,096 dimensions per vector. The profile covers the organization, document, version, original, ordered passages with their locations, model and input segmentation. Each row digest also binds its offset, input text and binary values. Corrupt entries stop recovery. A changed profile requires a fresh computation. No search index reads this table. The publishing transaction activates the passages and removes these rows. Review, cancellation, loss of access detected by the worker, supersession and deletion also remove them. Entries expire individually after 24 hours. The worker clears up to one hundred expired batches per turn.

After an interruption, check version diagnostics and `SELECT count(*),sum(entries),sum(octet_length(payload)),min(created) FROM embedding_batches` without exporting vectors. The resumed count reflects previously validated windows. An operation that completed at the provider but stopped before local validation may be repeated. Bytes and tokens cover confirmed inputs from this attempt. Counts with the local tokenizer include special tokens and overlaps. A null value means an exact count is unavailable. Do not infer billing from these figures. An attempt exceeding two minutes before a new call enters bounded recovery. Run `tests.import_drill` through `make check` to verify recovery without recomputation after an interruption at publication.

Before 0027, stop writes and the worker and back up the database and files together. Run `alembic upgrade head`, restart matching service versions and check health and resumption. Rolling back with `alembic downgrade 0026` removes only these batches and measurements. Plan for recomputation of unpublished vectors or restore the paired backup.

From 0028, adapters send each block's text with its first segment, followed by offsets in Unicode code points. TXT separates paragraphs at blank lines. Cells retain their own value without column or row context. For structured sources, block text is the adapter output after decoding and extraction. For a correction, it is the approved transcription. OCR lines longer than 550 characters form independent editable blocks without overlap. This prevents a correction from leaving a duplicate of the original value in the next passage. Keep the private original for visual comparison. The server repeats NFC normalization, harmonizes line endings and records removal of soft hyphens, byte order marks and outer whitespace from the received block. A mismatch between normalized text and a range aborts publication. Parent text budgets are 320,000 characters in total and 160,000 per block. The separate 160,000-character passage limit includes overlaps and context.

The transaction inserts `source_blocks` together with passages. A composite foreign key binds organization, document, version and block. The document provides the namespace. Text, type, reading method and location determine identity with an occurrence number for duplicates. A correction can therefore change this identity. Legacy citations keep using their passage ID. Older versions do not receive invented block identities. Diagnostics and blocks require contribution rights. Readers see provenance only for their authorized passages. Monitor missing provenance with `SELECT count(*) FROM passages WHERE block_id IS NULL`. A positive value is normal for a legacy index. For a discrepancy on a new version, check the revision, format and paired restore without printing content.

Before 0028, stop writes and the worker, back up both volumes together and run `alembic upgrade head`. Restart matching service versions. Verify health, a legacy citation and a new publication’s block. `alembic downgrade 0027` refuses to discard existing blocks. Restore the paired backup in that case. The extraction checkpoint profile changes to prevent reuse of older outputs without provenance.

From 0029, the worker processes each PDF page in an isolated process under the existing limits of 42 CPU seconds, 55 elapsed seconds and 768 MiB of address space on Linux. It checks the lease before starting and writing. It releases the database during the read. After 12 new pages or 20 seconds it finishes the current page and yields if another page remains. A pause increases the claim count without spending a failure attempt. The diagnostic extraction time covers the last claim. For a resumed PDF, sum page durations to measure just the useful reading time.

The private `pdf_pages` table keeps the initial report and up to 4 MiB of resumption data per version for 24 hours. The profile binds the organization, document, version, original and OCR policy. The checksum also binds the page number. Invalid checksums block publication. A different profile or an expired page requires a fresh read. Pending approval, publication, cancellation or loss of access clears resumption data. The text-free report remains until version deletion. Check the 300-page maximum, OCR page cap, 160,000 characters and 1,200 passages. A blank page is allowed. A page without usable text or with an OCR error blocks automatic publication. A completely empty version remains in error. Check the engine and languages and correct the cause before retrying.

Before 0029, stop writes and the worker, back up database and files together and run `alembic upgrade head`. Restart matching services. Check health and the four test PDF pages. Existing publications are unchanged. Downgrade to 0028 refuses to discard reports. If any exist, restore both backups and the previous release. Check matching counts of pages and temporary data on isolated restore.

Migration 0030 adds `pdf_pages.layer_warning`. Drain the queue and finish PDF reviews before upgrading. Stop writes and the worker, back up both volumes, apply `alembic upgrade head` and check health after restart. The PDF resumption profile changes. Existing publications and corrections remain intact. Reimport suspect older PDFs for a new reading. A retained warning blocks downgrade to 0029. Restore both volumes and the previous service in this case.

The parser compares page renders with and without text objects, then checks drawing mode, density and visible ink at each glyph. Invisible, covered or abnormal text must not hide an image to be read. The mask retains only reliable lines. Merging checks content and region overlap. Additional limits of 16,000 text objects and 16 cumulative surfaces of 2,600 × 2,600 pixels apply to the page visibility check. A warning requires review of any usable result. For a mixed PDF, inspect the rotated reading, blank page and priority region in the report. If a number remains uncertain, reject the version and request a clearer source. A lack of warnings cannot guarantee correct font mapping or business accuracy.

<!-- imports -->
## Import center, archive safety and quotas

A batch belongs to a member, organization and audience. On every read and change the API checks the session, selected organization, read and publication rights, folder and ancestors. Lists apply the same filters before counting. Only the author sees the history. Granting another account the same role does not grant access to the author’s receipts. Removing a version removes its receipt. Audience transfers purge linked rows and batches anchored to a transferred folder. Archived folders and their batches remain hidden while archived.

From 0025, local selections, including a pasted image, undergo path checks before reading. The server applies NFC normalization and excludes hidden items, lock files, temporary copies and directory metadata, including inside ZIP files. Verify `skipped` and `excluded`. Accepted extensions still require actual type validation.

`import_batches` now separates creation IDs by source, author and organization. On a receiving file batch, `import_additions` keeps fingerprints per key and author until batch cleanup. Editing checks current access and path under lock, then invalidates the preview. Removal releases reserved space and schedules file cleanup without recycling its position. Check pending purge tasks if volume usage stays high. On 409 or 413, read the batch and limits again. After 24 hours or 500 cumulative positions, start a new batch.

Before 0025, stop writes and the worker, back up both volumes together and run `alembic upgrade head`. Restart with matching versions and verify health, resume and an addition to a new batch. Existing batches remain resumable with `last_position=500` because some positions may have been removed. `alembic downgrade 0024` refuses to discard addition receipts or combine duplicate creation IDs across sources. Restore the paired backup and previous version in those cases.

From 0024, a batch author can preview decisions for a subset after private staging without invoking a model. Collision detection checks the exact audience, folder and accessible publication. A shared title across two extensions in one folder requires a decision. A title never establishes identical contents. The plan distinguishes likely OCR on an image from page-level inspection for a PDF. A preview cannot predict parser or review results.

One `import_previews` row per batch holds a random UUID valid for ten minutes and a fingerprint of decisions, author, path, limits, verified bytes and versioned targets. A new preview supersedes the last one. During confirmation, the organization lock protects authorization, collision and quota rechecks, consuming the preview, folder creation and queuing. Late rejection rolls back the transaction. `import_confirmations` binds the idempotency key to the author and organization. Removing the batch also removes its receipts. Identical requests preserve identifiers even as states progress. Every row must still be visible on replay.

After a lost response, replay the confirmation with the same key or read the batch as its author. On 409, check for another preview or version and read quotas again. On 503, check the volume’s integrity before any new submission. Never log paths, keys, content or previews. `tests/test_import_preview.py` corrupts the second file and checks that the first stays private with no folder created. `make measure-imports` previews a hundred files, checks the “Notice” collision, confirms, replays the confirmation and compares identifiers. The 0023 measurements cover individual submissions.

Before 0024, suspend writes and the worker, back up both volumes together and run `alembic upgrade head`. Restart services at the same version. Verify health and a preview with the test account. `alembic downgrade 0023` invalidates previews and refuses any receipt loss. If receipts exist, restore paired backups with the previous release.

In 0023, `versions.disk_original` identifies a version that already owns its private file. Successful confirmation transfers the storage key and reservation in the creation transaction. The state transition releases the upload without purging this file. These original bytes stay out of `pending`. A replacement invalidates the previous job and queues any unfinished file for purging. Restoring a version creates an independent key. The worker copies and verifies 1 MiB blocks under the publication lock. Downloads check SHA-256 before sending headers and then check each block, session and current version. Revocation interrupts the stream. Bytes already delivered cannot be recalled.

The organization limit can reach 64 MiB in Import center for PDFs and PNG, JPEG, TIFF, BMP or WebP images. Parsers use the isolated process’s seekable standard input. Other formats and legacy uploads remain limited to 8 MiB per file. Page, pixel and character budgets still apply. On rejection compare `limits.file_mib`, `inline_mib` and `large_formats` in the import list, then check quota and version diagnostics. Check the purge queue and physical capacity before raising limits.

To migrate, stop writes and the worker, back up PostgreSQL and private files together, then run `alembic upgrade head`. After restarting, submit a test PDF and verify the source, review and download. Include pending, review and failed on-disk originals as well as partial uploads in recovery. `alembic downgrade 0022` is blocked if a version or entry exceeds 8 MiB, an on-disk version remains unpublished or a limit exceeds 8 MiB. Restore both volumes and the previous release in this case.

In 0022, `upload_sessions` reserves each upload’s full size against a single manifest row. Each operation takes the organization lock and checks the author, permissions and batch lifetime. The private volume holds an opaque file with mode 0600. Parts occupy fixed 1 MiB extents except for the last one. The server compares checksums, syncs the file and its directory to disk, then commits the receipt in `upload_parts`. The browser waits for up to three responses at a time. Only acknowledged bytes count. The final check reads the stream and rejects inconsistent file types before any inference. Only confirmation creates a version, subject to current quotas.

After an interruption, check missing parts via the test account’s API, compare the count to the sum of acknowledged sizes and send only those missing parts. Check that the proxy preserves Content-Length and X-Part-SHA256. The binary body must arrive in 25 seconds and cannot exceed 1 MiB. On a disk error, check free space, volume permissions and the purge queue. On an integrity error, retain published versions and ask the author to discard the upload and reattach the original. Verify the released reservation and worker processing of `file_purges`. Never change receipts manually.

Before 0022, stop writes and the worker. Take a consistent snapshot of database and private volume, run `alembic upgrade head`, restart matching services and test an interruption with a fictional batch. Restore partial files together with receipts. An upload with no parts may have no file. To revert to 0021, complete or abandon uploads, wait for cleanup and stop services. Confirm `SELECT count(*) FROM upload_sessions` returns zero before `alembic downgrade 0021`. Otherwise restore both backups and previous code.

To check a report, compare `items`, `report.json` and `report.csv` for a stable fictional batch with the same `view`. Repeat after a transfer. The API checks access on every read, filters before pagination, limits the two exports together to 30 per account per minute and stores no copies. Page counts exclude pages without text. Time covers measured version phases. A state change between requests can explain a discrepancy. Investigate with the correlation ID and keep paths and reports out of logs.

To reduce the risk of [CSV injection](https://owasp.org/www-community/attacks/CSV_Injection), only the path accepts free text. The `./` prefix prevents a leading formula character and percent encoding protects separators. Other fields are numeric or selected from closed lists. Keep decoded paths out of spreadsheets. During an incident, remove downloaded copies from shared locations. Revocation cannot recall them.

After a worker stops, inspect its heartbeat, permissions and queue. A running job holds its lease for three minutes. Another worker can claim it after expiry. Check `runs`, phase and the single published version. A fresh claim invalidates the previous lease. Confirmed submissions must never be duplicated. After three interrupted attempts, correct the cause and explicitly retry only the recoverable row.

Cancellation with `include_processing=true` releases pending private uploads and removes the lease from the author’s running versions. The version fails with `import_cancelled` and the batch counts the entry as skipped. Retaining the original enables targeted resumption and continues to consume quota. A protected or unreadable file requires a corrected version. Never edit production leases. The previous service version does not distinguish these reasons for stopping. Finish or resume affected jobs before rolling back the software.

`make check` runs `tests.import_drill` only in its disposable Compose project. The test interrupts a session after 1 MiB of the scan, signs back in and blocks insertion after OCR. It verifies the test container’s identity before abruptly stopping it. Only the synthetic lease deadline is advanced in the database before restart. Verify two claims for the scan with extraction reuse, recognition of “15 minutes”, two same-name files, a separate resumption, a skipped duplicate and two refused retries. Both exports must contain seven entries and each of the six confirmed originals must have just one version.

`make measure-ocr` separately measures a 96-page rotated PDF on the disposable stack. The script verifies the project and limits only its worker to 0.15 CPU after publishing the first version. It keeps the actual clock and three-minute lease. On a Mac M5 Pro, arm64 Docker with 4 vCPUs and 8,308,359,168 bytes of memory, real Tesseract and test embeddings, version two took 751.63 s over 31 dispatches (0.128 pages/s). The median per page was 7,242.5 ms and p95 was 11,899 ms. The short document finished in 22.02 s during processing. Worker cgroup v2 counters since startup showed a peak of 173,363,200 bytes and 114.54 CPU seconds. All 96 distinct passages contained “15 minutes”. The earlier publication remained available until the switch and no recovery payload remained afterwards. This constrained test verifies continuity without predicting production throughput.

The three `tests.ocr_drill` exercises use a separate test organization and a single ingestion worker. The script checks the loopback test origin and Compose labels, observes a completed first page in the database, then detects Tesseract in the worker. It reads only process IDs and names from the test container. Deletion removes pages and passages. A competing reindex request must receive 409 `index_busy` without changing the model profile. Removing teams cuts off reads in the existing session and prevents publication of the new version. A small document from a different team must finish before the long job ends.

If any of the three `OCR race verified` results is missing, check Docker process listing on the disposable project, language packages and queue. For browser failures, identify the project and scenario organization and reproduce with `make check`. At most two Playwright processes run concurrently, just one during capture. Keep all four projects to verify isolation and recovery.

`import_batches` binds request_id to a request fingerprint per author and organization. Direct V1 uploads produce a private receipt too. `import_items` links each position to an NFC path, size and SHA-256. A position can create only one version. The organization lock serializes quota checks, folder selection and version creation. Collisions are checked in the exact destination folder and audience. Replacements require a matching document ID and current version number. A quota failure rolls back subfolder creation too.

`unpack.py` reads only the supplied bytes in isolated Python mode, without expanding an archive on disk. At most two processes per API instance, 4 CPU seconds, 8 seconds elapsed and 256 MiB of virtual address space on Linux. Unencrypted ZIP with Deflate or stored entries, 8 MiB received, 32 MiB expanded, 1,500 entries including at most 500 files. Above 64 KiB, reject entries expanding beyond 200 times their compressed size. Reject path traversal, links, ambiguous names and paths beyond twelve folder levels. Reading checks the CRC. Ordinary nested ZIP archives cannot become documents. Office packages undergo their own isolated parsing. Keep parser protections during upgrades.

Only the active owner sets `organizations.import_limits`. Defaults are 8 MiB per file, 250 files and 256 MiB per batch, 5,120 MiB per organization. Logical usage sums verified declared version sizes, including superseded, failed and archived versions, plus valid staged ZIP entries. Local files are reserved as soon as the upload starts. Upload and ZIP reservations are released within the transaction creating a version. Allow extra physical capacity for PostgreSQL, vectors, write-ahead logs, temporary files and backups. Reducing the quota below current usage blocks new uploads and restores that create a version. It deletes nothing.

The worker skips locked batches and retries cleanup on its next pass. Pending items expire after 24 hours and history after 30 days. The API prevents resuming expired entries even when the worker is down. The contributor decides which files to submit. Submitted documents keep their independent jobs. For capacity incidents, check these aggregates on the authorized instance, verify the worker heartbeat and correlate request IDs. Never copy names, paths, content or checksums to logs.

```sql
SELECT state, count(*), sum(size) FROM import_items GROUP BY state;
SELECT count(*) FROM import_batches WHERE created < now() - interval '30 days';
```

On 409, check quotas and refresh conflicting destinations. After an interruption read the batch positions before resending. After recovery verify both aggregates, checksums on resumed entries, author access and denial from a sibling team.

<!-- articles -->
## Articles, drafts and illustrations

The client loads Tiptap when opening the editor or reader. Core, table, image and Markdown extensions use ProseMirror for selections and undo history. The client locks their versions together. The server reuses markdown-it-py to inspect structure and Pillow to decode and re-encode images without metadata. The browser pastes plain text and resolves only media/ references followed by a 64-digit hexadecimal digest through authenticated routes for the current resource. The browser does not write drafts or image contents to local storage.

With 0038, templates are static localized Markdown. The first entry is limited to 120,000 characters, with a 1 MiB JSON request limit specific to creating and updating draft text. The client keeps the request in memory during an outage. The `draft_creations` table associates the creation key with an organization, author and draft. An exact replay recovers a lost response after rechecking the destination and draft. Check `SELECT count(*),count(draft_id) FROM draft_creations`. Deleting or publishing removes the draft text, its digest and the draft reference. The key stays reserved for the life of the membership. An expired identifier cannot recreate content.

Before 0038, stop writes and back up the database and files together. Apply `alembic upgrade head`, restart matching services and test a lost response with `web/tests/articles.spec.ts`. A downgrade to 0037 refuses to lose creation receipts. In that case restore the previous pair of volumes and check access before resuming.

0039 separates the `create` and `copy` operations for a given key. Comparison and copying use the same size limits as saving. Comparison persists nothing. Line matching is limited to 400 lines per text. Longer inputs show the difference between the common prefix and suffix. Offsets count Unicode code points. Copying checks ownership, folder and current permissions before reading a receipt. On first write it requires the compared revision and reserves the text and each referenced PNG in one transaction. A missing image, invalid digest or quota error also rolls back the receipt. The published document and original draft stay intact.

Before 0039, stop writes, back up both volumes and apply the migrations. Test two tabs and an interrupted copy in `web/tests/articles.spec.ts`. Check `SELECT operation,count(*) FROM draft_creations GROUP BY operation` without reading text. A downgrade to 0038 refuses any copy receipt. In this case restore both backups together and check access before resuming.

With 0040, `article_drafts.article_layout` and `versions.article_layout` associate Markdown with an ordered top-level block map. Version 1 records the kind, Unicode bounds, optional heading level and a UUID per block. A SHA-256 checksum binds the serialized map and exact text. The isolated parser handles up to 120,000 characters and 2,400 blocks with markdown-it-py. The initial transaction closes before parsing, image normalization or publication checks. Permissions and revision are verified again in the write transaction.

Identical blocks retain their identifiers in occurrence order after a move. Between unchanged anchors, two blocks of the same kind retain their identity when their positions match. Ambiguous replacements may receive new identifiers. A copy is independent. Legacy content without a map remains readable. The next draft save or submission builds its map. Restoring a structured edition preserves its anchors in a new version. The worker checks the checksum before embedding and the map before activation. On `integrity_failed`, stop retries and compare backups without logging Markdown or rewriting identifiers.

Before 0040, stop writes and the worker, back up the database and files, migrate and restart matching services. Check `SELECT count(*) FROM versions WHERE article_layout IS NOT NULL`, health and the recovery tests. Returning to 0039 will refuse to discard any map. Restore both previous volumes together in that case.

With 0041, `passages.article_index` records the zero-based starting block in the map for the matching edition. Search windows retain their section context. Cells share their table position and retain their address. Earlier passages without a map have no target. Recovery uses a new extraction profile for articles. Authorized reads resolve the UUID through the passage’s organization, document and version. Revocation or replacement removes citations and dependent answers from view.

Before 0041, stop writes and the worker and back up the database and files together. Migrate, restart matching services and check health. The following query should return zero. Otherwise isolate the edition and verify its original and block map before republishing. Returning to 0040 refuses to drop the column if targets are in use. Restore both saved volumes in that case.

```sql
SELECT count(*) FROM passages p JOIN versions v
ON (v.org_id,v.document_id,v.number)=(p.org_id,p.document_id,p.version)
WHERE p.article_index IS NOT NULL
AND (v.article_layout->'blocks'->(p.article_index::integer)->>'id') IS NULL;
```

Markdown imports in 0042 use file signature and checksum validation. The 11,188,000 JSON bytes accepted on this POST cover 8 MiB encoded as base64. Other HTTP limits stay unchanged. The isolated process rejects external private references, missing alt text and remote images. It decodes PNGs, removes metadata and rewrites references. Limits are 12 images, 2 MiB and 12 million pixels per image, 120,000 characters and 2,400 blocks. Two concurrent analyses per API process, 12 seconds per analysis. Permissions, file caps before and after conversion and storage are checked before saving. Export checks authorship and revision again after validation. It includes only referenced images. Neither operation requires inference credentials.

Before 0042, stop writes and the worker, back up database and files, migrate and restart matching services. Check health and `SELECT count(*) FROM draft_creations WHERE operation='markdown'`. A receipt without a draft is expected after discard or publication and prevents replay from recreating a draft. On 409 check the operation ID and revision without logging text. On 503 check isolated process load and retry the same operation. Returning to 0041 refuses to lose Markdown receipts. Restore both previous volumes together in that case.

HTML paste uses an isolated process sharing the editor’s two parser slots. The server reads a fragment of up to 120,000 characters, 12,000 elements and 64 levels. It reconstructs Markdown from text and recognized elements only. Word styles identify common headings and lists. Links require HTTPS without credentials. Images and active elements are removed. No HTML rendering, provider calls or network access. The publication parser performs a second validation. Contribution rights are checked before and after conversion. No draft write occurs before insertion and saving. For a 422 check merged or nested cells and reduce the selection. If saturated, wait for a parser slot and retry. Inspect only duration, status and request ID.

`article_drafts` links the organization, author, audience, folder and optional document with its base version. Check read and publication rights, including for the owner. Allow one personal revision per document and 100 drafts per user and organization. Updates carry a revision number. An exact replay after a lost response returns the recorded state. A divergent revision raises a conflict. An intervening document version prevents submission. The client keeps local text during a connection failure and offers comparison, a private copy or a reload after a conflict. Revocation stops subsequent reads. Archival hides related drafts. Moving a document within an audience updates the folder, while an audience change purges its private revisions. Drafts for new articles in a transferred or deleted folder return to the root of their original audience. Check the destination before submitting.

When pasting, the browser holds one local image until confirmation. First confirmation can create an empty draft using the normal creation key. The API checks author, grant and revision before PNG conversion and again under lock after conversion. Failure on the second check leaves storage unchanged. Supplying both `alternative` and `revision` adds a Markdown reference to the response. Saving text binds the description to the contents. If disconnected, repeat the same operation. Deduplication applies to the normalized PNG within that draft. For a 409 conflict, compare the texts before retrying. Check `tests/test_article_clipboard.py` for revocation during parsing and model inputs after publication. No schema change.

`draft_images` holds up to 12 PNGs per draft. A PNG, JPEG or WebP input must fit in 2 MiB, 12 million pixels and 12,000 pixels per side. The isolated process rejects animations, applies orientation and limits the longest side to 1,920 pixels. Output is capped at 2 MiB. Two concurrent validations per API instance, 8 CPU seconds and 768 MiB of virtual address space on Linux, wall time limits of 10 seconds for conversion and 12 seconds for articles. Never log text, hashes or image paths. Markdown bytes and PNGs, including images removed from the text, count towards storage until the draft is discarded or submitted. Monitor draft storage without extracting content.

```sql
SELECT count(*),sum(octet_length(markdown)) FROM article_drafts;
SELECT count(*),sum(octet_length(content)) FROM draft_images;
```

From 0043, keyed publication binds the receipt to the organization, member and operation in `article_publications`. The server reads it under lock, releases the transaction before parsing and checks again under lock before inserting the version and receipt. The version holds `submitted_draft`, `submitted_revision` and `submitted_audience`. Replay requires a current contributor grant, the same audience and a visible version. Deletion removes these markers and leaves a key without a document until membership deletion. Count receipts without extracting keys using `SELECT count(*), count(document_id) FROM article_publications`. If disconnected, repeat the same request. Check the version number in Location even after a later update. For a 409 conflict, check the requested revision and retrieve the original receipt before any new submission.

Before 0043, pause writes and the worker, back up both volumes, apply migrations and resume with matching API and worker versions. Check health and simulate a lost response on an isolated instance. Rolling back to 0042 refuses to discard publication receipts. Restore the database and file backups together in that case.

From 0044, `documents.link_ref` holds a random UUID distinct from the document ID, unique per organization. The editor uses a neutral reference. The parser accepts only the Markdown link `[↗](internal/UUID)`, rejects custom labels or a title attribute and omits the link from section headings, paragraphs and cells sent for indexing. The original retains the reference. It contains no automatic copy of the destination title or text. Resolution queries the active publication in the reader’s organization with the same predicate as citations, including for the total. The link never follows an external URL. On 404, check the selected organization, membership, audience, archive, expiry and presence of a publication. Do not log the reference or passage.

Stop writes and the worker, back up both volumes before 0044 and allow for a rewrite of the document table to populate existing rows. Apply migrations, restart matching services, verify health and check a link as an authorized reader and after revocation. Returning to 0043 refuses existing articles or an internal link in a draft. Restore both backups together in that case. The recovery drill compares the checksum of references ordered by identifier.

Submission embeds referenced images into Markdown. The verified original enters the version queue. Removing the draft, its images and their quota reservation shares the enqueue transaction. After a rejected human review, a contributor for that audience can resume the submitted text using Edit article. The worker extracts headings, alternative text and cells while excluding binary content from passages. Restoration uses the same bytes. Verify the active publication on each read, including images and citations. After a volume restore, reopen the published edition and the author’s draft, verify both image hashes and check denials from a different team.

<!-- structured -->
## Structured extraction

The packages, ooxml and odf modules read only required parts in memory. Archives allow 1,500 entries and 32 MiB uncompressed. Duplicate names, traversing paths, symbolic links, VBA projects and ActiveX controls are rejected. Internal relationships determine worksheets and slide order. Repeated blank ODS cells advance coordinates without producing text. Extraction uses saved cell values. Formulas are never recalculated. Speaker notes and Excel sheets marked hidden are excluded from indexing. Those exclusions cannot protect confidential information in an original that authorized readers can download.

Text uses UTF-8, or UTF-16 and UTF-32 with a byte-order mark. NFC normalization follows decoding. CSV and TSV require a consistent column count. The indexer retains column headings and row labels with each value. EML selects the plain text or HTML body without attachments. The HTML reader skips scripts, forms and styles. XML and DITA never resolve external entities or remote references. JSON, JSONL, TOML and INI are validated before splitting. Logs, source code and YAML are read as plain text. Supported types are defined in `service/blocks.py`, checked against OpenAPI and exercised in `tests/test_formats.py`.

The nullable JSONB column `passages.location` shares the text’s version and audience. Positions start at 1 and identify the worksheet and cell, slide or line range. Existing passages stay unchanged. For an incorrect reference, compare the downloaded file with the current citation on the test instance. Check sheet, order and last saved value before replacing the file. Split the content for `parser_limit`. Keep all document details out of logs.

<!-- publications -->
## Manuals and correspondence

Migration 0018 adds four formats to versions. The isolated parser still enforces size, time, memory and passage limits. No external link is opened. UTF-16 or UTF-32 text requires a byte-order mark. Invalid sequences are rejected. Publish a new version to refresh existing extractions.

- For DITA and DITAMAP, check the root and title. A common OASIS public declaration is removed before parsing. No DTD is loaded. Declared entities, internal subsets and nesting beyond 64 levels are rejected. Steps and code blocks retain their order. Cross-references to other topics stay unresolved. Upload topics to their intended scope.
- For EPUB, check the leading ZIP media type, container, manifest and reading order. One book and up to 500 reading references are allowed. The reader follows only local linear XHTML chapters. It excludes navigation and rejects encryption and paths outside the package. A chapter title identifies its section. A standalone XHTML document must declare the XHTML namespace. The static reader excludes scripts and objects.
- For MSG, `olefile` opens the OLE container in memory. The reader verifies IPM.Note message properties and ignores child storages, including attachments. Limits are 2,048 streams, 64 KiB of properties and 1 MiB per field read. Unicode or ANSI body text takes priority over HTML. An S/MIME message or one containing only compressed RTF requires an authorized plain text export. Verify the section and body with `tests/test_publications.py`.
- For RTF 1, the reader retains text, line breaks and Unicode escapes with a maximum nesting depth of 128. It skips common fields, objects, images, deletions and hidden groups. ANSI 1252 and 1250, Latin-1 and Mac Roman are supported. Export unusual files as UTF-8. Exclusions during indexing do not remove content from the downloadable original.

<!-- excel -->
## Excel workbooks

Migration 0017 accepts XLS files with an OLE signature. The `xlrd` reader checks the Workbook or Book stream in memory in the isolated process with the same CPU, time and memory limits as other text parsers. It ignores formulas without a cached result, errors and hidden sheets, rows and columns. An encrypted stream, detected VBA directory, corrupt file or type mismatch fails before publication. Authorized readers can download the original file. Remove secrets before uploading. `xlwt` is a development dependency for producing test workbooks. The worker runs no office software.

For each new extraction, `service/excel.py` normalizes common XLS and XLSX values to the nearest second without time zone conversion. The 1904 date system is supported. Dates using fictional day 60 in the 1900 system are rejected. Common percentage and explicit currency formats round to the number of decimal places specified by the style. Integer masks of 2 to 32 zeroes retain their width. Cells hidden by an empty four-section format are skipped. Conditional formats, implicit regional symbols and complex patterns may retain the stored value without styling. Compare sensitive figures with the original. If necessary, export explicit values to CSV. Run `tests/test_excel.py` and the browser scenario on Tarifs.xls with 15 % in B2.

<!-- capture -->
## Local OCR and human review

Pillow reads signature-checked images, applies EXIF orientation and limits each frame to 24 million pixels and 16,000 pixels per side before downsampling to 2,600 pixels. Animated images are rejected. TIFF may contain multiple pages. PDFium reads native text rectangles and renders grayscale views with annotations and forms disabled. With OCR enabled the worker examines up to 1,024 image placements per page, including repetitions. It joins strips of equal width that share a complete edge, then repeats on the other axis to handle regular grids. A reassembled region must cover at least 1.5% of the page. A page counts only once toward the OCR quota. A scan without native text runs as one full page. On mixed pages, previously read areas are masked before remaining images are processed. More than ten candidate regions or 1,024 placements on a page fail extraction with `parser_limit`. Small isolated images and faint characters may be missed. Verify numbers against the original. If an existing PDF only shows its heading, replace the file to run a fresh extraction. Rebuilding vectors alone does not read images again. To verify the fix, run `make check` and check the 15 minute response time in the 16 and 80 strip PDF samples in `tests/ocr_checks.py` and `web/tests/ocr.spec.ts`.

The trusted subprocess sends only PGM pixels to Tesseract over standard input. French and English data are local. File content cannot choose paths or arguments. Horizontal projection corrects up to five degrees of skew. Where necessary the worker compares four orientations using a score combining confidence and length. Coordinates map back to the original view. Confidence is the average word score for the line and carries no statistical guarantee. Lines below 12 points or without alphanumeric characters are discarded. Evidence rendering checks SHA-256, draws an outline on the pixels and returns only a private PNG with no intermediate storage. Check rights, version and volume for 404 or 503 responses. Each account can make 60 region reads and 90 review submissions per minute.

Faint scans and images with impulse noise undergo local preparation before deskewing. Only a uniform pale background counts as blank. The worker compares three small distributed patches to a 3 × 3 median filter. If it finds many isolated dark spots in at least two patches, it applies the filter. It then trims the ends of the histogram when estimating useful levels, 0.1% per side. For levels 5 to 96 points apart, it stretches contrast while preserving coordinates. `location.adjustment` records `denoise`, `black` and `white`. Every adjusted passage requires review. A marked page without text remains unusable. The isolated renderer generates adjusted previews on demand from the verified original region. The `enhanced` parameter leaves permissions, the original and the text unchanged.

When a reading looks wrong, compare both views, the word score and the `DEGRADED` section of the synthetic tests. Filtering can weaken punctuation. Check values on the raw scan and request a better original when necessary. This change requires no migration. Finish reviews before changing the API and worker images. PDF and image recovery profiles change. Reverting to the previous images requires a previous paired backup if any locations already contain `adjustment`.

Words with a measured Tesseract score below the threshold receive additional checks when they contain digits or look like uppercase references with an underscore. Numeric dates and amounts near a recognized currency symbol or code are identified by shape. Scores are rounded to the nearest point. The passage minimum includes the line and any flagged values. Each affected passage counts once. The line score remains available separately. Offsets refer to this reading’s normalized text and disappear on passage correction. Readers, indexing and generation receive no private alerts. Errors without a numeric clue or low score can escape detection. Use `scans` to require review of every sensitive scan.

When investigating, reproduce `verify_invoice` in `tests/ocr_checks.py` with the worker image and compare the line and word scores to the recorded threshold. This change requires no migration and updates the PDF and image recovery profile. Finish pending reviews and rereads before changing API and worker images. Earlier temporary extractions may be recomputed. Existing publications stay intact. Clear the review queue before reverting to previous images as well, since older parsers reject extra fields.

Only the active owner configures `organizations.capture_settings`. Defaults are bilingual OCR enabled, 30 pages for recognition (1 to 100), review below 80 out of 100. The `scans` mode requires review for any recognized text and `all` for all extractions. Changes wait for active jobs to finish. Pending reviews remain pending. The `review` state releases the lease before embedding. The `versions.working_copy` JSONB data and received bytes stay private. Each correction checks contribution rights and revision. Read the copy again on conflict. Rejection discards working text. Approval queues a job that checks both author and reviewer before each batch and at publication. Manually restarting a failed approved copy requires new approval. Replacing or deleting the version discards the copy. Monitor `ocr_count`, `corrected_count`, states and error codes without logging content.

For `ocr_missing` or `ocr_failed`, check both languages in the worker image and run `tests/ocr_checks.py` via `make test` on a disposable instance. For `parser_limit`, check dimensions, page counts and timeouts, then split the file. Each OCR call is limited to 10 seconds. Visual parsing allows 42 CPU seconds and 55 seconds overall, previews allow 8 seconds. OCR never changes the original.

If Enter reopens the import center after returning to Documents, check focus restoration in `useReturnFocus`. Navigation restores the button immediately on return. The `web/tests/ocr.spec.ts` test moves focus directly to the document and verifies keyboard access to the intended region. Also check read access to that version and its `review` state.

From 0032, `extraction_pages` replaces `pdf_pages` for PDF and image files. Earlier rows remain readable. A PNG, JPG, JPEG, BMP or WebP covers a single image. A TIFF or TIF covers each physical image in file order, including blank pages. Each frame is decoded in an isolated process under the same limits as a PDF page. Animated images are rejected. The policy page limit caps the number of images in a TIFF. Reading rotation is only available when recognized regions share the same angle. Coordinates refer to the page after EXIF orientation and before reading rotation.

After an interruption, monitor `SELECT status,reused,count(*) FROM extraction_pages GROUP BY status,reused`. For unexpected rereads, check the profile, retention period and checksum. A profile change invalidates resumption. A job yields after twelve new pages or twenty seconds once its current page finishes. An original with no passages still fails. Check pale areas and sharpness against the original.

From 0034, the owner can request `automatic_language=true` with `languages=fr+en`. The engine first selects an orientation using both languages. It uses lines scoring at least 60 to look for distinct common words. Two clues for one language without any for the other permit a single extra monolingual attempt at this orientation. Short, ambiguous or mixed regions keep the bilingual reading. Line counts, words per line, groups containing digits and their immediate neighbors (sign, currency or unit), acronyms and identifiers containing underscores must match. A lower line score or a substantial length change keeps the bilingual reading. This check cannot guarantee that the initial reading was correct. Verify numbers in the original.

Compare `languages`, `automatic_language` and `recognized_languages` in the report. The list identifies the language models retained across recognized regions. It stays empty without a measured reading. Check both installed languages in the worker image and the profile when resuming readings. Generation settings, embeddings and interface language are independent. Before 0034, stop writes and the worker, back up both volumes, apply `alembic upgrade head`, restart matching service versions and verify health and the report. Rolling back with `alembic downgrade 0033` removes measurements and refuses to hide an automatic setting or reading. Restore both volumes in that case.

Migration 0037 supports a private comparison without an initial transcript. For the latest failed version, check the original and the complete report before retrying. Only `ocr_disabled`, `ocr_failed` and `ocr_missing` errors with unread pages qualify for recovery. Blank pages remain outside the selection. The reading mode, language and replay key apply only to this trial. The regular retry action still uses the organization’s settings.

Check `SELECT state,count(*) FROM versions WHERE working_copy='[]' GROUP BY state`. The database prevents any reviewer assignment or publication of these versions. After expiry or discard, start another comparison or reject the version. The application requires at least one passage before replacing the draft and recalculates exclusions from the report. Check the revision and omitted pages before separate approval. Stop writes and back up the database and files together before applying 0037. Rolling back to 0036 fails while any empty draft exists. Finish the review or restore both previous volumes.

In 0036, correcting a publication creates a version with `restored_from` set to the published number, a `review_copy_id` and a receipt bound to the organization, actor, audience and replay key. The server verifies the digest and reserves quota for another original. Under the lease, the worker checks permissions, publication and source visibility, reconstructs blocks from approved passages and copies locations and page measurements. Exclusions remain explicit. Correction history stays with the original version. Preparation requires review without new OCR or embeddings. Separate approval allows compatible vectors to be reused.

Monitor `SELECT state,count(*) FROM versions WHERE review_copy_id IS NOT NULL GROUP BY state`. For a conflict check the latest version and quota. For an integrity error inspect the backup, file checksums, passage count, block positions and page report without automatically publishing a fresh extraction. Before migrating, pause writes and the worker, back up both volumes, apply `alembic upgrade head`, restart matching services and verify health followed by a review. Once a copy exists, returning to 0035 requires a paired restore.

With 0035 a PDF or image in review with a complete page report accepts private rereads. `ocr_runs` binds each request to its requester, organization, document, version, audience, digest, revision, rules and physical pages. Only one comparison can be open per version. Requests and decisions have separate replay keys. The file author’s and requester’s contribution grants are rechecked during processing, on comparison and before applying the reading. Another authorized contributor can discard a blocked attempt without applying its text.

The worker preserves the unapproved `working_copy` through `pending` and `indexing`. Under lease, it reads only requested pages, counts retained scans on other pages against the limit and restricts temporary results in `ocr_run_pages` to 4 MiB per request. Completed, verified readings survive interruption. Forced mode reads the entire rendered image without reusing the text layer. Rendering and OCR run outside transactions. Review remains separate from indexing. Applying a reading updates the draft passages and measurements of selected pages atomically. Failure, decision, replacement or expiration after 24 hours purges temporary results. Deleting a document also removes its decision records.

Monitor `SELECT state,count(*) FROM ocr_runs GROUP BY state` and check that `SELECT count(*) FROM ocr_run_pages p JOIN ocr_runs r ON (r.org_id,r.id)=(p.org_id,p.run_id) WHERE r.state NOT IN ('pending','ready')` returns zero. On `recognition_limit` or `recognition_expired`, use Retry to reopen the previous draft and request a smaller reading. For integrity issues, block application of the result, check the original and restore a paired backup if necessary. To migrate, stop writes and the worker, back up both volumes, run `alembic upgrade head`, then check health and a comparison. After a request, rolling back to 0034 requires a paired restore.

From 0033, a `disabled`, `unreadable` or `failed` page is excluded in full, including any native regions already read. The initial report retains reading measurements. These may count passages that are never published. The worker requires a complete passage on another page. Resource limits, encryption and integrity failures cannot be approved as partial. Check the revision, complete report and ordered `versions.excluded_pages` list. Contribution rights of the author and reviewer are checked before indexing and publication. Restoration copies measurements without the checkpoint payload and requires a fresh review. A checkpoint never constitutes approval.

Count partial readings with `SELECT state,count(*) FROM versions WHERE cardinality(excluded_pages)>0 GROUP BY state`. Check a citation, history and the X-Excluded-Pages download header. A downloaded file contains every page. To remove data, withdraw the publication and supply a redacted original. Before 0033, stop the worker and writes, back up both volumes, apply `alembic upgrade head`, restart matching service versions and verify health, then run `tests/test_partial_publication.py` in isolation. The rollback with `alembic downgrade 0032` is blocked if exclusions exist. Restore both volumes together in that case.

Before 0032, stop the worker and writes, back up database and files together and run `alembic upgrade head`. Restart matching services, verify health and check all three pages of Astreinte Atlas in `make check`. Reverting via `alembic downgrade 0031` is blocked if image reports or recorded rotations exist. In that case restore the previous paired backup to an isolated instance and retain subsequent writes for reconciliation.

Migration 0031 adds `ocr_corrections` without fabricating a history for earlier copies. The organization lock and expected revision guard each change. The same transaction records the previous text and cleaned correction, position, page, region, optional reason, author, date, original audience and file SHA-256. A stale duplicate returns 409. Rejection discards the working text and retains private evidence with the version. Document deletion cascades to these records. Restoring to another version never reassigns corrections.

Diagnostics and history require an active contribution grant. The version must be under current review or ready and still visible. Changing audiences hides earlier entries even if the published number stays the same. To render evidence, release the transaction, verify the original, generate the PNG in the isolated process and recheck the session, organization, version and audience. On 404 check permissions and on 503 verify volume integrity. The test in `tests/test_corrections.py` withdraws a grant during rendering. Monitor the count with `SELECT count(*) FROM ocr_corrections`. Keep content, including the previous reading and contributor’s name, out of logs.

Stop writes and the worker, back up the database and originals together, apply `alembic upgrade head`, restart matching services and verify health and a correction on the test instance. `alembic downgrade 0030` refuses to discard any records. If corrections exist, restore the previous paired backup to new volumes and retain current volumes for recovery of subsequent writes.

<!-- versions -->
## Comparison and restoration

Only a contributor with read access may compare two ready versions of the same document. The API aligns indexed passages in order with `SequenceMatcher` without ignoring repetitions. It also checks page and section. Pagination follows filtering. Counts by type cover the entire comparison. Old citations and downloads stay blocked. Allow up to 60 comparisons per account per minute.

Restoration locks the organization and checks access, the `expected_latest` precondition, the absence of running indexing jobs and the original’s integrity. The queue receives the verified bytes with a new opaque storage key and `restored_from`. The worker creates fresh IDs after extraction. For a corrected version it takes the verified source’s corrected passages and applies current review rules. Publication switches atomically. Fetch the document again on conflict. Use a verified copy on integrity failure.

For a matching embedding profile, only identical texts in the active publication or the explicit restoration source of the same document and organization can supply vectors. The worker also deduplicates texts within the batch and then reconstructs the complete order. Check dimensions and profile on failure. `passage_count - reused_count` gives the number of newly encoded texts during a successful import. Unmeasured older versions keep SQL nulls. A model change rebuilds the active index separately.

<!-- folders -->
## Folders, filing and archives

In 0021 the catalogue applies `Visibility.filter` and `VISIBLE` before counts and pagination. `audience_root_id` intersects authorized roots before folder traversal. For `query`, verify the join to `passages` on `(org_id, document_id, published)`, `search_fold` normalization and the `passage_words` GIN index. Type, upload date and author refer to `coalesce(published, latest)`. The `version_author`, `version_created` and `document_language` indexes support these filters without indexing absent language values. Declaring a language leaves OCR settings unchanged. Active contributors for the current audience constrain names and searches by person ID. Readers receive neither internal errors nor vector reuse counts.

Before 0021, stop writes and the worker and back up the database and files together. Allow time for index creation, run `alembic upgrade head` and restart the API and worker at the same revision. Check health (503 on 0020, 200 on 0021), upload, published text search, language declaration and removal of names after revocation with `tests/test_catalogue.py`. After a revision conflict, read rights and details again. For missing filter values, check the publication, UTC date and current grant for the audience. Never broaden the request automatically. With services stopped, `alembic downgrade 0020` requires no declared language. Otherwise restore the snapshot and previous images.

Revision 0008 gives `folders` a composite organization, ID and audience key. The generated non-null audience distinguishes organization, branch and team. Deferred foreign keys enforce one audience throughout a subtree and its documents, including at the end of a transfer. Through 0019, `folder_id` was null at the root. Existing documents stay visible with empty tags. Existing threads have no folder restriction. The recursive filter starts at a readable root in scope before both ranking arms. Tag suggestions use authorized rows only. Threads recheck the folder, descendants, selection and every dependency before reuse.

In 0020, `audience_root` ensures at most one root per audience in the organization. `maintain_root` follows directory creation and deletion. `place_at_root` attaches documents, drafts, manifests and folders with no parent, including V1 writes. The root does not count towards the 12 levels. Its label and path follow the directory. Neither the name nor the path grants access. The organization-wide filter covers only the organization root and its descendants. An inaccessible root returns 404 without falling back to Global.

To move from 0019 to 0020, stop writes and the worker, back up the database and files together, then apply migrations using the new executable. Check that the root count matches the combined number of organizations, branches and teams and that document IDs are unchanged. Restart both services on the same release. Verify health, open an existing citation and process a test document. A 0019 database with the 0020 API returns 503. Running `alembic downgrade 0019` restores nullable references and refuses to drop a root filter used in a conversation or test question. On refusal, preserve the database, restore the matched backup into fresh volumes and start the previous release.

The organization lock serializes the final preview against directory changes. Only active accounts count. Gains and losses count distinct people affected by at least one item. The digest covers actor, source, destination, versions and readers even when counts stay constant. Never log these lists or tags. An audience transfer raises `first_visible` to the published version, which must also be the latest. Check this threshold when investigating a missing comparison. Earlier versions stay private until deletion. Monitor 409 responses for preview, duplicate and ongoing processing conflicts. Limits are 12 levels, 50 directly selected files or a tree of 1,000 folders and 1,000 files.

Archiving moves the `published` pointer to `archived_version` and sets it to null in one transaction. Running indexing jobs block the change. Archived content stays out of generation and online or offline index rebuilds. Only archived root metadata is listed for contributors. Reinstate a group from its root. Unarchive previously archived items before grouping their parent. With an incompatible model, `archive_reindex` requires confirmation. The worker then copies each verified original upon obtaining the lease, checks the grant and publishes a new version. On failure check `latest.error` and volume integrity before retrying.

<!-- maintenance -->
## Content reviews and expiry

Migration 0014 adds two timestamptz deadlines, a content owner, the last version check and a schedule revision to documents. Composite foreign keys keep people and versions in the same organization and document. Assignment grants no permissions. Eligible contributors are recomputed from read access and publishing grants. Former contributor names disappear after revocation. An audience transfer clears assignment and the last check, keeps the dates and invalidates open forms. Publishing, queueing a version, renaming, moving and archiving also invalidate the schedule revision.

PostgreSQL time is authoritative. Synchronize clocks, check UTC and monitor drift. The review date flags a pending check while keeping the publication available. The expiry condition uses `clock_timestamp()` to account for elapsed time within a transaction. Apply it before ranking, pagination and generation, immediately before sending and after receiving a response, and when reading dependencies, images and receipts. Cutoff works with the worker stopped. Only maintenance details remain accessible to contributors, including expired archives. The client refreshes active views and checks when focus returns. Content that has already reached a reader cannot be recalled. Expiry keeps the content in storage and counts it against quotas. Permanent deletion requires the current schedule revision and follows the document purge procedure.

```sql
SELECT count(*) FILTER (WHERE expires_at<=clock_timestamp()) AS expired,
       count(*) FILTER (WHERE NOT archived AND review_at<=clock_timestamp()
         AND (expires_at IS NULL OR expires_at>clock_timestamp())) AS due
FROM documents;
```

For expiry during ingestion look for the `content_expired` failure. After explicit renewal retry the version if needed. Online reindexing ignores expired publications and removes their staged vectors at cutover. Offline reindexing rolls back if an active deadline passes during the operation. Restart with the current set of sources. Renewing a compatible publication reveals answers whose dependencies are all readable again. Incompatible models require a new publication. The server restores the verified original in a new version unless a newer edition already exists. Handle that edition in Documents. Archives still require a separate restore. After volume recovery verify UTC deadlines, the content owner, the reviewed version and denied access to the expired file from both reader and contributor accounts.

<!-- monitoring -->
## Indexing activity and diagnostics

Each lease increments `versions.runs`, including resumption after approval. PostgreSQL measures milliseconds. Phase changes and timestamps share the same leased write. A restart resets the timings except for the extraction retained with a reviewed copy. Human waiting time is excluded. Timings include database access and contention during the phase. Restoring a corrected copy can skip parsing. Processing before 0015 has no retroactive timings.

Integrity covers original recovery and initial checks. Extraction includes the isolated parser, any local OCR and normalization. Embedding covers model-aware splitting, lookup of reusable vectors and required computation. Publication includes the lexical index, vectors, permission checks and file write before atomic cutover. Measurements describe version import. A global model change does not rewrite them.

Only authorized contributors can read diagnostics within their scope. Quality counts include passage characters with overlaps, exact repeats beyond the first occurrence and U+FFFD replacement characters. A duplicate may be legitimate. Page and slide counts only include distinct numbers yielding text. OCR scores reflect original passages and the threshold uses the policy applied when measuring. Measurements contain no excerpt, identity or job token. They disappear with the version.

```sql
SELECT count(*) FILTER (WHERE state='pending' AND available < now()-interval '3 minutes') AS waiting,
       count(*) FILTER (WHERE state='indexing' AND available<=now()) AS overdue,
       count(*) FILTER (WHERE state='review') AS reviewing
FROM versions;
SELECT count(*) AS deferred, min(created) AS oldest, max(failures) AS attempts
FROM file_purges WHERE failures>0;
```

For delays, check the worker, its latest heartbeat, backlog, disk space, PostgreSQL and the embedding destination. Inspect only the code and correlation ID. A transient error retries after five seconds with at most three attempts per cycle. An abandoned lease becomes eligible after three minutes. A failed deletion retains its request and retries after a minute without blocking other files. The `purge deferred` warning includes only an event reference and the error type. Correct volume permissions and monitor the request until it disappears. Never clear the queue manually.

<!-- retrieval -->
## Retrieval, generation and privacy

Migration 0006 adds `conversation_documents`. Both composite foreign keys enforce the same organization. `selected_count` is zero for existing threads. A mismatch between this count and private links hides the thread. Listings, both rankings and the context apply the same SQL filter. One selected document outside the audience or without a publication invalidates the entire selection (1–50 unique UUIDs), even for a turn without citations. Responses and history revalidate unranked documents as well. A deletion transaction removes restricted threads that include the document. Revocation hides them. Never log the list.

Global is confined to the organization. Branches include accessible descendants, teams only their publications. The server verifies selection, session and memberships, then materializes only readable, published passages before ranking. The first 30 simple full-text results and the first 30 neighbors at cosine distance below 0.79 are merged by summing 1/(60 + rank). At most eight distinct passages and three prior private turns reach the model. Untrusted data stays separate from instructions. References are reconstructed from exact excerpts. Insufficient evidence leads to abstention. A malformed provider response raises an error.

conversations binds account and scope. dependencies retains all versions used for context, including inherited turns. Rights are recalculated before generation, before returning results and on every read. Replaced, removed or newly inaccessible versions hide affected turns and previews. No shared answer cache. Per account per minute, allow up to 30 uploads or retries, 30 searches, 15 questions and 60 downloads. Never log document or query content.

<!-- relevance -->
## References and numeric evidence

Migration 0016 normalizes ordinary words in the title, section and body to NFC and folds Latin accents with `search_fold`. Sections carry weight C. Titles and bodies carry PostgreSQL weight D. Technical identifiers retain separators. The eligible set is materialized before both ranking passes and the exact reference bonus. Ranking combines the top 30 results from each method with reciprocal weights of 1 / (60 + rank), adds one point per distinct matching code and keeps eight passages. Renaming a source immediately affects retrieval and reschedules test questions on that source without recomputing vectors.

For answers, technical codes containing a hyphen, underscore or slash require an exact match. If any requested code is missing, the server abstains before generation. Only passages matching a requested code and identifiers already supplied by the user accompany the question and authorized history. Titles stay out of the message. Access, versions and matches are checked again before the call and before returning the answer. Losing a reference during the call results in a generic denial.

The server checks figures against the verbatim quote and checks associated identifiers within a single statement. A short heading or row label with no amount may introduce the next value when it has no other identifier. It preserves signs, decimals and thousands separators. Recognized units include durations, percentages and common measures of mass, distance, volume, power, energy and temperature in English and French. The quote must also include the sign and currency, even before the amount. `£50` can support `50 GBP`. A bare `$` or `¥` does not establish a specific currency code. Check specialized or compound units in the original. Paraphrases or calculations may be rejected. This check cannot prove the meaning of a sentence or a unit conversion. Inspect the source manually. In `tests/test_relevance.py`, Recall@5 goes from 0 to 1 for the two title and section queries competing with forty similar references. Also check denials, renames during generation and missing matches.

In `service/evidence.py`, column separators and conjunctions between label and value pairs distinguish multiple entries on a single line. The server compares requested and cited alphanumeric identifiers. For multiple identifiers with the same pattern, such as P1 and P2, it requires a verifiable association for each claim. An ambiguous subject, partial number or mismatched label causes the entire answer to abstain. Complex sentences may require a more specific question. Run `tests/test_evidence.py` to check both orders, history and revocation. No database changes. Existing turns are unchanged.

<!-- vocabulary -->
## Team vocabulary

Migration 0019 reruns a publication’s saved checks after an actual change to its tags, even if an earlier run is underway. Unchanged tags do not trigger a replay. Embedding calls may incur charges. Passage vectors are retained.

The server checks tags on eligible documents only against the words in the question with PostgreSQL’s simple configuration. Case and Latin accents are folded. Words must be adjacent and in order. Never use a tag to assert a business value. Tags are excluded from verified technical references and passages supplied to the model. A common tag may promote unrelated documents. Ask contributors for precise terms and use saved checks to assess them.

Ranking adds one extra score per matching publication. Lexical rank takes precedence for this choice. Without a lexical match, the first PDF passage on page 1 ranks behind the other candidates in the document if it contains at most three distinct terms and no digits. Vector distance and original position then break ties. This heuristic may undervalue a very short text on page 1. It removes no passage from lexical, vector or exact identifier search. Test the cover title and the next page citation separately in `tests/test_tag_search.py`. This adjustment requires no migration or reindexing. Revert it by restoring the previous API and worker images on the same database revision. The top thirty entries, sorted first by phrase specificity, each contribute 1 / (60 + rank). Check `tests/test_tag_search.py` and the search example using SEARCH_TERM. Back up files and database, pause writes, apply Alembic and replace the API and worker images. To roll back, stop processing, run `alembic downgrade 0018` and restore both previous images. Tags remain intact.

<!-- retrieval-checks -->
## Test questions and segmentation

Migration 0011 keeps each passage UUID. The first representation stays in `passages`, additional ones go into `passage_parts`. A question or dense passage produces up to 32 windows. MiniLM counts them with its tokenizer with truncation disabled, allowing up to 128 tokens including special tokens. For remote models, set `EMBEDDING_WINDOW_BYTES='{"private-embed":512}'` on both the API and worker. The default is 1,024 UTF-8 bytes, configurable from 256 to 4,096 per model name. This is a byte budget. Verify the service capacity and lower the limit on rejection. Invalid responses must never lead to truncation or a provider switch.

Each window stays within its page, section, cell, slide or region. Splitting favors sentence and line breaks. Forced cuts repeat a few words. Reuse requires the same document, text and embedding space. For groups, the vector count and input digest must match. Passage distance is the minimum across its windows and the question’s windows. A passage receives one rank per method. A complete technical reference such as REF-7421 adds one point per distinct identifier before the final limit. It must contain at least four characters, one letter and one digit. Internal dots, hyphens, slashes and underscores are part of the reference. Only case is ignored. Check Recall@5 with `tests/test_probes.py` and the reference corpus.

`search_checks` stores the contributor’s question and original reference. Selected documents are in `check_documents`. The server verifies their count, published versions, permissions and scope before display, before calling the service and before returning results. Publishing or renaming the checked document or switching indexes invalidates the lease and queues another check. Deleting a selected document deletes the check. The replacement passage must preserve text, section, type and cell address. The worker prefers the same location and then the nearest position. Only ranks 1–5 are recorded. Never log the question, text or competing documents.

Monitor `SELECT state,count(*) FROM search_checks GROUP BY state`. The lease lasts 90 seconds. Interruptions and embedding errors allow three attempts in total, five seconds apart. For failed, verify connectivity, permissions and limits, then rerun the check in Documents. For changed, choose a new passage. For miss, verify extraction and scope. Each check may incur embedding charges, with no generation call.

<!-- embeddings -->
## Embedding model and reindexing

Owners can choose a dedicated embedding model per organization. Returning to the platform model follows the same procedure. Confirm reindexing if published documents exist. The embedding_jobs queue pauses new uploads and replacements for this organization. The worker verifies the owner and 90-second lease, handles up to 16 published passages per batch and stores vectors in staged_vectors. It rechecks the lease and destination before publishing vectors, fingerprints and the selected model in one transaction. Deleting a passage cascades to its temporary vector.

Monitor Settings or GET /api/v1/organizations/{org_id}/embeddings. An interrupted batch has at most three attempts including the first. On failure check the job code, owner permissions, model availability and dedicated key. Correct the problem and resubmit the change. Cancellation or failure preserves the previous model and clears temporary vectors. The offline procedure below applies only to organizations that use the platform model.

No external service by default. With `make local-model`, the script checks SHA-256 digests of the tokenizer and quantized ONNX weights for paraphrase-multilingual-MiniLM-L12-v2, mounted read-only. Startup encodes a sample string into a 384-dimensional vector in each container. If /models is empty, move the project to a directory shared with the Docker engine and retry. HTTP health checks the database and migration only. It cannot confirm these files are visible. For subsequent Compose commands add `-f compose.yaml -f compose.local-model.yaml` immediately after `docker compose` or set COMPOSE_FILE to both paths separated by a colon.

For an approved remote service, set EMBEDDING_ENDPOINT (full HTTPS /v1/embeddings URL), EMBEDDING_MODELS (JSON array), EMBEDDING_KEY (dedicated secret) and optionally EMBEDDING_MODEL (initial selection). Protect these variables outside source control. The service receives questions and passages in batches of at most 16 and must return data with index and embedding of a stable size between 1 and 4,096. There is no generation key fallback. Before the first document, operators choose the model under Embedding model. This saved choice takes priority over the initial value. Endpoint or model changes require reindexing.

To change vector spaces, drain jobs, block writes, back up and keep both configurations available. Run on the intended instance, replacing the fictional model. The command processes only published passages, isolates organizations and rolls back on error. If it fails, restore previous settings before restarting.

```sh
docker compose stop worker app
docker compose run --rm --no-deps app python -m service.reindex private-embed
docker compose up --wait
```

Check job counts, oldest lease age and the purge queue. Monitor restarts and failures by code. For stuck jobs check the worker, volume and model availability before retrying transient failures in Documents. Scans require a text version.

```sh
docker compose ps
docker compose logs --tail 30 worker
docker compose exec db psql -U corporate -c "SELECT state,count(*),min(available) FROM versions GROUP BY state"
docker compose exec db psql -U corporate -c "SELECT count(*),min(created) FROM file_purges"
```

<!-- deployment -->
## Linux installation and migrations

For 0017 to 0018, drain work and suspend writes. Back up the database and originals. Apply Alembic and replace the API and worker images together. Check a message and a book. For rollback, `alembic downgrade 0017` refuses versions and waiting or staged items in MSG, EPUB, RTF or XHTML format. In that case restore both backed-up volumes in isolation before restoring the 0017 services.

For 0016 to 0017, suspend writes and back up the database and originals. Apply Alembic and upgrade the API and worker together. Earlier extractions are unchanged. Import a new version to use the new reader. Rebuilding the vector index alone reuses existing passages. For rollback, `alembic downgrade 0016` refuses any XLS version, including failed ones, or any waiting or staged XLS batch item. In that case restore the consistent backup in isolation before restoring the 0016 services. Never delete versions to allow rollback.

For 0015 to 0016, suspend writes and drain active jobs. Back up the database and originals together. Allow for an exclusive lock on PostgreSQL 17 and enough temporary space to rewrite the generated columns and indexes. Migrate, upgrade the API and worker together and verify a title query and the check list. Passages and vectors are preserved. To roll back, stop both services, run `alembic downgrade 0015` under the same conditions and restore the previous versions of both services. Rescheduled checks may need another run.

For 0014 to 0015, finish active work, stop writes and back up the database and originals together. Apply Alembic and update the API and worker together. Check an extraction, timings, lease recovery and purges. With writes stopped, `alembic downgrade 0014` removes measurements and failure counters. Purge requests remain. Revert to the 0014 images. To retain diagnostics, restore both compatible volumes on an isolated instance and verify measurements and denials.

For 0013 to 0014, finish indexing work, stop writes and back up the database and files together. Apply Alembic and upgrade the API and worker together. Check revision 0014 and confirm that a pre-existing document has no deadline. Before first use, roll back with `alembic downgrade 0013` and the previous images. After a schedule or review is recorded, downgrade refuses to discard it. Restore the matching backup and images in isolation, then verify expiry before reopening.

For 0012 to 0013, stop writes and back up both volumes. Apply the migration and rebuild the API and worker together before accepting articles. Verify revision 0013 and reading an existing Markdown file. Before creating drafts or articles, roll back with `alembic downgrade 0012` and the previous images. After first use restore both saved volumes and matching images in an isolated project.

For 0011 to 0012, freeze writes, back up database and files together, apply the migration and rebuild API and worker. Test upload, resumption and history removal on an isolated copy. Roll back with `alembic downgrade 0011` only when there are no receipts or customized limits. Otherwise restore both backup volumes with matching images. A database restore can bring back unexpired reservations. Backups contain private bytes and need the same protection as the originals.

For 0010 to 0011, finish or cancel reindexing, stop writes and back up the database and files. Allow time and disk space to compute the generated identifiers column. Apply Alembic and verify 0011 and access to an existing citation. Previous vectors stay active. In Settings, choose Reindex documents to cover the ends of earlier dense passages. Verify the same citation and a test question. Without saved checks, additional vectors or active reindexing, use `docker compose run --rm --no-deps app alembic downgrade 0010` and the 0010 images. Otherwise restore both prior volumes and images in an isolated project.

For 0009 to 0010, stop writes and back up both volumes. Rebuild both images, then check revision 0010, existing citations and the absence of working copies before new uploads. Before the first rule change, review or region, roll back with `docker compose run --rm --no-deps app alembic downgrade 0009` and the 0009 images. Persisted rules, images, copies, approvals and regions prevent rollback. Restore both earlier volumes and images together on an isolated instance and reconcile changes.

For 0008 to 0009, back up database and originals together, freeze writes and follow the sequence below. Check 0009, existing citations and access to cell B2 in the example. Before ingesting new formats or locations, use `docker compose run --rm --no-deps app alembic downgrade 0008` and return to 0008 images. After that, rollback is blocked. Restore both earlier volumes and images in an isolated project.

For 0007 to 0008, back up both volumes, freeze writes and follow the sequence below. Check revision 0008, root documents, conversation restrictions and cross-team denials. Before using folders, run `docker compose run --rm --no-deps app alembic downgrade 0007` with the 0008 image to return to the 0007 images. Folders, tags, version restrictions, archives and deferred jobs block rollback. Restore both earlier volumes and images in an isolated project and reconcile changes.

For 0006 to 0007, follow the same backup and write freeze sequence, then check revision 0007, publications and selection links. Before restoring any document, use `docker compose run --rm --no-deps app alembic downgrade 0006` with the 0007 image to return to the 0006 images. This discards the counters. Any restoration link blocks rollback. In that case, restore the verified backup and previous images on an isolated instance and check for differences.

To upgrade from 0005 to 0006, back up both volumes, stop writes and use the upgrade sequence below. Verify revision 0006 and reopen an existing conversation. Before resuming writes, use `docker compose run --rm --no-deps app alembic downgrade 0005` with the 0006 image to return to the 0005 images. A saved selection blocks this rollback to prevent scope expansion. In that case, restore the previous backup to an isolated project and assess writes that need reconciliation.

To upgrade from 0004 to 0005, stop writes, back up and verify checksums as described in the next chapter. Keep the API and worker stopped during migration. Mount the matching private volume in the migration container. The migration reads each ready original, including replaced versions, and all queued payloads. Allow time to read the entire volume. The migration establishes a baseline at that point. Earlier changes of the same size cannot be detected without a trusted manifest. Superseded jobs with no surviving bytes retain a null digest.

On the backed-up installation, use the new revision and the usual volume mount to run the following commands.

```sh
docker compose stop worker app
docker compose build app worker
docker compose run --rm --no-deps app alembic upgrade head
docker compose up --wait
docker compose exec -T app alembic current
```

A missing original or size mismatch rolls the migration back. Check the mount, restore the verified database and files together, then retry. To revert to 0004 before writes resume, run `docker compose run --rm --no-deps app alembic downgrade 0004` using the 0005 image, then restart the 0004 images. This removes the digests. After writes resume, prefer an isolated restore and check for differences before cutover.

On an isolated Linux host with Docker Compose, Make and OpenSSL, follow the README. Reserve a free loopback port and set APP_PORT and PUBLIC_ORIGIN with no trailing slash. For private HTTPS, use Tailscale Serve and the exact origin, such as https://machine.example.ts.net:8417. Never enable Funnel. ENVIRONMENT=production requires an HTTPS origin. Terminate TLS upstream. Use only the loopback port and keep PostgreSQL private.

`make up` builds the image, waits for PostgreSQL, runs Alembic and checks /api/v1/health. 0001 enables vector, 0002 creates identities and access controls, 0003 installs the library, index and conversations, and 0004 adds connections and per-organization reindexing. Downgrade to 0003 is blocked if extra connections, dedicated selections or jobs exist. On existing installations, back up before this additive migration and check both services are on the same revision. Verify with `docker compose exec app alembic current`. To roll back a populated database, restore the backup and previous image into a separate project. On a disposable database only, `alembic downgrade 0001` destroys all administration data. `alembic downgrade base` also removes vector without cascading.

<!-- backup -->
## Backup and restore

Notify users, block new uploads and check that processing and file purging have completed. In a private directory outside the repository, set COMPOSE_FILE to absolute paths, load the installation’s private settings and confirm the project with `docker compose ps`. Stop both writers before copying. If a command fails, discard the incomplete backup and restart the original services.

Encrypt the archives and store the trusted manifest, application revision, model and both application encryption keys separately. For recovery, start a separate session on an isolated installation at the same revision. Prepare new volumes, a different loopback port and the original encryption secrets. Disable live destinations during drills. Verify checksums before restoring. The session and invitation deletion commands apply exclusively to the recovered copy.

```sh
set -eu
umask 077
docker compose stop worker app
docker compose exec -T db pg_dump -U corporate -Fc corporate > data.dump
docker compose run --rm --no-deps -T app tar -czf - -C /private-files . > files.tgz
docker compose run --rm --no-deps -T app sh -c 'cd /private-files && find . -type f -exec sha256sum {} +' > documents.sha256
sha256sum data.dump files.tgz documents.sha256 > SHA256SUMS
docker compose start app worker
```

On the recovery host, verify the project name before proceeding.

```sh
set -eu
sha256sum -c SHA256SUMS
export COMPOSE_PROJECT_NAME=corporate-recovery APP_PORT=18427
export PUBLIC_ORIGIN=http://127.0.0.1:18427 ENVIRONMENT=local
docker compose ps -a
docker compose up --wait db
docker compose exec -T db pg_restore -U corporate -d corporate --exit-on-error --no-owner < data.dump
docker compose exec -T db psql -U corporate -d corporate -v ON_ERROR_STOP=1 -c 'DELETE FROM sessions; DELETE FROM invitations;'
docker compose build app worker
docker compose run --rm --no-deps -T app tar -xzf - -C /private-files < files.tgz
if test -s documents.sha256; then
  docker compose run --rm --no-deps -T app sh -c 'cd /private-files && sha256sum -c -' < documents.sha256
fi
docker compose up --wait
curl -fsS --max-time 10 http://127.0.0.1:18427/api/v1/health
```

After recovery, check the revision and counts for accounts, memberships, documents and passages. Compare file sizes and digests. Sign in again as an authorized user and open the conversation, citation and file. With a second account outside the team, verify that the title is hidden and the same URLs return 404. `make test` runs this drill using two disposable projects and deterministic models. If a check fails, keep the copy isolated and start again from a verified backup.

<!-- incident -->
## Checks and incidents

On pull requests, the two `tests` jobs run `make check-core` and `make check-browsers` on separate machines with ephemeral test secrets. In each log, check that browser tests finished, file checksums matched and recovery on new volumes succeeded. The Python walkthrough publishes before the first browser starts to test the model lock on an indexed database. The first stack reuses the French mobile accounts and the second uses French desktop accounts. If a job stops early, repeat its entire command without reusing its backup. The `verify` check requires both successes, the contract, the build, component tests and dependency and secret scans. Locally, `make check` covers all four projects on a single disposable stack.

Before reopening, invalidate restored sessions and invitations, reconcile suspensions and grants since the backup, and verify cross-organization denials using a sample account. Keep recovery drills isolated without a live provider.

Track health, counts of 401, 403, 429 and 5xx responses, restarts and response times. Check `docker compose ps` and `docker compose logs --tail 50 app`. Match X-Request-ID to the access log. Never copy passwords, keys, tokens or links into tickets. For 503, check revision, disk, database and secret availability. For 424 or 502, check the approved model and endpoint and ask the owner to test.

<!-- compatibility -->
## Client compatibility

After a contract change, run `make contract` and review the diff of `web/src/reference.json`. Each `inputs` entry specifies its location, OpenAPI type and required status. An optional field and a field accepting `null` have distinct meanings. The links in `topics` in `web/src/guides.tsx` connect every operation to at least one topic. Run `make check` to verify the served contract, examples and denials. Keep operator procedures out of these public files.

Contract version 1.3 retains the /api/v1 paths and requests from version 1.2. Before upgrading run `make check` in a clone containing revision dd68192247b986197e18221edb157b23ea82455b. Tests compare both contracts, roles and parameters for the original 52 operations. The reference workflow covers the session, an unfiled TXT file, search, conversation, citation, download and logout. The scenarios in docs/validation/acceptance-en.md add checks with fictional data.

Use an isolated instance to test each client before introducing new values in an organization. Allow for additional formats, the review state and optional fields in responses. Empty filing or selection values may be absent. Active restrictions always appear in the conversation. Stop before resuming the conversation if a client cannot reproduce a restriction. On rejection record the path without parameters, status and correlation ID. Regenerate the client using the current contract. This revision makes no database change. To roll back, restore the previous images compatible with migration 0018 without modifying data.
