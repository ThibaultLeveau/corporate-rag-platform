#!/usr/bin/env bash
set -euo pipefail
export DB_PASSWORD=$(openssl rand -hex 32)
export DB_PORT=55483 DB_HOST=127.0.0.1 APP_PORT=18417
export BASE_URL="http://127.0.0.1:$APP_PORT"
stack() {
  docker compose --env-file /dev/null -p "rag-check-$$" -f compose.yaml -f compose.test.yaml "$@"
}
trap 'stack down --volumes' EXIT
stack up --wait db
alembic upgrade head
alembic downgrade base
alembic upgrade head
pytest -q
stack up --build --wait || { stack logs --tail 20 app; exit 1; }
curl --fail --silent "$BASE_URL/api/v1/health"
npm --prefix web run e2e
