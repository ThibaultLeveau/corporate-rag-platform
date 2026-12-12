# Exploitation

<!-- architecture -->
## Architecture et flux

Le navigateur charge React depuis FastAPI. Les requêtes JSON passent par /api/v1. SQLAlchemy ouvre une transaction par requête sur PostgreSQL 17 avec pgvector. L’image sert le client compilé et garde le manuel hors du répertoire statique. Le volume /private-files est privé. Le seul appel d’inférence est un test synthétique explicite. L’import, le traitement asynchrone, l’indexation, la recherche et le chat sont hors de cette livraison. Aucune clé de génération ne sert aux embeddings.

<!-- data -->
## Données et concurrence

Un compte users a une adresse unique. memberships porte le rôle, la suspension et la langue par organisation. sessions conserve l’empreinte d’un identifiant aléatoire pendant 12 h, la sélection et la protection CSRF. invitations contient une empreinte et expire en 48 h. La consommation et la création de l’appartenance sont atomiques. Une tentative échouée ne consomme pas le lien. attempts limite les essais par fenêtre d’une minute.

Les clés étrangères composées de branches, teams, assignments et grants garantissent le cloisonnement. Les mutations verrouillent l’organisation avant de relire le rôle. La prévisualisation calcule la différence des ancêtres de toutes les équipes de chaque membre actif. Un changement des effets invalide la confirmation. Les cycles et suppressions d’éléments utilisés sont refusés.

<!-- rights -->
## Contrôles d’accès

Le premier opérateur est créé une seule fois en local. Il crée les organisations et invite leur premier responsable, sans accès métier implicite. Ce manuel est réservé à sa session sur l’URL directe /docs/technique?lang=fr ou ?lang=en. Le serveur vérifie le rôle à chaque lecture et interdit le cache partagé. Aucune ressource externe.

Le responsable actif gère le modèle, la clé, la langue et le nom de sa seule organisation active. Un administrateur gère membres, délégations, invitations, branches et équipes sans pouvoir modifier le rôle de responsable. Un membre voit ses accès et règle sa langue. La suspension laisse ses autres organisations intactes. L’accès effectif à une branche exige une équipe rattachée ou descendante. Un rôle élevé ou une délégation n’ouvre aucune équipe restreinte. Les sessions restent soumises aux contrôles serveur.

<!-- config -->
## Configuration et secrets

Exécuter `make init` une fois. Protéger .env en mode 600. DB_PASSWORD protège la base dédiée. ENCRYPTION_KEY est une valeur hexadécimale de 32 octets générée hors base. La sauvegarder dans un coffre distinct. AES-256-GCM lie chaque clé à l’organisation, au fournisseur et à son adresse exacte. Ne pas régénérer ce secret sur une installation existante. Si l’adresse change ou si le secret est perdu, le responsable doit remplacer la clé. Un retrait désactive la génération dès le prochain appel.

GENERATION_PROVIDERS est un objet JSON vide par défaut. Définir les adresses HTTPS complètes et les identifiants de modèles acceptés par chaque fournisseur compatible Chat Completions. Le champ token_field vaut max_tokens ou max_completion_tokens. Les redirections et les proxys d’environnement sont désactivés. Le délai total du test est de 12 s. Aucun repli. Exemple fictif dans .env.example.

À l’ouverture des paramètres ou après enregistrement, le responsable déclenche POST generation/models, limité à 12 appels par minute par organisation. Le serveur remplace le suffixe /chat/completions par /models à la même adresse HTTPS et effectue un GET avec la clé liée. Limites de 12 s et 1 Mio. Il conserve les identifiants approuvés présents dans data, sauf incompatibilité explicite avec le chat. Si la liste est inaccessible, le catalogue local reste disponible avec un avertissement. La détection ne modifie aucun réglage. Le test de génération reste distinct, limité à 6 appels par minute. En cas de 424, vérifier le code interne reason du journal pour distinguer authentification, droits, région, modèle, quota et fréquence. Ne jamais collecter la réponse brute.

<!-- deployment -->
## Installation Linux et migrations

Sur un hôte Linux isolé avec Docker Compose, Make et OpenSSL, suivre le README. Réserver un port local libre, définir APP_PORT et PUBLIC_ORIGIN sans barre finale. Pour le HTTPS privé, utiliser Tailscale Serve et l’origine exacte, par exemple https://machine.example.ts.net:8417. Ne jamais activer Funnel. ENVIRONMENT=production exige une origine HTTPS. La terminaison TLS doit être assurée en amont. Utiliser uniquement le port local et ne pas publier PostgreSQL.

`make up` construit l’image, attend PostgreSQL, applique Alembic et vérifie /api/v1/health. 0001 active vector et 0002 crée les comptes et les accès. Vérifier `docker compose exec app alembic current`. En cas de retour arrière sur une base peuplée, restaurer la sauvegarde et l’image précédente dans un projet distinct. Sur la base jetable uniquement, `alembic downgrade 0001` détruit toutes les données d’administration. `alembic downgrade base` retire aussi vector sans cascade.

<!-- backup -->
## Sauvegarde et restauration

Geler les écritures pendant la copie des deux volumes logiques. Exécuter depuis un répertoire privé hors dépôt avec COMPOSE_FILE pointant vers le fichier Compose absolu. Chiffrer les archives et conserver la clé de chiffrement applicative séparément. Utiliser uniquement une sauvegarde de confiance. Pour restaurer, affecter le nom de projet de récupération ci-dessous à une installation neuve, avec le même secret de chiffrement et un autre port local. Vérifier les sommes avant restauration.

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
## Contrôles et incidents

Avant toute réouverture, invalider sessions et invitations restaurées, contrôler les suspensions et les délégations depuis la sauvegarde et vérifier sur un compte fictif les refus interentreprises. Pour une restauration d’exercice, conserver la copie isolée sans fournisseur réel.

Suivre la santé, le nombre de 401, 403, 429 et 5xx, les redémarrages et les temps de réponse. Contrôler `docker compose ps`, puis `docker compose logs --tail 50 app`. Rapprocher X-Request-ID du journal d’accès. Aucun mot de passe, clé, token ou lien ne doit être copié dans un ticket. En cas de 503, vérifier la révision, l’espace, la base et la disponibilité du secret. En cas de 424 ou 502, contrôler modèle et adresse approuvée puis faire tester le responsable.
