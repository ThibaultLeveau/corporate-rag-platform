# Operations

<!-- architecture -->
## Architecture and flows

The browser loads React from FastAPI. JSON requests use /api/v1. SQLAlchemy opens one transaction per request on PostgreSQL 17 with pgvector. The image serves the compiled client and keeps the manual outside the static directory. The /private-files volume is private. The only inference call is an explicit synthetic probe. Import, background processing, indexing, search and chat are outside this release. Generation keys are never used for embeddings.

<!-- data -->
## Data and concurrency

Each users account has a unique address. memberships contains role, suspension and language per organization. sessions retains a random identifier digest for 12 hours, the selection and CSRF protection. invitations stores a digest and expires after 48 hours. Consumption and membership creation are atomic. Failed attempts do not consume a link. attempts limits attempts per one-minute window.

Composite foreign keys in branches, teams, assignments and grants enforce isolation. Mutations lock the organization before rereading roles. The preview compares the ancestors of all teams for each active member. Changed effects invalidate confirmation. Cycles and deletion of referenced items are rejected.

<!-- rights -->
## Access controls

The first operator is created once locally. Operators create organizations and invite their first owners without implicit business access. This manual requires an operator session at the direct URL /docs/technique?lang=en or ?lang=fr. The server verifies the role on every read and prevents shared caching. No external resources.

Only the active owner manages the model, key, language and name of their active organization. Administrators manage members, grants, invitations, branches and teams without changing the owner role. Members view their access and set their own language. Suspension preserves their other organizations. Branch access requires membership in a direct or descendant team. Elevated roles and grants do not open restricted teams. Server checks still apply to open sessions.

<!-- config -->
## Configuration and secrets

Run `make init` once. Protect .env with mode 600. DB_PASSWORD protects the dedicated database. ENCRYPTION_KEY is a 32-byte hexadecimal value generated outside the database. Back it up in a separate vault. AES-256-GCM binds each key to its organization, provider and exact endpoint. Never regenerate this secret on an existing installation. If the endpoint changes or this secret is lost, the owner must replace the key. Removal disables generation from the next call.

GENERATION_PROVIDERS is an empty JSON object by default. Set full HTTPS endpoints and model identifiers accepted by each Chat Completions compatible provider. token_field is max_tokens or max_completion_tokens. Redirects and environment proxies are disabled. The probe has a 12-second total deadline. No fallback. See .env.example for a fictional example.

Opening settings or saving as the owner triggers POST generation/models, limited to 12 requests per minute per organization. The server replaces the /chat/completions suffix with /models on the same HTTPS destination and issues a GET using the bound key. Limits are 12 s and 1 MiB. It keeps approved identifiers present in data unless chat support is explicitly false. If listing fails, the local catalog remains available with a warning. Discovery never changes settings. The separate generation test is limited to 6 requests per minute. For a 424, check the internal reason code in the audit log to distinguish authentication, permissions, region, model, quota and rate failures. Never collect raw responses.

<!-- deployment -->
## Linux installation and migrations

On an isolated Linux host with Docker Compose, Make and OpenSSL, follow the README. Reserve a free loopback port and set APP_PORT and PUBLIC_ORIGIN with no trailing slash. For private HTTPS, use Tailscale Serve and the exact origin, such as https://machine.example.ts.net:8417. Never enable Funnel. ENVIRONMENT=production requires an HTTPS origin. Terminate TLS upstream. Use only the loopback port and keep PostgreSQL private.

`make up` builds the image, waits for PostgreSQL, runs Alembic and checks /api/v1/health. 0001 enables vector and 0002 creates identities and access controls. Verify with `docker compose exec app alembic current`. To roll back a populated database, restore the backup and previous image into a separate project. On a disposable database only, `alembic downgrade 0001` destroys all administration data. `alembic downgrade base` also removes vector without cascading.

<!-- backup -->
## Backup and restore

Freeze writes while copying both logical volumes. Run from a private directory outside the repository with COMPOSE_FILE pointing to the absolute Compose file. Encrypt archives and keep the application encryption key separately. Only restore trusted backups. Use the recovery project name below for a fresh installation with the same encryption secret and a different loopback port. Verify checksums before restoring.

```sh
umask 077
docker compose exec -T db pg_dump -U corporate -Fc corporate > data.dump
docker compose exec -T app tar -czf - -C /private-files . > files.tgz
sha256sum data.dump files.tgz > SHA256SUMS

sha256sum -c SHA256SUMS
export COMPOSE_PROJECT_NAME=corporate-recovery APP_PORT=18427
export PUBLIC_ORIGIN=http://127.0.0.1:18427 ENVIRONMENT=local
docker compose up --wait db
docker compose exec -T db pg_restore -U corporate -d corporate --exit-on-error --no-owner < data.dump
docker compose build app
docker compose run --rm --no-deps -T app tar -xzf - -C /private-files < files.tgz
docker compose up --wait
curl -fsS http://127.0.0.1:18427/api/v1/health
```

<!-- incident -->
## Checks and incidents

Before reopening, invalidate restored sessions and invitations, reconcile suspensions and grants since the backup, and verify cross-organization denials using a sample account. Keep recovery drills isolated without a live provider.

Track health, counts of 401, 403, 429 and 5xx responses, restarts and response times. Check `docker compose ps` and `docker compose logs --tail 50 app`. Match X-Request-ID to the access log. Never copy passwords, keys, tokens or links into tickets. For 503, check revision, disk, database and secret availability. For 424 or 502, check the approved model and endpoint and ask the owner to test.
