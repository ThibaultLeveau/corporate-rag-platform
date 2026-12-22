#!/usr/bin/env bash
set -euo pipefail
suite="${1:-all}"
if (( $# > 1 )); then echo "Expected one test suite" >&2; exit 2; fi
case "$suite" in
  all|core|formats|examples|browsers|incidents|reference-v1|reference-v2|example-transfer|example-article|measure-servicenow|measure-formats|measure-imports|measure-ocr|measure-sheets|measure-presentations) ;;
  *) echo "Unknown test suite" >&2; exit 2 ;;
esac
export RECOVERY_PROJECT=fr-mobile
case "$suite" in
  core) export RECOVERY_PROJECT=en-mobile ;;
  formats) export RECOVERY_PROJECT=en-desktop ;;
  browsers) export RECOVERY_PROJECT=fr-desktop ;;
esac
export AI_PROVIDERS='["OpenAI","Mistral","Claude"]' EMBEDDING_ENCRYPTION_KEY=$(openssl rand -hex 32)
export EMBEDDING_MODELS='["fixture","alternate"]' EMBEDDING_MODEL=fixture EMBEDDING_ENDPOINT=https://embed.example.com/v1/embeddings EMBEDDING_KEY=synthetic
export FILES_DIR=$(mktemp -d)
export DB_PASSWORD=$(openssl rand -hex 32)
export DB_PORT=55483 DB_HOST=127.0.0.1 APP_PORT=18417
if [[ "$suite" == browsers || "$suite" == incidents || "$suite" == reference-* || "$suite" == example-* || "$suite" == measure-formats || "$suite" == measure-imports || "$suite" == measure-ocr ]]; then
  export DB_PORT=55484 APP_PORT=18521
fi
export BASE_URL="http://127.0.0.1:$APP_PORT"
export PUBLIC_ORIGIN="$BASE_URL" ENVIRONMENT=local
export GENERATION_PROVIDERS='{"Alpha":{"endpoint":"https://alpha.example.com/v1/chat/completions","models":["alpha","alpha-mini"]},"Beta":{"endpoint":"https://beta.example.com/v1/chat/completions","models":["beta"]}}'
export TEST_PASSWORD=$(openssl rand -hex 24) ENCRYPTION_KEY=$(openssl rand -hex 32)
compose_files=(-f compose.yaml -f compose.test.yaml)
if [[ "${CAPTURE:-}" == 1 ]]; then
  compose_files+=(-f compose.capture.yaml)
fi
stack() {
  docker compose --env-file /dev/null -p "rag-check-$$" "${compose_files[@]}" "$@"
}
recovery() {
  docker compose --env-file /dev/null -p "rag-restore-$$" "${compose_files[@]}" "$@"
}
trap 'recovery down --volumes; stack down --volumes; rm -rf "$FILES_DIR"' EXIT
if [[ "$suite" == measure-sheets || "$suite" == measure-presentations ]]; then
  stack build worker
  module="${suite//-/_}"
  python -m "tests.$module" fixtures |
    stack run --rm --no-deps -T worker python -c "$(cat "tests/$module.py")"
  exit 0
fi
stack up --wait db
if [[ "$suite" == reference-* || "$suite" == measure-formats ]]; then
  case "${REFERENCE_PROFILE:-fixture}" in
    fixture) ;;
    minilm)
      bash scripts/local-model.sh
      export MODEL_DIR="$PWD/.local/minilm"
      export EMBEDDING_MODEL=paraphrase-multilingual-MiniLM-L12-v2
      ;;
    *) echo "Choose fixture or minilm" >&2; exit 2 ;;
  esac
fi
if [[ "$suite" == measure-formats ]]; then
  if [[ "${REFERENCE_PROFILE:-fixture}" == minilm ]]; then
    compose_files+=(-f compose.local-model.yaml)
  fi
  alembic upgrade head
  stack up --build --wait --wait-timeout 90
  python -m tests.seed
  python -m tests.measure_formats
  for component in app worker db; do
    echo "$component peak bytes"
    stack exec -T "$component" cat /sys/fs/cgroup/memory.peak
  done
  exit 0
fi
if [[ "$suite" == reference-* ]]; then
  export MEASURE_REFERENCE=1
  source_dir="$PWD"
  if [[ "$suite" == reference-v1 ]]; then
    # Export only the pinned release. No switch of the developer's branch.
    original=dd68192247b986197e18221edb157b23ea82455b
    source_dir="$FILES_DIR/released"
    mkdir "$source_dir"
    git archive "$original" service migrations tests alembic.ini pyproject.toml uv.lock |
      tar -xf - -C "$source_dir"
    cp tests/reference_set.py tests/test_reference_search.py "$source_dir/tests/"
    (cd "$source_dir" && uv sync --frozen --python 3.12)
  fi
  echo "Benchmark $suite with $EMBEDDING_MODEL"
  (
    cd "$source_dir"
    .venv/bin/alembic upgrade head
    cases=(tests/test_reference_search.py)
    if [[ "$suite" == reference-v2 ]]; then
      cases+=(tests/test_search_plan.py::test_ranking_workload)
    fi
    .venv/bin/python -m pytest -q -s --tb=short "${cases[@]}"
  )
  exit 0
fi
alembic upgrade head
if [[ "$suite" == measure-servicenow ]]; then
  stack build worker
  SN_OCR_IMAGE="rag-check-$$-worker" pytest -q -s tests/measure_servicenow.py
  exit 0
fi
if [[ "$suite" == measure-ocr ]]; then
  stack up --build --wait
  python -m tests.seed
  python -m tests.ocr_duration "$(stack ps -q worker)" "rag-check-$$"
  stack exec -T worker sh -ec '
    cat /sys/fs/cgroup/memory.peak
    grep ^usage_usec /sys/fs/cgroup/cpu.stat'
  exit 0
fi
if [[ "$suite" == measure-imports ]]; then
  stack up --build --wait
  python -m tests.corpus
  python -m tests.seed
  python -m tests.measure_imports
  for service in app worker db; do
    printf '%s ' "$service"
    stack exec -T "$service" sh -ec '
      cat /sys/fs/cgroup/memory.peak
      grep ^usage_usec /sys/fs/cgroup/cpu.stat'
  done
  exit 0
fi
if [[ "$suite" == browsers || "$suite" == examples || "$suite" == example-* ]]; then
  python -c 'import os; from service.bootstrap import bootstrap; bootstrap("operator@example.com", "Operator", os.environ["TEST_PASSWORD"])'
else
  if [[ "$suite" == incidents ]]; then
    # Match the loopback connection to the disposable container before downgrading.
    export INCIDENT_DB_SYSTEM_ID
    INCIDENT_DB_SYSTEM_ID=$(stack exec -T db psql -U corporate -d corporate -Atc 'SELECT system_identifier FROM pg_control_system()')
    python -c 'from tests.upgrade import verify_target; verify_target()'
  fi
  alembic downgrade base
  alembic upgrade 0001
  alembic upgrade 0002
  alembic upgrade 0003
  python -m tests.upgrade
  if [[ "$suite" == all ]]; then
    pytest -q
  elif [[ "$suite" == incidents ]]; then
    pytest -q tests/test_incident_recovery.py tests/test_health.py tests/test_checkpoints.py \
      tests/test_ocr_languages.py tests/test_embedding_checkpoints.py tests/test_provider_budgets.py \
      tests/test_processing_deadlines.py tests/test_offline_index.py \
      tests/test_providers.py::test_reindex_cutover_cancellation_and_failure \
      tests/test_providers.py::test_reindex_lost_lease_and_owner_revocation \
      tests/test_knowledge.py::test_versions_recovery_deletion
  else
    python -m tests.python_groups "$suite"
  fi
fi
stack build app worker
if [[ "$suite" == all || "$suite" == core || "$suite" == formats || "$suite" == incidents ]]; then
  # Copy the host sandbox before starting either writer. Otherwise the worker
  # can acknowledge a pending purge on an empty volume, then receive the file.
  COPYFILE_DISABLE=1 tar --no-xattrs -cf - -C "$FILES_DIR" . |
    stack run --rm --no-deps -T app tar --no-same-owner --no-overwrite-dir -xf - -C /private-files
fi
stack up --no-build --wait || { stack logs --tail 20 app; exit 1; }
curl --fail --silent --max-time 10 "$BASE_URL/api/v1/health"
if [[ "$suite" == all || "$suite" == examples || "$suite" == example-transfer ]]; then
  EMAIL=operator@example.com PASSWORD="$TEST_PASSWORD" python -m examples.transfer
fi
if [[ "$suite" == all || "$suite" == examples || "$suite" == example-article ]]; then
  EMAIL=operator@example.com PASSWORD="$TEST_PASSWORD" python -m examples.article
fi
if [[ "$suite" == all || "$suite" == examples ]]; then
  EMAIL=operator@example.com PASSWORD="$TEST_PASSWORD" python -m examples.servicenow
fi
if [[ "$suite" == example-* ]]; then exit 0; fi
python -m tests.corpus
if [[ "$suite" == all || "$suite" == examples || "$suite" == incidents ]]; then
  stack exec -T worker python - < tests/ocr_checks.py
  if [[ "$suite" != incidents ]]; then python scripts/check_examples.py; fi
fi
# Index the example before testing that the platform model is locked.
EMAIL=operator@example.com PASSWORD="$TEST_PASSWORD" python examples/administration.py
python -m tests.seed
if [[ "$suite" == incidents ]]; then
  stack exec -T worker sh -ec 'stat /tmp/heartbeat && df -h /private-files /tmp && df -i /private-files /tmp' >/dev/null
  stack exec -T db sh -ec 'df -h "$PGDATA" && df -i "$PGDATA"' >/dev/null
  for component in app worker; do
    packs=$(stack exec -T "$component" /usr/bin/tesseract --list-langs)
    grep -qx 'eng' <<<"$packs"
    grep -qx 'fra' <<<"$packs"
  done
  python -m tests.import_drill "$(stack ps -q worker)" "rag-check-$$"
  stack up --no-build --wait --wait-timeout 60
  curl --fail --silent --max-time 10 "$BASE_URL/api/v1/health"
  echo "Incident recovery verified on the disposable stack"
  exit 0
fi
if [[ "$suite" == all || "$suite" == formats ]]; then
  python -m tests.measure_formats
fi
python -m tests.slide_seed
if [[ "$suite" == all || "$suite" == examples ]]; then
  python -m tests.legacy
  npm --prefix web run legacy
  # Interrupt only the worker of this disposable Compose project.
  python -m tests.import_drill "$(stack ps -q worker)" "rag-check-$$"
  python -m tests.ocr_drill "$(stack ps -q worker)" "rag-check-$$"
fi
RAG_BROWSER_GROUP="$suite" npm --prefix web run e2e
python -m tests.recovery prepare
# Stop both writers before capturing the database and matching private volume.
umask 077
stack stop worker app
counts="SELECT (SELECT count(*) FROM users), (SELECT count(*) FROM memberships),
  (SELECT count(*) FROM teams), (SELECT count(*) FROM documents),
  (SELECT md5(string_agg(link_ref::text,',' ORDER BY id)) FROM documents),
  (SELECT count(*) FROM versions), (SELECT count(*) FROM passages),
  (SELECT md5(string_agg(document_id::text || '/' || number::text,',' ORDER BY document_id,number)) FROM versions WHERE preview_only),
  (SELECT md5(string_agg(id::text,',' ORDER BY id)) FROM import_batches WHERE preview_only),
  (SELECT count(*) FROM versions WHERE quality IS NOT NULL),
  (SELECT count(*) FROM versions WHERE change_note IS NOT NULL), (SELECT count(*) FROM versions WHERE note_revision IS NOT NULL),
  (SELECT sum(runs) FROM versions), (SELECT sum(window_count) FROM versions),
  (SELECT count(*) FROM turns), (SELECT count(*) FROM dependencies),
  (SELECT count(*) FROM passage_parts), (SELECT count(*) FROM search_checks), (SELECT count(*) FROM check_documents),
  (SELECT count(*) FROM documents WHERE steward IS NOT NULL OR expires_at IS NOT NULL OR reviewed_at IS NOT NULL),
  (SELECT count(*) FROM passages WHERE attachment_id IS NOT NULL),
  (SELECT count(*) FROM article_attachments), (SELECT count(*) FROM attachment_keys),
  (SELECT md5(string_agg(encode(checksum,'hex'),',' ORDER BY id,draft_id,document_id,version)) FROM article_attachments),
  (SELECT count(*) FROM article_reviews), (SELECT count(*) FROM article_comments),
  (SELECT count(*) FROM review_actions), (SELECT count(*) FROM review_actions WHERE review_id IS NULL),
  (SELECT count(*) FROM article_publications), (SELECT count(*) FROM article_publications WHERE document_id IS NULL),
  (SELECT count(*) FROM versions WHERE submitted_draft IS NOT NULL),
  (SELECT count(*) FROM draft_creations WHERE operation='markdown'),
  (SELECT count(*) FROM draft_creations), (SELECT count(*) FROM draft_creations WHERE operation='copy'), (SELECT count(*) FROM draft_creations WHERE draft_id IS NULL),
  (SELECT count(*) FROM passages WHERE article_index IS NOT NULL),
  (SELECT count(*) FROM article_drafts WHERE article_layout IS NOT NULL), (SELECT count(*) FROM versions WHERE article_layout IS NOT NULL),
  (SELECT count(*) FROM article_drafts), (SELECT count(*) FROM draft_images),
  (SELECT count(*) FROM import_batches), (SELECT count(*) FROM import_items),
  (SELECT count(*) FROM import_additions),
  (SELECT count(*) FROM versions WHERE working_copy='[]'),
  (SELECT count(*) FROM versions WHERE review_copy_id IS NOT NULL),
  (SELECT count(*) FROM ocr_runs), (SELECT count(*) FROM ocr_run_pages),
  (SELECT count(*) FROM extraction_pages WHERE automatic_language),
  (SELECT count(*) FROM ocr_corrections),
  (SELECT count(*) FROM extraction_pages WHERE layer_warning IS NOT NULL),
  (SELECT count(*) FROM extraction_pages), (SELECT count(*) FROM extraction_pages WHERE payload IS NOT NULL),
  (SELECT count(*) FROM versions WHERE cardinality(excluded_pages)>0),
  (SELECT count(*) FROM source_blocks), (SELECT count(*) FROM passages WHERE block_id IS NOT NULL),
  (SELECT count(*) FROM embedding_batches), (SELECT count(*) FROM versions WHERE embedding_progress IS NOT NULL),
  (SELECT count(*) FROM extraction_checkpoints), (SELECT count(*) FROM versions WHERE extraction_reused),
  (SELECT count(*) FROM import_previews), (SELECT count(*) FROM import_confirmations),
  (SELECT count(*) FROM upload_sessions), (SELECT count(*) FROM upload_parts),
  (SELECT count(*) FROM conversation_documents), (SELECT count(*) FROM folders),
  (SELECT count(*) FROM documents WHERE folder_id IS NOT NULL OR archived OR cardinality(tags)>0)"
original=$(stack exec -T db psql -U corporate -d corporate -Atc "$counts")
stack exec -T db pg_dump -U corporate -Fc corporate > "$FILES_DIR/data.dump"
stack run --rm --no-deps -T app tar -czf - -C /private-files . > "$FILES_DIR/files.tgz"
stack run --rm --no-deps -T app sh -c 'cd /private-files && find . -type f -exec sha256sum {} +' > "$FILES_DIR/documents.sha256"
(cd "$FILES_DIR" && shasum -a 256 data.dump files.tgz documents.sha256 > SHA256SUMS)
stack stop db

# Reuse only the released loopback ports. Both destination volumes are new.
(cd "$FILES_DIR" && shasum -a 256 -c SHA256SUMS)
recovery up --wait db
recovery exec -T db pg_restore -U corporate -d corporate --exit-on-error --no-owner < "$FILES_DIR/data.dump"
restored=$(recovery exec -T db psql -U corporate -d corporate -Atc "$counts")
test -n "$original" && test "$original" = "$restored" || exit 1
recovery exec -T db psql -U corporate -d corporate -v ON_ERROR_STOP=1 \
  -c 'DELETE FROM sessions; DELETE FROM invitations;'
test "$(recovery exec -T db psql -U corporate -d corporate -Atc \
  'SELECT (SELECT count(*) FROM sessions) + (SELECT count(*) FROM invitations)')" = 0
recovery build app worker
recovery run --rm --no-deps -T app tar -xzf - -C /private-files < "$FILES_DIR/files.tgz"
recovery run --rm --no-deps -T app sh -c 'cd /private-files && sha256sum --quiet -c -' < "$FILES_DIR/documents.sha256"
recovery exec -T db psql -U corporate -d corporate -Atc \
  "SELECT storage::text, size FROM versions WHERE state='ready' OR disk_original
   UNION ALL SELECT u.storage::text, max((p.part-1)*1048576+p.size)
   FROM upload_sessions u JOIN upload_parts p ON (u.org_id,u.id)=(p.org_id,p.upload_id)
   GROUP BY u.storage ORDER BY 1" > "$FILES_DIR/expected"
recovery run --rm --no-deps -T app sh -c \
  'cd /private-files && for file in *; do stat -c "%n|%s" "$file"; done' | LC_ALL=C sort > "$FILES_DIR/actual"
diff -u "$FILES_DIR/expected" "$FILES_DIR/actual"
recovery exec -T db psql -U corporate -d corporate -Atc \
  "SELECT encode(sha256,'hex') || '  ./' || storage FROM versions WHERE state='ready' OR disk_original" > "$FILES_DIR/received.sha256"
if test -s "$FILES_DIR/received.sha256"; then
  recovery run --rm --no-deps -T app sh -c 'cd /private-files && sha256sum --quiet -c -' < "$FILES_DIR/received.sha256"
fi
recovery up --wait
curl --fail --silent --max-time 10 "$BASE_URL/api/v1/health"
python -m tests.recovery verify
echo "Database, file checksums and access controls verified on new volumes"
