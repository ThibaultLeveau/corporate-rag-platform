SHELL := /bin/bash
export PATH := $(CURDIR)/.venv/bin:$(PATH)

.PHONY: init up install contract check audit test lint
init:
	@umask 077; set -o noclobber; printf "DB_PASSWORD=%s\nENCRYPTION_KEY=%s\n" "$$(openssl rand -hex 32)" "$$(openssl rand -hex 32)" > .env
up:
	docker compose up --wait --build
install:
	uv sync --frozen --python 3.12
	npm --prefix web ci --ignore-scripts
	npm --prefix servicenow ci --ignore-scripts
	cd web && npx playwright install chromium
contract:
	.venv/bin/python -c 'from service.main import app; import json; print(json.dumps(app.openapi(),indent=2,sort_keys=True))' > openapi.json
	npm --prefix web run types
	.venv/bin/python scripts/reference.py
	cd web && npx prettier --write src/reference.json
lint:
	.venv/bin/ruff format --check service migrations tests scripts examples demo
	.venv/bin/ruff check service migrations tests scripts examples demo
	.venv/bin/mypy service migrations tests scripts examples demo
	$(MAKE) contract
	git diff --exit-code -- openapi.json web/src/contract.ts web/src/reference.json
	npm --prefix web run check
	npm --prefix servicenow test
	npm --prefix servicenow run build
	.venv/bin/python -m scripts.verify_servicenow
	git diff --exit-code -- servicenow/src/fluent/generated/keys.ts
	.venv/bin/python -m tests.python_groups inventory
	node web/check-browser-groups.js
audit:
	npm --prefix web audit
	npm --prefix servicenow audit
	.venv/bin/pip-audit --local
	.venv/bin/python scripts/audit_pillow.py
	docker run --rm -v "$(CURDIR):/repo:ro" zricethezav/gitleaks:v8.28.0 git /repo --redact
test:
	bash scripts/test.sh
check: lint audit test

.PHONY: check-core check-formats check-examples check-browsers
check-core check-formats check-examples check-browsers:
	bash scripts/test.sh $(@:check-%=%)

.PHONY: measure-reference
measure-reference:
	bash scripts/test.sh reference-v1
	bash scripts/test.sh reference-v2

.PHONY: check-incidents
check-incidents:
	bash scripts/test.sh incidents

.PHONY: example-transfer example-article
example-transfer example-article:
	bash scripts/test.sh $@

.PHONY: measure-presentations
measure-presentations:
	bash scripts/test.sh measure-presentations

.PHONY: measure-sheets
measure-sheets:
	bash scripts/test.sh measure-sheets

.PHONY: measure-ocr
measure-ocr:
	bash scripts/test.sh measure-ocr

.PHONY: measure-formats
measure-formats:
	bash scripts/test.sh measure-formats

.PHONY: measure-imports
measure-imports:
	bash scripts/test.sh measure-imports

LOCAL_COMPOSE := docker compose -f compose.yaml -f compose.local-model.yaml
.PHONY: local-model
local-model:
	bash scripts/local-model.sh
	$(LOCAL_COMPOSE) up --wait --build
	$(LOCAL_COMPOSE) exec -T app python -m service.embeddings
	$(LOCAL_COMPOSE) exec -T worker python -m service.embeddings

.PHONY: enable-providers
enable-providers:
	bash scripts/enable-providers.sh

.PHONY: measure-servicenow
measure-servicenow:
	bash scripts/test.sh measure-servicenow
