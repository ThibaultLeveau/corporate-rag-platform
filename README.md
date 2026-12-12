# Corporate RAG

Retrouver une information vérifiable dans les documents autorisés.

Find verifiable information in authorized documents.

## Démarrage local / Local setup

Docker Compose v2+, Make, OpenSSL, Bash. La première commande crée un fichier privé sans écraser un fichier existant. The first command creates a private configuration and will not overwrite an existing one.

```sh
make init
make up
export BASE_URL=http://127.0.0.1:8417
curl -fsS "$BASE_URL/api/v1/health"
```

[État / Status](http://127.0.0.1:8417/status) · [Aide / Help](http://127.0.0.1:8417/aide) · [Guide API / API guide](http://127.0.0.1:8417/docs/api). Manuel hors ligne / Offline manual [FR](manual/fr.md) · [EN](manual/en.md).

## Vérification / Verification

Python 3.12 (uv), Node 24+, Docker, Chromium. Sur Linux installer aussi les bibliothèques Chromium avec `cd web && npx playwright install-deps chromium` après installation. On Linux also install Chromium libraries with the same command after setup.

```sh
make install
make check
```

`make lint` vérifie le contrat OpenAPI et les types générés par `make contract`. `make audit` contrôle les dépendances et l’historique Git. `make test` utilise ses propres volumes temporaires et les ports locaux 55483 et 18417. Régénérer les captures avec `CAPTURE=1 make test`.

`make lint` checks OpenAPI and generated types from `make contract`. `make audit` checks dependencies and Git history. `make test` uses temporary isolated volumes and loopback ports 55483 and 18417. Rebuild screenshots with `CAPTURE=1 make test`.

FastAPI + Pydantic, SQLAlchemy + psycopg, Alembic, PostgreSQL + pgvector, React + Vite. Inter et Lucide sont servis localement. Inter and Lucide are served locally.
