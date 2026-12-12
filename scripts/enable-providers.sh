#!/usr/bin/env bash
# Explicit opt-in. Never replace an existing allowlist or encryption key.
set -euo pipefail
umask 077
if [[ ! -f .env || -L .env ]]; then
    echo "Run make init first / Lancer make init au préalable" >&2
    exit 1
fi
if ! grep -Eq '^[[:space:]]*(export[[:space:]]+)?EMBEDDING_ENCRYPTION_KEY[[:space:]]*=' .env; then
    key=$(openssl rand -hex 32)
    printf '\nEMBEDDING_ENCRYPTION_KEY=%s\n' "$key" >> .env
fi
if ! grep -Eq '^[[:space:]]*(export[[:space:]]+)?AI_PROVIDERS[[:space:]]*=' .env; then
    printf '\n%s\n' 'AI_PROVIDERS=["OpenAI","Mistral","Claude"]' >> .env
fi
