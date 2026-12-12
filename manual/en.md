# Operations
## Installation
On Linux with Docker Compose, run `make init` then `make up`. FastAPI serves React and checks PostgreSQL with pgvector. Port 8417 is local. The database and private files have separate volumes.
## Incident
Check `docker compose ps`, then `docker compose logs --tail 50 app`. Verify PostgreSQL and the revision with `docker compose exec app alembic current`. Revision 0001 enables vector. On an empty dedicated database only, `docker compose exec app alembic downgrade base` removes the extension without cascading. Keep the volumes.
