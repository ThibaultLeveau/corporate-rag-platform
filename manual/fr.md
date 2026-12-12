# Exploitation
## Installation
Sur un hôte Linux avec Docker Compose, exécuter `make init` puis `make up`. FastAPI sert le client React et contrôle PostgreSQL avec pgvector. Le port 8417 est local. La base et les fichiers privés utilisent deux volumes distincts.
## Incident
Contrôler `docker compose ps`, puis `docker compose logs --tail 50 app`. Vérifier PostgreSQL et la révision avec `docker compose exec app alembic current`. La révision 0001 active vector. Sur base dédiée vide uniquement, `docker compose exec app alembic downgrade base` retire l’extension sans cascade. Conserver les volumes.
