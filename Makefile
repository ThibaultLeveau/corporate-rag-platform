SHELL := /bin/bash
export PATH := $(CURDIR)/.venv/bin:$(PATH)

.PHONY: init up install contract check audit test lint
init:
	@umask 077; set -o noclobber; echo "DB_PASSWORD=$$(openssl rand -hex 32)" > .env
up:
	docker compose up --wait --build
install:
	uv sync --frozen --python 3.12
	npm --prefix web ci --ignore-scripts
	cd web && npx playwright install chromium
contract:
	.venv/bin/python -c 'from service.main import app; import json; print(json.dumps(app.openapi(),indent=2,sort_keys=True))' > openapi.json
	npm --prefix web run types
lint:
	.venv/bin/ruff format --check service migrations tests
	.venv/bin/ruff check service migrations tests
	.venv/bin/mypy service migrations tests
	$(MAKE) contract
	git diff --exit-code -- openapi.json web/src/contract.ts
	npm --prefix web run check
audit:
	npm --prefix web audit
	.venv/bin/pip-audit --local
	docker run --rm -v "$(CURDIR):/repo:ro" zricethezav/gitleaks:v8.28.0 git /repo --redact
test:
	bash scripts/test.sh
check: lint audit test
