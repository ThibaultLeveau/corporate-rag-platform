#!/usr/bin/env bash
set -euo pipefail
export EMBEDDING_MODELS='["fixture","alternate"]' EMBEDDING_MODEL=fixture EMBEDDING_ENDPOINT=https://embed.example.com/v1/embeddings EMBEDDING_KEY=synthetic
export FILES_DIR=$(mktemp -d)
export DB_PASSWORD=$(openssl rand -hex 32)
export DB_PORT=55483 DB_HOST=127.0.0.1 APP_PORT=18417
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
trap 'stack down --volumes; rm -rf "$FILES_DIR"' EXIT
stack up --wait db
alembic upgrade head
alembic downgrade base
alembic upgrade 0001
alembic upgrade 0002
alembic upgrade head
pytest -q
stack up --build --wait || { stack logs --tail 20 app; exit 1; }
curl --fail --silent "$BASE_URL/api/v1/health"
python scripts/check_examples.py
EMAIL=operator@example.com PASSWORD="$TEST_PASSWORD" python examples/administration.py
python -m tests.seed
python -m tests.corpus
npm --prefix web run e2e
# Verify both archives on disposable resources only. No writes during backup.
stack exec -T db createdb -U corporate recovery
stack exec -T db pg_dump -U corporate -Fc corporate | stack exec -T db pg_restore -U corporate -d recovery --exit-on-error --no-owner
counts="SELECT (SELECT count(*) FROM users), (SELECT count(*) FROM memberships), (SELECT count(*) FROM teams)"
original=$(stack exec -T db psql -U corporate -d corporate -Atc "$counts")
restored=$(stack exec -T db psql -U corporate -d recovery -Atc "$counts")
test -n "$original" && test "$original" = "$restored" || exit 1
stack exec -T app sh -c 'printf "atlas" > /private-files/check && tar -czf - -C /private-files .' |
  stack exec -T app sh -c 'mkdir /tmp/recovery && tar -xzf - -C /tmp/recovery && test "$(cat /tmp/recovery/check)" = atlas'
echo "Database and private file restore verified"
