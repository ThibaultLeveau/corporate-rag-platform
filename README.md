# Corporate RAG

Interrogez les publications autorisées de votre organisation, d’une branche ou d’une équipe. L’assistant privé cite les pages, sections, diapositives, cellules et lignes des documents autorisés. Les versions sont indexées en arrière-plan.

Query authorized publications across your organization, a branch or a team. The private assistant cites pages, sections, slides, cells and lines from authorized documents. Versions are indexed in the background.

[Démonstration / Demo](demo/README.md) · Boucle d’Ouest. Importer ou rejouer 94 publications fictives en français dans une organisation dédiée. Install or replay 94 fictional French publications across 11 teams in a dedicated organization.

## Évaluation RAG / RAG evaluation

Le responsable de l’organisation active et les opérateurs de plateforme qui en sont membres peuvent ouvrir [Évaluation RAG](/aide?lang=fr#evaluation-access) sous **Documents** dans le menu. Le [Guide API](/docs/api?lang=fr#guide-evaluations) regroupe les dix opérations et leurs exemples cURL. Chaque auteur peut générer un jeu privé, importer ou exporter le JSON puis rejouer les mêmes questions après chaque changement. Voir [Préparer un jeu de référence](/aide?lang=fr#evaluation-create) et [Comparer deux versions](/aide?lang=fr#evaluation-score). Le score inclut les abstentions attendues et les erreurs techniques. Une question multisource doit exiger deux faits pour une même décision. Mesurer séparément le rappel des sources dans les cinq premiers résultats et la réussite des réponses sur le jeu complet. Relire les corrections du modèle. La génération et les tests peuvent être facturés.

The active organization’s owner and platform operators with membership can open [RAG evaluation](/aide?lang=en#evaluation-access) below **Documents** in the menu. The [API guide](/docs/api?lang=en#guide-evaluations) covers the ten operations and their cURL examples. Each author can generate a private set, import or export JSON and replay the same questions after each change. See [Prepare a reference set](/aide?lang=en#evaluation-create) and [Compare two versions](/aide?lang=en#evaluation-score). Scores include expected abstentions and technical errors. A multi-source question must require two facts for a single decision. Measure source recall in the top five separately from answer success across the full set. Review model verdicts. Generation and tests may incur charges.

## Démarrage local / Local setup

Docker Compose v2+, Make, OpenSSL, Bash. La première commande crée un fichier privé sans écraser un fichier existant. The first command creates a private configuration and will not overwrite an existing one.

```sh
make init
make up
export BASE_URL=http://127.0.0.1:8417
curl -fsS "$BASE_URL/api/v1/health"
docker compose exec app python -m service.bootstrap operator@example.com --name "Operator"
```

1. Remplacer l’adresse fictive et saisir un mot de passe unique de 12 caractères minimum dans le terminal. Cette commande locale refuse un second opérateur.
2. Ouvrir [l’application](http://127.0.0.1:8417), se connecter puis choisir **Créer une organisation**. Copier le lien privé du responsable. Il est valable 48 h et ne sert qu’une fois. Aucun envoi automatique.
3. Le responsable accepte le lien, définit son mot de passe ou utilise son compte existant. Il peut créer des branches et équipes, inviter des membres et gérer leurs accès.
4. Dans **Organisation → Paramètres → Modèle de langage**, sélectionner un fournisseur et un modèle autorisés, saisir la clé puis **Enregistrer**. La liste des modèles approuvés visibles avec la clé se met à jour à l’ouverture et après enregistrement. **Actualiser** relance la détection sans changer le modèle. **Tester la connexion** envoie un message synthétique potentiellement facturé. Un administrateur délégué ne peut pas accéder à ces réglages.

1. Replace the sample email and enter a unique password of at least 12 characters in the terminal. The local command refuses a second operator.
2. Open the [application](http://127.0.0.1:8417), sign in and choose **Create organization**. Copy the owner’s private link. It is valid once for 48 hours. No email is sent.
3. The owner accepts the link with a new password or an existing account. They can create branches and teams, invite members and manage access.
4. Under **Organization → Settings → Language model**, choose an approved provider and model, enter the key and **Save**. The approved models visible to the key refresh when you open settings and after saving. **Refresh** repeats discovery without changing the model. **Test connection** sends a potentially billable synthetic message. Delegated administrators cannot access these settings.

[État / Status](http://127.0.0.1:8417/status) · [Aide](http://127.0.0.1:8417/aide?lang=fr) · [Help](http://127.0.0.1:8417/aide?lang=en) · [Guide API](http://127.0.0.1:8417/docs/api?lang=fr) · [API guide](http://127.0.0.1:8417/docs/api?lang=en) · [OpenAPI](http://127.0.0.1:8417/api/v1/openapi.json).

Dans **Aide** et **Guide API**, ouvrez un thème pour afficher ses rubriques. Le nombre à droite indique combien il en contient. Sur mobile, **Sommaire** rouvre le menu depuis la page en cours. La recherche parcourt aussi les thèmes repliés.

In **Help** and the **API guide**, expand a topic to see its sections. The number on the right shows how many it contains. On mobile, **Contents** reopens the menu from the current page. Search includes collapsed topics.

## Configuration

Les services externes sont désactivés par défaut. Après `make init`, exécuter `make enable-providers` puis `make local-model` (MiniLM) ou `make up` (sans montage local). Sur une installation existante, sauvegarder la base, les fichiers et les secrets avant la migration 0004. **Ne pas relancer `make init`**. La commande d’activation ajoute uniquement les variables absentes de `.env`. Elle préserve les destinations personnalisées et les clés OpenAI enregistrées.

- `AI_PROVIDERS` autorise les destinations officielles OpenAI, Mistral et Claude pour la génération, OpenAI et Mistral pour les embeddings. Pour limiter la liste, utiliser un sous-ensemble JSON dans [.env.example](.env.example). Les entrées `GENERATION_PROVIDERS` existantes restent prioritaires pour la génération.
- Dans **Paramètres → Fournisseurs**, le responsable ajoute et teste une clé par fournisseur et par usage. Choisir ensuite les modèles dans **Paramètres**. Les clés des autres connexions sont conservées. Pour revenir au modèle de la plateforme, sélectionner **Par défaut sur la plateforme**. Confirmer toute réindexation des documents existants. L’index précédent reste disponible jusqu’à la bascule.
- Conserver séparément et hors base `ENCRYPTION_KEY` et `EMBEDDING_ENCRYPTION_KEY`. Saisir les clés API de l’organisation uniquement dans l’application. Le manuel opérateur est accessible par saisie directe de `/docs/technique?lang=fr` après connexion.

External services are off by default. After `make init`, run `make enable-providers` then `make local-model` (MiniLM) or `make up` (no local mount). On an existing installation, back up the database, files and secrets before migration 0004. **Do not rerun `make init`**. The enable command only adds missing variables to `.env`. It preserves custom destinations and saved OpenAI keys.

- `AI_PROVIDERS` approves official OpenAI, Mistral and Claude generation endpoints and OpenAI and Mistral embeddings. To restrict this list, use a JSON subset of the example in [.env.example](.env.example). Existing `GENERATION_PROVIDERS` entries take precedence for generation.
- Under **Settings → Providers**, the owner adds and tests a key per provider and purpose. Then choose the models under **Settings**. Other connections keep their keys. Choose **Platform default** to restore the platform model. Confirm reindexing for existing documents. The previous index stays available until cutover.
- Store `ENCRYPTION_KEY` and `EMBEDDING_ENCRYPTION_KEY` separately outside the database. Only enter organization API keys in the app. Operators can type `/docs/technique?lang=en` directly after sign-in.

En cas de changement pendant **Tester la connexion** ou **Actualiser**, choisir **Recharger les paramètres** et vérifier le modèle avant un nouvel appel. Le serveur écarte un résultat périmé avec `409 provider_changed`. Tester sur des données fictives avec `tests/test_provider_checks.py`. Aucun changement de schéma.

If settings change during **Test connection** or **Refresh**, choose **Reload settings** and verify the model before another call. The server discards a stale result with `409 provider_changed`. Test with synthetic data using `tests/test_provider_checks.py`. The schema is unchanged.

### Auto, Fast et Deep Think

Dans **Assistant**, Auto choisit le mode avec un petit modèle du fournisseur autorisé. Fast garde la recherche interne. Deep Think planifie, recoupe les sources et vérifie les citations en arrière-plan. Ouvrez la ligne Deep Think pour suivre ou annuler une recherche. Les exemples de [la référence API](http://127.0.0.1:8417/docs/api?lang=fr) acceptent `ANSWER_MODE=deep_think` et `RUN_ID`. Sans `mode`, POST answers utilise Fast (200). Deep Think donne une URL de suivi (202). Les recommandations publiques viennent uniquement des pages du catalogue serveur. Aucun texte libre ne part sur le web.

In **Assistant**, Auto chooses a mode with a small model from the approved provider. Fast keeps internal retrieval. Deep Think plans, cross-checks sources and verifies citations in the background. Expand the Deep Think line to track or cancel research. [API guide](http://127.0.0.1:8417/docs/api?lang=en) examples accept `ANSWER_MODE=deep_think` and `RUN_ID`. Without `mode`, POST answers uses Fast (200). Deep Think returns a tracking URL (202). Public guidance comes exclusively from pages in the server catalog. Web requests contain no free text.

**0092** · Arrêtez les deux services d’écriture, sauvegardez base et fichiers ensemble, puis mettez à niveau API et worker ensemble. Avant utilisation, retour par `alembic downgrade 0091`. Après utilisation, restaurez la sauvegarde et les images compatibles. Le worker reçoit les mêmes paramètres de génération que l’API. `RESEARCH_LIMITS` borne les appels, les jetons, les secondes, les reprises et la concurrence. Voir [.env.example](.env.example). Les tests `tests/test_research.py` et `web/tests/assistant.spec.ts` font partie de `make check`.

**0092** · Stop both writers, back up database and files together, then upgrade the API and worker together. Use `alembic downgrade 0091` before first use. After use restore the paired backup and compatible images. The worker receives the same generation configuration as the API. `RESEARCH_LIMITS` limits calls, tokens, seconds, retries and concurrency. See [.env.example](.env.example). `make check` includes `tests/test_research.py` and `web/tests/assistant.spec.ts`.

Pour une décision, indiquez chaque sujet avec ses propres contraintes. Comparez les cinq premiers passages de `POST search` aux preuves nécessaires. Vérifiez ensuite les citations et la conclusion de `POST answers`. Une réponse Deep Think peut rester partielle même quand toutes les publications sont présentes. Les tests de classement et de décision dans `tests/test_search_plan.py` et `tests/test_research.py` font partie de `make check-core`.

For a decision, name each subject with its own constraints. Compare the first five passages from `POST search` with the evidence needed. Then check the citations and conclusion from `POST answers`. A Deep Think answer may remain partial even when all publications are present. `make check-core` runs the ranking and decision tests in `tests/test_search_plan.py` and `tests/test_research.py`.

#### Mesure isolée / Isolated measurement

`tests/test_research.py::test_compare_modes`, PostgreSQL 17 avec pgvector, modèles déterministes, un essai par cas avec restitution par l’API, sans attente de file ni délai artificiel. Couverture des documents attendus et nombre de citations correctes sur les citations produites. Le coût indicatif suppose quatre octets par jeton et des tarifs fictifs de 0,50 / 2 / 0,02 USD par million de jetons d’entrée, de sortie et d’embeddings. Le tiret indique qu’aucune preuve n’a été citée. Ces résultats ne prédisent ni la qualité ni le coût d’un fournisseur réel.

`tests/test_research.py::test_compare_modes`, PostgreSQL 17 with pgvector, deterministic models, one trial per case through API delivery, excluding queue wait and artificial delays. Coverage counts expected documents and citation accuracy counts correct citations among those returned. Estimates assume four bytes per token and fictitious rates of 0.50 / 2 / 0.02 USD per million input, output and embedding tokens. A dash means no citation. These results do not predict real provider quality or cost.

| Cas / Case | Mode | Couverture / Coverage | Citations | ms | USD |
| --- | --- | --- | --- | ---: | ---: |
| Direct | Fast | 1/1 | 1/1 | 30.8 | 0.000283 |
| Direct | Deep Think | 1/1 | 1/1 | 125.7 | 0.000858 |
| Comparaison / Comparison | Fast | 0/2 | — | 30.4 | 0.000346 |
| Comparaison / Comparison | Deep Think | 2/2 | 2/2 | 160.7 | 0.001216 |
| Sans preuve / No evidence | Fast | Abstention | — | 22.3 | <0.000001 |
| Sans preuve / No evidence | Deep Think | Abstention | — | 187.0 | 0.000860 |

`tests/test_reference_search.py` · Avant et après 0092 / Before and after 0092 · Recall@5 lexical 83.3 %, hybride / hybrid 100 %, 4 citations, 9 refus / denials, 4 abstentions.

Sur quatre cas supplémentaires en français et anglais dans `tests/test_search_plan.py`, deux recherches courtes et deux comparaisons demandent six passages. Avec les mêmes données et droits, le Recall@5 passe de 2/6 à 6/6 en recherche lexicale et hybride, avec les vecteurs de test et avec MiniLM local. Rejouez les tests PostgreSQL avec `make check-core`. La mesure porte sur les passages retrouvés avant génération. Pour vérifier les réponses, ouvrez aussi chaque citation et contrôlez que la conclusion tient compte des conditions.

Four additional English and French cases in `tests/test_search_plan.py` require six passages across two short lookups and two comparisons. With the same data and permissions, Recall@5 rises from 2/6 to 6/6 for lexical and hybrid search with fixture vectors and local MiniLM. Run the PostgreSQL tests with `make check-core`. This measures retrieved passages before generation. To check the answers, also open each citation and verify that the conclusion accounts for the conditions.

### Indexation et première réponse / Indexing and first answer

**0085.** Après une coupure, renvoyer la même question dans la même fenêtre. Avec `Idempotency-Key`, une réponse enregistrée reste récupérable sans nouvelle génération si ses sources restent lisibles. Le chat, la recherche et les questions témoins libèrent PostgreSQL pendant les appels aux modèles. Après un arrêt brutal, la réservation expire sous deux minutes. Vérifier `tests/test_answer_requests.py` et `web/tests/assistant.spec.ts`. À l’arrêt, sauvegarder base et fichiers ensemble avant `alembic upgrade head`. Après le premier reçu, restaurer cette paire et les images de 0084 pour revenir en arrière.

**0085.** After a connection loss, send the same question again in the same window. With `Idempotency-Key`, a saved answer can be recovered without a second generation while its sources remain accessible. Chat, search and saved checks release PostgreSQL during model calls. A reservation expires within two minutes after a crash. Check `tests/test_answer_requests.py` and `web/tests/assistant.spec.ts`. Stop services and back up the database and files together before `alembic upgrade head`. After the first receipt, restore that pair and the 0084 images to roll back.

- Pour exécuter les embeddings sur la machine, installer cURL et shasum, puis lancer `make local-model` (téléchargement vérifié du modèle multilingue et démarrage). Pour conserver ce montage aux prochains démarrages, utiliser la même commande ou exporter `COMPOSE_FILE=compose.yaml:compose.local-model.yaml`. Les fichiers du modèle restent dans `.local/minilm`. La commande vérifie dans l’API et le worker que MiniLM produit un vecteur de 384 dimensions. Si le montage est vide, utiliser un dossier partagé avec le moteur Docker.
- Autre option, fournir dans l’environnement privé EMBEDDING_ENDPOINT (HTTPS), EMBEDDING_MODELS (tableau JSON), EMBEDDING_KEY (secret dédié) et EMBEDDING_MODEL. L’opérateur peut choisir le modèle dans **Modèle d’embedding** avant la première publication. Un changement ultérieur exige la procédure de réindexation du manuel. La clé de génération ne sert jamais aux embeddings.
- Dans **Membres**, attribuer l’équipe et sa délégation de contribution. Dans **Documents → Importer**, confirmer l’audience et sélectionner un fichier de 8 Mio maximum. Attendre **Prêt**, choisir le même périmètre dans **Assistant**, poser une question et ouvrir [1]. L’accès est recalculé pour chaque lecture. Si l’état passe à **À vérifier**, relire le texte avant de valider la version.

- For local embeddings, install cURL and shasum, then run `make local-model` (verified multilingual model download and startup). Preserve the mount on later starts using the same command or export `COMPOSE_FILE=compose.yaml:compose.local-model.yaml`. Model files stay under `.local/minilm`. The command checks that MiniLM produces a 384-dimensional vector in both the API and worker. If the mount is empty, use a folder shared with the Docker engine.
- Alternatively set EMBEDDING_ENDPOINT (HTTPS), EMBEDDING_MODELS (JSON array), EMBEDDING_KEY (dedicated secret) and EMBEDDING_MODEL in the private environment. Operators can select a model under **Embedding model** before the first publication. Later changes require the manual’s reindexing procedure. The generation key is never used for embeddings.
- Under **Members**, assign the team and its contribution grant. In **Documents → Upload**, confirm the audience and choose a file up to 8 MiB. Wait for **Ready**, choose the matching scope in **Assistant**, ask a question and open [1]. Access is recalculated on every read. If the status changes to **In review**, check the text before approving the version.

### Intégrité des originaux / Original file integrity

Avec 0049, cochez **Aperçu seul** ou envoyez `preview_only: true` pour garder l’original privé sur le serveur. Les lecteurs vérifient les passages et citations. L’option s’applique aussi à tout un lot. Les remplacements et restaurations ne lèvent pas une restriction. L’aperçu ne masque pas les informations du texte extrait. Sauvegardez les deux volumes avant migration. Si une restriction existe, restaurez-les pour revenir à 0048.

With 0049, select **Preview only** or send `preview_only: true` to keep the original private on the server. Readers can verify passages and citations. This option also works for an entire batch. Replacement and restoration preserve restrictions. A preview cannot redact information in the extracted text. Back up both volumes before migrating. If restrictions exist, restore both to return to 0048.

Pour passer de 0004 à 0005, sauvegarder et vérifier la base et le volume de fichiers ensemble avant toute mise à jour. Arrêter les deux services d’écriture et conserver le volume monté pendant la migration. Celle-ci calcule la référence SHA-256 de chaque original existant à la date de migration. Tout original manquant ou de taille incorrecte bloque la mise à jour. Suivre la procédure de migration et de retour arrière du manuel opérateur. Les clients V1 peuvent omettre `sha256`. Le navigateur l’envoie pour contrôler le transfert.

Before upgrading from 0004 to 0005, back up and verify the database and private file volume together. Stop both writers and keep the volume mounted during migration. The migration establishes a SHA-256 baseline for each existing original at migration time. Missing or incorrectly sized originals block the upgrade. Follow the operator manual for migration and rollback. V1 clients may omit `sha256`. The browser sends it to verify the transfer.

### Droits lors d’un déplacement · Access during a move

`make check` exécute `tests/test_access_snapshot.py` sur deux connexions PostgreSQL. Un membre retiré pendant le déplacement de son équipe ne reçoit aucun accès à la nouvelle branche. Une session révoquée ou passée dans une autre organisation échoue à la lecture suivante. Les contrôles portent aussi sur la présence de la clé d’embeddings et le verrou du profil partagé. Aucun changement de schéma.

`make check` runs `tests/test_access_snapshot.py` with two PostgreSQL connections. Someone removed as their team moves never gains access to the new branch. A revoked session or a switch to another organization prevents the next read. Checks also cover embedding key presence and the shared profile lock. No schema change.

Avec `tests/test_subtree_snapshot.py`, déplacer un sous-dossier pendant la recherche. Vérifier les passages, le contenu remis au modèle et les citations. Un choix de fichiers qui devient invalide entraîne un refus complet.

Use `tests/test_subtree_snapshot.py` to move a subfolder during retrieval. Check the passages, model input and citations. A file selection that becomes invalid is rejected in full.

### Sélection de documents / Document selection

Avec `folder_id`, envoyez `recursive=true` pour inclure les descendants. `include_subfolders` reste accepté et figure dans les réponses. Omettez les deux pour limiter la recherche au dossier seul. Deux valeurs contradictoires donnent 422. Un document hors du dossier autorisé invalide toute la sélection (404). Voir `tests/test_recursive_filter.py`.

With `folder_id`, send `recursive=true` to include descendants. `include_subfolders` remains accepted and is the response field. Omit both flags to search only that folder. Conflicting values return 422. A document outside the authorized folder invalidates the entire selection (404). See `tests/test_recursive_filter.py`.

Dans Assistant, choisissez un périmètre, puis Documents pour restreindre la recherche à 1 à 50 publications accessibles. L’API accepte `document_ids` sur les listes, la recherche et les questions. Toute sélection partiellement inaccessible est refusée en bloc. La migration 0006 préserve les anciens fils. Une fois des conversations restreintes enregistrées, le retour arrière impose une restauration. Consultez le manuel opérateur avant mise à jour.

In Assistant, choose a scope, then Documents to restrict retrieval to 1–50 accessible publications. The API supports `document_ids` for listings, search and questions. A partly inaccessible selection is rejected in full. Migration 0006 preserves existing threads. Once restricted conversations exist, rollback requires restoring a backup. Read the operator manual before upgrading.

### Suivre un traitement / Track a job

Sur un 202, l’exemple cURL enregistre les en-têtes dans `$OUT.headers`. Utilisez un répertoire privé. Après `Retry-After` (2 secondes), lisez `Location` en GET sur la même origine avec votre session. Arrêtez après cinq minutes ou dès le résultat. Un 404 interrompt le suivi. Supprimez les fichiers temporaires après usage. [Exemple sur ordinateur](web/public/guide/job-tracking-fr-desktop.png) et [sur mobile](web/public/guide/job-tracking-fr-mobile.png).

For a 202, the cURL example saves headers in `$OUT.headers`. Use a private directory. After `Retry-After` (2 seconds), GET `Location` on the same origin with your session. Stop after five minutes or as soon as the result is available. A 404 ends tracking. Remove temporary files after use. [Desktop example](web/public/guide/job-tracking-en-desktop.png) and [mobile example](web/public/guide/job-tracking-en-mobile.png).

### Versions et restauration / Versions and restoration

**Travaux simultanés.** Lancer `pytest -q tests/test_worker_capacity.py` sur la pile de test avant le démarrage du worker. Deux lectures PDF attendent pendant qu’un fichier TXT devient consultable dans le chat. Le service réserve une place aux textes de 8 Kio au plus et répartit deux autres places entre organisations. Avant remplacement, arrêter tous les anciens workers. Contrôler ensuite les exercices OCR de `make check`.

**Concurrent jobs.** Run `pytest -q tests/test_worker_capacity.py` on the test stack before starting the worker. Two PDF reads wait while a TXT file becomes available in chat. The service reserves one slot for texts up to 8 KiB and shares two other slots across organizations. Stop all previous workers before switching versions. Then check the OCR exercises in `make check`.

**0091.** Essayez `VDD_IO`, `INC-0427` et `PDK_3.4` avec `tests/test_symbol_references.py`. Le classement tient compte du symbole entier, y compris dans les titres et les sections déjà publiés. Avant mise à niveau, arrêtez l’API et les workers, sauvegardez ensemble base et fichiers et vérifiez l’espace libre pour réécrire les tables des documents et des passages. Sur PostgreSQL 17, lancez `alembic upgrade head`. Pour revenir à 0090, utilisez `alembic downgrade 0090` à l’arrêt et les images correspondantes. Vérifiez la santé et les rangs après chaque passage.

**0091.** Try `VDD_IO`, `INC-0427` and `PDK_3.4` in `tests/test_symbol_references.py`. Ranking uses whole symbols, including previously published titles and sections. Stop the API and workers before upgrading, back up database and files together, and check free space for rewriting both document and passage tables. Run `alembic upgrade head` on PostgreSQL 17. To roll back, run `alembic downgrade 0090` while stopped and use the matching images. Verify health and ranks after each change.

**0090.** Dans **Centre d’import → Rapport**, ouvrez **Limites appliquées** sous un fichier. Comparez les valeurs de réception et de soumission avant de modifier un quota. Un changement de plafond ne réécrit pas le rapport. Vérifiez avec `tests/test_import_reports.py`. À l’arrêt, sauvegardez ensemble base et fichiers puis appliquez `alembic upgrade head`. Après le premier enregistrement de limites, restaurez cette paire et les images 0089 pour revenir en arrière.

**0090.** In **Import center → Report**, open **Applied limits** under a file. Compare intake and submission values before changing a limit. A new setting leaves the report intact. Verify with `tests/test_import_reports.py`. With services stopped, back up the database and files together, then run `alembic upgrade head`. Once limits have been recorded, restore that pair and the 0089 images to roll back.

**0089.** Dans **Diagnostic**, comparez **Réception** et **Publication** sur une nouvelle version prête. Les éditions antérieures conservent leurs données sans date inventée. Arrêtez les écritures et les workers, sauvegardez ensemble la base et les originaux, puis appliquez `alembic upgrade head`. Redémarrez les images correspondantes et vérifiez la santé. Test isolé avec `tests/test_publication_record.py`. Retour par `alembic downgrade 0088` et les images 0088 tant que la table est vide. Sinon, restaurez la sauvegarde appariée avec les anciennes images.

**0089.** In **Diagnostics**, compare **Received** and **Published** on a new ready version. Older versions retain their data without a fabricated date. Stop writes and workers, back up the database and originals together, then run `alembic upgrade head`. Restart the matching images and verify health. Test in isolation with `tests/test_publication_record.py`. Use `alembic downgrade 0088` and the 0088 images while the table is empty. Otherwise restore the paired backup with the previous images.

**0088.** Dans **Suivi de l’indexation → Mesures par format**, vérifiez les échecs de la sélection puis ouvrez **Dernier essai** dans le diagnostic d’une version. `tests/test_ingestion_metrics.py` vérifie les mesures et la confidentialité. Arrêtez les écritures et le worker, sauvegardez ensemble base et originaux puis appliquez `alembic upgrade head`. Redémarrez les images correspondantes. Pour revenir à 0087, arrêtez les services, exécutez `alembic downgrade 0087` et restaurez les images précédentes. Les nouveaux compteurs seront perdus.

**0088.** In **Indexing activity → Metrics by format**, check failures in the selection and open **Latest run** in version diagnostics. `tests/test_ingestion_metrics.py` verifies measurements and confidentiality. Stop writes and the worker, back up the database and originals together, then run `alembic upgrade head`. Restart the matching images. For rollback, stop services, run `alembic downgrade 0087` and restore the previous images. New counters will be lost.

**0087.** Dans **Révisions**, après une coupure, répétez **Enregistrer**, **Faire expirer** ou **Renouveler** dans la fenêtre ouverte. L’API accepte `Idempotency-Key` avec le même corps. Vérifiez les échéances et une seule version supplémentaire en cas de réindexation. Après sauvegarde appariée et arrêt des écritures, appliquer `alembic upgrade head`. Retour par `alembic downgrade 0086` avant tout reçu de calendrier ou de retrait, puis par restauration de la sauvegarde avec les images précédentes.

**0087.** In **Reviews**, retry **Save**, **Expire now** or **Renew** in the open dialog after a connection loss. The API accepts `Idempotency-Key` with the same body. Check the deadlines and a single additional version when reindexing. After a paired backup and stopping writes, apply `alembic upgrade head`. Roll back with `alembic downgrade 0086` before any schedule or withdrawal receipt, then by restoring the backup with the previous images.

**0082.** Si une correction, une décision de relecture ou une confirmation de révision reste sans réponse, recommencez dans la même fenêtre sans changement. Pour l’API, conservez la même `Idempotency-Key` par décision. Après le premier reçu de revue, le retour à 0081 exige les images et volumes de sa sauvegarde.

**0082.** If a correction, review decision or review confirmation receives no response, retry in the same dialog without making changes. With the API, reuse the same `Idempotency-Key` for one decision. After the first review receipt, returning to 0081 requires the matching images and backup volumes.

**0080.** En cas de coupure pendant **Importer** ou **Remplacer le fichier**, gardez la fenêtre et les fichiers sélectionnés. Choisissez **Renvoyer**. Après fermeture, vérifiez l’historique avant de recommencer. Avec l’API, conservez la même `Idempotency-Key` pour retrouver le diagnostic du premier envoi dans `Location`. Pour revenir en arrière après le premier reçu, restaurez ensemble la base, les fichiers et les images de 0079.

**0080.** If the connection drops during **Upload** or **Replace file**, keep the dialog and file selection open. Choose **Retry uploads**. If you closed the dialog, check history before starting over. With the API, reuse the same `Idempotency-Key` to recover the original diagnostic in `Location`. To roll back after the first receipt, restore database, files and images from 0079 together.

Avec 0048, ouvrez **Documents → Versions → Ajouter une note** pour consigner le motif d’un changement de fichier ou d’article. La note est réservée aux contributeurs de l’audience. Un transfert d’audience annonce le nombre de notes qui seront supprimées. `make check` couvre les conflits, les transferts et les refus via `tests/test_version_notes.py` et `web/tests/version-notes.spec.ts`. Sauvegardez la base et les fichiers avant migration. Si une révision de note existe, restaurez ces volumes ensemble pour revenir à 0047.

With 0048, use **Documents → Versions → Add note** to explain a file or article change. Only contributors in the audience can read the note. An audience transfer shows how many notes will be deleted. `make check` covers conflicts, transfers and denials in `tests/test_version_notes.py` and `web/tests/version-notes.spec.ts`. Back up database and files before migrating. If a note revision exists, restore both volumes together to return to 0047.

Dans Documents, ouvrez Actions sur un fichier possédant deux versions prêtes. Un contributeur peut comparer leurs passages, puis restaurer l’original choisi dans une nouvelle version. L’indexation réutilise les vecteurs compatibles des passages identiques. Sauvegardez la base et les originaux avant la migration 0007. Après une restauration, un retour à 0006 nécessite de restaurer la sauvegarde.

In Documents, open Actions for a file with two ready versions. A contributor can compare their passages and restore a selected original as a new version. Indexing reuses compatible vectors for identical passages. Back up the database and originals before migration 0007. Once a document has been restored, returning to 0006 requires a backup restore.

### Bibliothèque / Library

**0086.** Dans **Documents → Archivés**, choisir un dossier ou sélectionner les documents, puis **Vérifier la suppression**. Contrôler les deux nombres avant de confirmer l’effacement définitif. Une reprise dans la même fenêtre retrouve la décision après une coupure. Tester exclusivement sur des archives fictives avec `tests/test_archive_actions.py` et `web/tests/library.spec.ts`. À l’arrêt, sauvegarder la base et les fichiers ensemble avant `alembic upgrade head`. Après la première décision enregistrée, un retour exige la paire de sauvegarde et les images de 0085.

**0086.** In **Documents → Archived**, open a folder or select documents, then choose **Review deletion**. Verify both counts before confirming permanent removal. Retrying in the same dialog recovers a lost response. Test only with synthetic archives using `tests/test_archive_actions.py` and `web/tests/library.spec.ts`. Stop services and back up the database and files together before `alembic upgrade head`. After the first recorded decision, rollback requires the paired backup and 0085 images.

**0081.** Après une coupure pendant la création d’un dossier, l’enregistrement d’une question témoin ou sa relance, réessayez dans la même fenêtre sans changer la saisie. Dans l’API, conservez la même `Idempotency-Key`. Une nouvelle clé démarre une nouvelle opération. Après le premier reçu, un retour à 0080 demande la restauration de la base, des fichiers et des images de la même sauvegarde.

**0081.** If the connection drops while creating a folder, saving a test question or rerunning a check, retry in the same dialog without changing the input. In the API, keep the same `Idempotency-Key`. A new key starts a new operation. After the first receipt, returning to 0080 requires restoring database, files and images from the same backup.

Dans Documents, utilisez **Titre ou contenu** et **Filtres**. Le texte vient uniquement de la version publiée. Les vues **À vérifier** et **À revoir** distinguent une intervention sur l’extraction d’une échéance de révision. Ouvrez **Accès** pour comprendre les droits et, si vous contribuez, déclarer la langue. Après sauvegarde, installez la révision 0021. Le retour à 0020 refuse de perdre une déclaration. Vérifiez le [parcours](http://127.0.0.1:8417/aide?lang=fr#catalogue-filters) et la [référence](http://127.0.0.1:8417/docs/api?lang=fr#list_facets) sur l’instance isolée avec `make check`.

In Documents, use **Title or content** and **Filters**. Text comes exclusively from the published version. **Needs attention** identifies extraction issues and **Due for review** lists review deadlines. Select **Access** to check your rights and, as a contributor, declare the language. Back up before applying revision 0021. Downgrading to 0020 refuses to discard language declarations. Verify the [workflow](http://127.0.0.1:8417/aide?lang=en#catalogue-filters) and [reference](http://127.0.0.1:8417/docs/api?lang=en#list_facets) on the isolated instance with `make check`.

La révision 0020 rattache les documents à une racine par audience. Dans Global, choisissez **Publications communes uniquement** puis **Interroger ce dossier** pour limiter une conversation à l’organisation entière. Pour publier sans dossier dans Global ou une branche, choisissez explicitement une audience. Vérifiez le chemin avant de valider. Avant migration, arrêtez les écritures et le worker, sauvegardez les fichiers et la base ensemble puis lancez `alembic upgrade head`. Redémarrez les deux services à la même version. Le retour à 0019 est bloqué si un fil ou une question témoin utilise une racine. Dans ce cas, restaurez les deux volumes sauvegardés avec le code précédent.

Revision 0020 attaches documents to a root per audience. In Global, choose **Organization-wide publications only** then **Ask about this folder** to restrict a conversation to publications for the whole organization. When publishing without a folder in Global or a branch, select an audience explicitly. Check its path before confirming. Before migration, stop writes and the worker, back up files and database together and run `alembic upgrade head`. Restart both services on the same release. Downgrading to 0019 is blocked if a thread or test question uses a root. In that case restore the matched volumes and previous code.

**0079.** Vérifiez les liens sortants dans **Changer d’audience → Vérifier les accès**. Un lien ne transmet aucun droit. À l’arrêt, sauvegardez base et fichiers et montez le volume privé pendant la migration. Celle-ci recompte les liens des articles publiés ou archivés à partir des originaux vérifiés et les références DITA du lot. En cas d’échec, contrôlez le volume et son intégrité. Retour par `alembic downgrade 0078` et images précédentes. Les simulations ouvertes doivent être renouvelées. Vérifiez avec `tests/test_transfer_links.py` et `tests/test_dita_links.py`.

**0079.** Check outgoing links in **Change audience → Review access**. A link grants no access. Stop services, back up database and files together and mount the private volume for migration. It recounts links in published or archived articles from verified originals and DITA batch references. On failure check the volume and its integrity. Roll back with `alembic downgrade 0078` and previous images. Renew open previews. Check with `tests/test_transfer_links.py` and `tests/test_dita_links.py`.

**0078.** Choisissez **Déplacer** pour conserver les lecteurs ou **Changer d’audience** pour préparer un transfert. La simulation est personnelle, à usage unique et valable dix minutes. Après une coupure, réessayez dans le même dialogue. En API, répétez le corps et la même clé `Idempotency-Key`. Sauvegardez la base et les fichiers à l’arrêt avant la migration. Après une première confirmation enregistrée, le retour à 0077 nécessite la restauration de cette sauvegarde. Testez avec `tests/test_move_confirmation.py` et `web/tests/library.spec.ts`.

**0078.** Use **Move** to keep the current audience or **Change audience** to prepare a transfer. Each preview is personal, single-use and valid for ten minutes. Retry in the same dialog after an interruption. API clients should repeat the same body and `Idempotency-Key`. Stop services and back up the database and files together before upgrading. After the first recorded confirmation, restore this backup to return to 0077. Check with `tests/test_move_confirmation.py` and `web/tests/library.spec.ts`.

Dans Documents, créez un dossier dans une audience où vous contribuez. Vérifiez les accès avant tout déplacement. Les dossiers, sous-dossiers et étiquettes restreignent les listes. Dans Assistant, choisissez Documents pour interroger un dossier ou des fichiers précis. Une archive quitte immédiatement la recherche et les liens directs. Sauvegardez la base et les fichiers avant la migration 0008. Le retour après utilisation de la bibliothèque exige une restauration. Les scénarios `tests/test_folders.py` et `web/tests/library.spec.ts` font partie de `make check`.

In Documents, create a folder for an audience you contribute to. Review access before moving anything. Folders, subfolders and tags narrow listings. In Assistant, choose Documents to ask about a folder or specific files. Archived content immediately becomes unavailable through retrieval and direct links. Back up the database and files before migration 0008. Rolling back after using the library requires a restore. Both `tests/test_folders.py` and `web/tests/library.spec.ts` run under `make check`.

### HTTPS privé / Private HTTPS

Sur une machine Tailscale connectée, vérifier que le port est libre. Renseigner `PUBLIC_ORIGIN=https://machine.example.ts.net:8417` avec le véritable nom du nœud dans `.env` puis exécuter les commandes suivantes. Le serveur interne reste sur la boucle locale. Ouvrir l’URL HTTPS pour les cookies sécurisés.

On a connected Tailscale machine, verify the port is available. Set `PUBLIC_ORIGIN=https://machine.example.ts.net:8417` with the actual node name in `.env` and run the commands below. The internal listener stays on loopback. Use the HTTPS URL for secure cookies.

```sh
tailscale serve status
make up
tailscale serve --bg --https=8417 http://127.0.0.1:8417
```

## Vérification / Verification

Python 3.12 (uv), Node 24+, Docker, Chromium, cURL 7.82+, jq, tar, shasum. Sur Linux installer aussi les bibliothèques Chromium avec `cd web && npx playwright install-deps chromium` après installation. On Linux also install Chromium libraries with the same command after setup.

```sh
make install
make check
```

**Débit des fournisseurs.** Les appels distants se comptent par organisation dans des fenêtres de 60 secondes à partir du premier appel accepté. Une génération consomme une unité sur 60. Pour les embeddings, chaque requête consomme une unité, même si elle porte sur plusieurs entrées. Les plafonds sont de 120 pour le chat et la recherche, 60 pour les TXT et MD de 8 192 octets au plus hors articles, 180 pour les autres traitements dont les questions témoins et les changements d’index, 240 pour la commande hors ligne. Les clés dédiées sont soumises à ces plafonds. Le service d’embedding partagé impose aussi, dans cet ordre, 600, 300, 900 et 600 appels par fenêtre sur l’ensemble des organisations. MiniLM local ne débite rien. Vérifier les quotas contractuels et les pointes aux changements de fenêtre avant activation. Vérifier la concurrence et les reprises avec `tests/test_provider_budgets.py` sur la pile de test de `make check`.

**Provider throughput.** Remote limits apply per organization in 60 second windows starting with the first accepted request. Generation allows 60 requests. Each embedding request counts once, even with multiple inputs. Limits are 120 for chat and search, 60 for TXT and MD up to 8,192 bytes excluding articles, 180 for other jobs including saved checks and index changes, and 240 for the offline command. Dedicated keys also follow these limits. For shared platform embeddings, additional ceilings across all organizations are 600, 300, 900 and 600 requests respectively per window. Local MiniLM does not use this allowance. Check contractual limits and bursts at window boundaries before enabling a provider. Run `tests/test_provider_budgets.py` in the `make check` test stack to verify concurrency and retries.

**Reconstruction de l’index de plateforme.** Avant l’opération, vider les files, bloquer les écritures, sauvegarder les volumes ensemble et arrêter API et workers. Garder les anciennes et nouvelles configurations. La commande de maintenance prépare les vecteurs hors transaction dans deux fichiers temporaires anonymes, 4 Gio cumulés au maximum, sans texte source. Un changement concurrent, un échec fournisseur ou un stockage insuffisant annule la bascule. Vérifier `tests/test_offline_index.py` sur la pile de test. Contrôler le modèle actif avant redémarrage et rejouer les questions témoins. Aucun changement de schéma.

**Platform index rebuild.** First drain the queues, block writes, back up both volumes together and stop the API and workers. Retain the old and new configurations. The maintenance command prepares vectors outside a transaction in two anonymous temporary files with a combined 4 GiB ceiling and no source text. Concurrent changes, provider errors or insufficient storage cancel the cutover. Run `tests/test_offline_index.py` on the test stack. Check the active model before restarting and rerun saved checks. No schema change.

Pour vérifier la reprise après une reconstruction globale, utilisez exclusivement la base jetable de `scripts/test.sh`. Laissez le worker arrêté. À l’étape `pytest -q`, le cas court suivant reproduit un contrôle antérieur devenu inaccessible, une reconstruction et deux recherches après renommage. Le test exige qu’aucun contrôle relancé ne reste en attente avant la recherche suivante.

Use only the disposable database from `scripts/test.sh` to check recovery after rebuilding the global index. Leave the worker stopped. At the `pytest -q` step, the following subset covers a prior inaccessible check, a rebuild and two searches after renaming. The test requires all requeued checks to finish before the next search.

```sh
pytest -q tests/test_maintenance.py::test_deadline_before_ranking_totals_and_exact_selection \
  tests/test_knowledge.py::test_reindex_is_atomic \
  tests/test_relevance.py::test_title_renaming_invalidates_checks_and_active_generation
```

`make lint` vérifie le contrat OpenAPI, les types et la référence générés par `make contract`. `make audit` contrôle les dépendances et l’historique Git. `make test` utilise ses propres volumes temporaires et les ports locaux 55483 et 18417. Il teste les migrations, les droits, les commandes cURL, [le parcours Python](examples/administration.py), les guides et les écrans. Régénérer les captures des procédures avec `CAPTURE=1 make test` et celles de la page d’aide avec `CAPTURE_GUIDES=1 make test`. Le test de succès d’inférence intercepte le transport HTTP dans pytest. La CI n’a besoin d’aucune clé réelle. `tests/test_api_policy.py` vérifie les quatre opérations publiques et les lectures réservées au responsable. `scripts/check_examples.py` rejoue chaque requête privée sans session, après révocation et, selon l’opération, sans jeton CSRF ou depuis une autre organisation.

`make lint` checks OpenAPI, types and the reference generated by `make contract`. `make audit` checks dependencies and Git history. `make test` uses temporary isolated volumes and loopback ports 55483 and 18417. It tests migrations, access rules, cURL commands, [the Python walkthrough](examples/administration.py), guides and screens. Rebuild procedure screenshots with `CAPTURE=1 make test` and help page screenshots with `CAPTURE_GUIDES=1 make test`. Successful inference probes use a mocked HTTP transport in pytest. CI needs no real key. `tests/test_api_policy.py` checks the four public operations and owner-only reads. `scripts/check_examples.py` replays each private request without a session, after revocation and, where applicable, without a CSRF token or from another organization.

**Reprise sur données fictives.** Après `make install`, exécuter `make check-incidents` seul sur les ports locaux 55484 et 18521. La commande vérifie l’attente, les baux, les pannes de synchronisation disque, de langue et de fournisseur, la réindexation et le retour de migration. Elle redémarre uniquement son worker jetable. Pour inclure la restauration complète sur volumes vierges, lancer `make check`.

**Recovery on fictional data.** After `make install`, run `make check-incidents` separately on local ports 55484 and 18521. It checks queue delays, leases, storage sync failures, missing language data, provider failures, reindexing and migration rollback. It only restarts its disposable worker. Run `make check` to include a full restore onto fresh volumes.

**Langues OCR.** `make check-examples` teste aussi la panne d’une langue sur un moteur bilingue. Le test utilise un répertoire temporaire, refuse la lecture incomplète puis retrouve la zone indiquant 15 minutes avec les deux langues. En cas de `ocr_missing`, vérifier les deux images et les données de langue avant de choisir **Réessayer**.

**OCR languages.** `make check-examples` also tests a missing language on a bilingual engine. The test uses a temporary directory, rejects the incomplete reading and recovers the region containing 15 minutes with both languages. For `ocr_missing`, check both images and language data before choosing **Retry**.

`make measure-ocr` mesure séparément un PDF de 96 pages tournées sur la pile jetable. Le script vérifie le projet et limite son seul worker à 0,15 cœur après publication de la première version. Il conserve l’horloge et le bail de trois minutes. Sur un Mac M5 Pro, Docker arm64 avec 4 processeurs virtuels et 8 308 359 168 octets de mémoire, Tesseract réel et embeddings de test, la seconde version a pris 751,63 s en 31 prises en charge (0,128 page/s). Médiane par page de 7 242,5 ms et p95 de 11 899 ms. Le document court a abouti en 22,02 s pendant le traitement. Les compteurs cgroup v2 du worker depuis son démarrage indiquaient 173 363 200 octets au pic et 114,54 s CPU. Les 96 passages distincts contenaient « 15 minutes ». L’ancienne publication est restée disponible jusqu’à la bascule et aucune charge utile de reprise ne subsistait ensuite. Ce test sous contrainte vérifie la continuité, sans prédire le débit d’un serveur.

Avec le traitement réservé aux petits textes, une nouvelle exécution sur le même Mac et le même PDF donne 3,55 s pour le document court. Les 96 pages terminent en 400,22 s sur 18 prises (0,240 page/s). Médiane par page de 3 914,5 ms et p95 de 5 295 ms. Le pic du worker atteint 186 818 560 octets, pour 61,13 s CPU. Les 96 repères et valeurs sont vérifiés après bascule. Ces deux observations isolées ne permettent pas d’attribuer tous les écarts à la répartition des travaux. La charge du Mac et les lecteurs ont aussi évolué.

`make measure-ocr` separately measures a 96-page rotated PDF on the disposable stack. The script verifies the project and limits only its worker to 0.15 CPU after publishing the first version. It keeps the actual clock and three-minute lease. On a Mac M5 Pro, arm64 Docker with 4 vCPUs and 8,308,359,168 bytes of memory, real Tesseract and test embeddings, version two took 751.63 s over 31 dispatches (0.128 pages/s). The median per page was 7,242.5 ms and p95 was 11,899 ms. The short document finished in 22.02 s during processing. Worker cgroup v2 counters since startup showed a peak of 173,363,200 bytes and 114.54 CPU seconds. All 96 distinct passages contained “15 minutes”. The earlier publication remained available until the switch and no recovery payload remained afterwards. This constrained test verifies continuity without predicting production throughput.

With a reserved slot for short texts, a new run on the same Mac and PDF took 3.55 s for the short document. The 96 pages finished in 400.22 s over 18 dispatches (0.240 pages/s). The median per page was 3,914.5 ms and p95 was 5,295 ms. The worker peaked at 186,818,560 bytes and consumed 61.13 CPU seconds. All 96 locations and values were verified after cutover. These two observations cannot attribute all the differences to scheduling. Mac load and reader code also changed.

Les quatre projets Playwright utilisent au plus deux processus de test, un seul lors des captures. Les données de chaque parcours sont isolées. `make check` lance aussi trois essais pendant la reconnaissance réelle de PDF synthétiques de quatorze pages. Le script `tests/ocr_drill.py` observe la présence de Tesseract dans le worker jetable, puis vérifie la suppression, la concurrence avec une réindexation et la révocation des droits. Lancer uniquement depuis la pile de tests de `scripts/test.sh`.

The four Playwright projects use up to two test processes and just one for captures. Each flow has isolated data. `make check` also runs three tests during actual recognition of synthetic fourteen-page PDFs. The `tests/ocr_drill.py` script observes Tesseract running on the disposable worker and checks deletion, a competing reindex request and access revocation. Run it only within the test stack started by `scripts/test.sh`.

GitHub Actions utilise quatre machines jetables. Sur les ports 55483 et 18417, exécutez successivement `make check-core` (tests Python généraux et mobile anglais), `make check-formats` (lecteurs de documents et ordinateur anglais) et `make check-examples` (cURL, refus, client V1, OCR, incidents et mobile français). Les deux premières commandes rejouent les migrations depuis la V1. `make check-browsers` couvre l’ordinateur français sur 55484 et 18521, en dehors des mesures OCR et imports. Chaque pile restaure ses deux volumes. `make lint audit` recense tous les tests Python et compare les quatre groupes Playwright à l’inventaire complet. La CI compare les identifiants des tests Python réussis à ceux du recensement. Tout nouveau module rejoint `core` par défaut. `make check` exécute toujours la suite entière sur une seule pile.

GitHub Actions uses four disposable runners. On ports 55483 and 18417, run `make check-core` (general Python tests and English mobile), `make check-formats` (document readers and English desktop) and `make check-examples` (cURL, denials, V1 client, OCR, incident drills and French mobile) in sequence. Both of the first two commands run migrations from V1. `make check-browsers` covers French desktop on 55484 and 18521, separately from OCR and import benchmarks. Each stack restores both volumes. `make lint audit` inventories all Python tests and compares the four Playwright groups with the full collection. CI compares the IDs of passing Python cases against that inventory. New modules default to `core`. `make check` still runs the entire suite on one stack.

Après `make install`, exécutez `make example-transfer` avec Docker Compose. La commande isole une base et une application sur les ports locaux 55484 et 18521. Elle lance [le script de transfert](examples/transfer.py) sur des données fictives, puis retire sa pile. Ne la lancez pas en parallèle d’un autre contrôle utilisant ces ports. Attendez la reprise de la partie 2, les rapports avant et après relecture, la zone corrigée et la cellule D12 ainsi que les refus hors équipe. Consultez le [parcours Python](http://127.0.0.1:8417/docs/api?lang=fr#guide-transfer-python) et les [contrôles](docs/validation/acceptance-fr.md). `make check-examples` et `make check` incluent ce parcours.

After `make install`, run `make example-transfer` with Docker Compose. The command isolates a database and an app on local ports 55484 and 18521. It runs the [transfer script](examples/transfer.py) on sample data and removes its stack afterwards. Run it separately from other checks using these ports. Expect part 2 to resume, reports before and after review, the corrected region, cell D12 and denials outside the team. See the [Python walkthrough](http://127.0.0.1:8417/docs/api?lang=en#guide-transfer-python) and [checks](docs/validation/acceptance-en.md). Both `make check-examples` and `make check` include this workflow.

Lancez ensuite `make example-article` pour exécuter [le scénario de publication](examples/article.py) sur une nouvelle pile isolée avec les mêmes ports. Vérifiez le conflit entre deux saisies, la conservation des deux paragraphes, les valeurs de 15 et 5 minutes avec [Comparer à la publication](http://127.0.0.1:8417/aide?lang=fr#article-publication), la comparaison des versions publiées et le refus immédiat du lecteur retiré de l’équipe. Le [guide Python](http://127.0.0.1:8417/docs/api?lang=fr#guide-article-python) décrit les étapes couvertes par `make check` et `make check-examples`.

Then run `make example-article` to execute the [publication scenario](examples/article.py) on a fresh isolated stack using the same ports. Check the concurrent edit conflict, retention of both paragraphs, the change from 15 to 5 minutes with [Compare with publication](http://127.0.0.1:8417/aide?lang=en#article-publication), the comparison of published versions and immediate denial for the reader removed from the team. The [Python guide](http://127.0.0.1:8417/docs/api?lang=en#guide-article-python) describes the steps covered by `make check` and `make check-examples`.

Dans [Bibliothèque et ingestion](http://127.0.0.1:8417/aide?lang=fr#library-ingestion), choisissez un des neuf parcours. Pour contrôler un doublon, ouvrez **Importer un répertoire** puis [Vérifier la simulation et confirmer une seule fois](http://127.0.0.1:8417/aide?lang=fr#library-import/import-preview). L’adresse conserve l’étape et le parcours. La recherche et les anciens liens de procédure restent utilisables. Contrôlez les deux langues avec `CAPTURE_GUIDES=1 make test`.

In [Library and ingestion](http://127.0.0.1:8417/aide?lang=en#library-ingestion), choose one of the nine chapters. To check a duplicate, open **Import a directory**, then [Check a preview and confirm once](http://127.0.0.1:8417/aide?lang=en#library-import/import-preview). The address retains both chapter and step. Search and existing procedure links still work. Check both languages with `CAPTURE_GUIDES=1 make test`.

Dans [Interface et API](http://127.0.0.1:8417/docs/api?lang=fr#guide-interface), recherchez **Envoyer la question**, puis ouvrez `ask`. Vérifiez l’identifiant OpenAPI, le rôle et la condition de reprise. Le filtre **API uniquement** isole les opérations sans commande dans l’application. Les appels automatiques incluent les images lues par le navigateur.

In [Interface and API](http://127.0.0.1:8417/docs/api?lang=en#guide-interface), search for **Send question** and open `ask`. Check the OpenAPI identifier, role and retry condition. **API only** filters to operations without a corresponding application control. Automatic calls include images loaded by the browser.

Le [guide API](http://127.0.0.1:8417/docs/api?lang=fr#setup) relie les opérations à des rubriques pratiques. Recherchez `document_ids /answers` pour voir la différence entre le chemin de la requête, les paramètres d’URL et le corps JSON. Une modification de route exige de régénérer la référence avec `make contract`, de relier l’opération à son guide et de contrôler les exemples avec `make check`.

The [API guide](http://127.0.0.1:8417/docs/api?lang=en#setup) links operations to practical guides. Search for `document_ids /answers` to distinguish the request path, URL parameters and JSON body. When changing a route, regenerate the reference with `make contract`, link the operation to its guide and verify the examples with `make check`.

### Recette de restauration / Recovery drill

Après les parcours navigateur, `make test` arrête les écritures, sauvegarde PostgreSQL et les fichiers privés, puis démarre un second projet Docker avec deux volumes neufs. La copie invalide les sessions et invitations avant son ouverture. Les contrôles comparent les empreintes des fichiers, les versions et les totaux en base. Camille doit retrouver sa réponse privée et télécharger le fichier cité. Léa reste exclue de Réseau et conserve les publications communes et celles de Ventes. Un échec arrête la recette. Les volumes des deux projets de test sont temporaires.

After the browser flows, `make test` stops writes, backs up PostgreSQL and the private files, then starts a second Docker project with two new volumes. Restored sessions and invitations are invalidated before startup. Checks compare file digests, versions and database counts. Camille must recover her private answer and download the cited file. Léa remains excluded from Réseau and keeps access to common and Ventes publications. A failure stops the drill. Both test projects use disposable volumes.

## Choix techniques / Technical choices

FastAPI et Pydantic valident le contrat. SQLAlchemy, psycopg et Alembic assurent transactions et migrations PostgreSQL avec pgvector. Argon2id protège les mots de passe, cryptography chiffre les clés, email-validator valide les adresses et HTTPX borne les appels. MarkdownIt rend le manuel côté serveur. React et Vite utilisent openapi-fetch avec les types générés. Inter et Lucide sont servis localement.

FastAPI and Pydantic validate the contract. SQLAlchemy, psycopg and Alembic handle PostgreSQL transactions and migrations with pgvector. Argon2id protects passwords, cryptography encrypts keys, email-validator checks addresses and HTTPX bounds calls. MarkdownIt renders the manual server-side. React and Vite use openapi-fetch with generated types. Inter and Lucide are served locally.

pypdf lit les pages, defusedxml traite les documents XML et les conteneurs bureautiques sans DTD, ONNX Runtime et tokenizers exécutent MiniLM localement. Les modèles déterministes de tests/fixtures.py sont montés uniquement dans Compose de test. La recherche combine le plein texte et la distance cosinus par fusion de rangs. Le corpus de tests compare Recall@5 au plein texte seul.

pypdf reads pages, defusedxml handles XML and Office parts without DTDs, ONNX Runtime and tokenizers run MiniLM locally. Deterministic models from tests/fixtures.py are mounted only in test Compose. Retrieval combines full text and cosine distance through rank fusion. The test corpus compares Recall@5 with full text alone.

## Renommer une source et vérifier les preuves · Renaming a source and checking evidence

Dans `make check`, `tests/test_relevance.py::test_title_renaming_invalidates_checks_and_active_generation` vérifie la sortie des cinq premiers face à huit documents voisins et le maintien au premier rang d’un passage pertinent sur l’incident P1. Rejouer ce test sur la pile isolée avec `MODEL_DIR` et MiniLM comme indiqué pour le modèle local. Dans les deux cas, le titre perd RH-8732, la réponse en cours est rejetée et la demande suivante reste sans réponse ni nouvel appel au modèle de génération.

In `make check`, `tests/test_relevance.py::test_title_renaming_invalidates_checks_and_active_generation` tests a drop out of the first five against eight similar documents and a top-ranked passage about the P1 incident. Repeat on the isolated stack with `MODEL_DIR` and MiniLM as described for the local model. In both cases the title loses RH-8732, the in-flight answer is rejected and the next request abstains without another generation call.

## Sources structurées / Structured sources

Avant l’envoi, ouvrez **Documents → Importer → Formats acceptés → Vérifier un format**. L’API `GET /api/v1/organizations/{org_id}/ingestion/capabilities` fournit aux contributeurs les formats, repères, exclusions et limites effectives. La source commune est `service/formats.py`. Après tout changement, exécutez `make contract`, ajoutez un cas par extension à la base de test et vérifiez `make check`. DOCM, XLSM et PPTM exigent un export sans macros.

Before uploading, open **Documents → Upload → Supported formats → Check a format**. The `GET /api/v1/organizations/{org_id}/ingestion/capabilities` endpoint gives contributors the formats, locations, exclusions and effective limits. The shared source is `service/formats.py`. After each change, run `make contract`, add a fixture per extension and run `make check`. Export DOCM, XLSM and PPTM without macros first.

La migration 0009 conserve les citations existantes. Sauvegardez la base et les originaux avant la mise à niveau. Pour les formats et leurs limites, ouvrez **Importer → Formats acceptés** et consultez `Upload.format` dans OpenAPI. Les types PDF texte, Office Open XML, OpenDocument, CSV, TSV, EML, HTML, XML, DITA et texte UTF-8 sont analysés sans exécuter le contenu. Avant publication, retirez les données confidentielles, même masquées. Tout lecteur autorisé peut télécharger l’original. `make check` couvre chaque extension et la consultation des cellules et diapositives dans les deux langues.

Migration 0009 preserves existing citations. Back up the database and originals before upgrading. For formats and limits, open **Upload → Supported formats** and check `Upload.format` in OpenAPI. Text PDFs, Office Open XML, OpenDocument, CSV, TSV, EML, HTML, XML, DITA and UTF-8 text are parsed without executing content. Remove confidential information, including hidden data, before publication. Every authorized reader can download the original. `make check` exercises every extension and verifies cell and slide citations in both languages.

### OCR local et validation / Local OCR and review

La migration 0010 ajoute les règles par organisation et les copies en contrôle. Sauvegardez la base et les originaux ensemble. Reconstruisez les images API et worker. PDFium via pypdfium2 repère les zones et produit un rendu statique. Pillow décode les images et redresse les scans. Tesseract avec les langues française et anglaise est installé dans les images Docker. Aucun service OCR distant. Le responsable configure **Paramètres → OCR et validation**. Par défaut, une ligne ou une valeur sensible sous 80 points sur 100 déclenche la revue avant les embeddings. `make check` exécute le moteur local sur sept extensions d’image et un PDF mixte, puis vérifie la correction, la citation et les refus d’accès.

Migration 0010 adds per-organization rules and working copies for review. Back up the database and originals together. Rebuild API and worker images. PDFium via pypdfium2 locates regions and renders static previews. Pillow decodes images and straightens scans. Docker images include Tesseract with French and English data. No external OCR service is used. The owner configures **Settings → OCR and review**. By default, a line or critical value scoring below 80 out of 100 requires review before embedding. `make check` runs the local engine against seven image extensions and a mixed PDF, then verifies corrections, citations and access denials.

Avec la facture synthétique de `tests/ocr_checks.py`, Tesseract lit la ligne à 95 et la date à 91. À seuil égal de 93, la version antérieure laisse passer la date. La nouvelle passe en revue avant indexation. `web/tests/values.spec.ts` vérifie la sélection de la date, la correction et le refus hors équipe. Terminer les revues en cours avant de mettre à jour ou de rétablir les deux images. Aucun changement de schéma.

On the synthetic invoice from `tests/ocr_checks.py`, Tesseract scores the line at 95 and the date at 91. With the same threshold of 93, the earlier version passed the date through. The new one requires review before indexing. `web/tests/values.spec.ts` verifies date selection, correction and access denial outside the team. Complete pending reviews before updating or restoring both images. No schema change.

Pour une image pâle ou bruitée, comparez **Voir la lecture** et **Voir l’original** avant de valider. La citation propose la même comparaison. Le [rapport de lecture](docs/validation/scan-adjustments-fr.md) décrit les douze mesures avant et après. Terminer les revues et sauvegarder base et fichiers avant de changer les deux images. Pas de migration. En présence de repères ajustés, restaurer cette sauvegarde pour revenir au lecteur antérieur.

For a faint or noisy image, compare **Show adjusted view** and **Show original** before approval. Citations offer the same comparison. The [scan report](docs/validation/scan-adjustments-en.md) covers twelve before and after measurements. Finish reviews and back up the database and files before changing both images. No migration. If adjusted locations exist, restore that backup to revert to the earlier reader.

### Vérifier la recherche / Verify retrieval

Une question témoin ou une reconstruction interrompue devient récupérable à l’échéance du bail. Contrôlez `tests/test_processing_deadlines.py` avant mise à niveau. Arrêtez les anciens workers puis démarrez la nouvelle image. Aucune migration. Conservez ces contrôles lors d’un retour du client à une version antérieure.

An interrupted search check or rebuild becomes eligible for recovery at lease expiry. Run `tests/test_processing_deadlines.py` before upgrading. Stop older workers and start the new image. No migration. Keep the deadline checks in place when rolling back a client.

La migration 0011 conserve les liens de citation et ajoute les segments d’embedding et les questions témoins privées. Terminez les réindexations et sauvegardez la base et les fichiers avant la migration. Après la mise à niveau, utilisez **Paramètres → Réindexer les documents** pour retraiter aussi les anciennes publications. MiniLM mesure les 128 tokens avec les jetons spéciaux du modèle. Pour chaque modèle distant, l’opérateur peut ajuster le budget d’octets UTF-8 via `EMBEDDING_WINDOW_BYTES` dans les deux services. Ouvrez un document puis **Tester la recherche** pour enregistrer un passage et une question dans le périmètre affiché. Une publication ou une reconstruction peut déclencher de nouveaux frais d’embedding. `make check` mesure le Recall@5, contrôle les refus et restaure une question témoin sur des volumes neufs.

Migration 0011 preserves citation links and adds embedding windows and private test questions. Finish reindexing and back up the database and files before migrating. After the upgrade, use **Settings → Reindex documents** to process earlier publications too. MiniLM counts up to 128 tokens including special tokens. For each remote model, operators can tune the UTF-8 byte budget via `EMBEDDING_WINDOW_BYTES` on both services. Open a document and choose **Test search** to save a passage and question in the displayed scope. Publishing or rebuilding can incur further embedding charges. `make check` measures Recall@5, checks denials and restores a test question on fresh volumes.

Une modification du texte ou du repère, même un décalage d’une ligne, demande de **Vérifier la référence**. Sélectionnez le passage publié puis **Enregistrer et tester**. Vérifiez les trois déplacements et la restauration à l’identique dans `tests/test_probes.py`. Mettre à jour API et worker ensemble. Le schéma reste inchangé.

Changes to text or location, even a one-line shift, require **Review reference**. Select the published passage and choose **Save and test**. Check three moves and an exact restore in `tests/test_probes.py`. Upgrade API and worker together. The schema stays unchanged.

Dans **Traitement → Tester la recherche**, vérifiez la version publiée et les filtres même si la dernière version a échoué. `preview_document` accepte le périmètre de recherche. Le champ `reference` de `get_search_check` restitue le repère actif. Contrôlez `tests/test_recursive_filter.py` et `web/tests/probes.spec.ts`. Livrez l’API avant le client.

In **Processing → Test search**, check the published version and filters even if the latest update failed. `preview_document` accepts the search scope. The `reference` field in `get_search_check` returns the active location. Check `tests/test_recursive_filter.py` and `web/tests/probes.spec.ts`. Upgrade the API before the client.

### Imports groupés / Bulk imports

**0083.** Si une annulation reste sans réponse, recommencez dans la même fenêtre. `Idempotency-Key` protège l’ouverture et la finalisation du transfert, la décompression, la décision par ligne et l’annulation du lot. Vérifier `tests/test_import_actions.py` et le parcours `web/tests/imports.spec.ts`. À l’arrêt, sauvegarder base et fichiers ensemble avant `alembic upgrade head`. Après le premier reçu, restaurer cette paire et les images de 0082 pour revenir en arrière.

**0083.** If a cancellation receives no response, retry in the same dialog. `Idempotency-Key` covers starting and completing an upload, archive expansion, row decisions and batch cancellation. Check `tests/test_import_actions.py` and `web/tests/imports.spec.ts`. Stop services and back up the database and files together before `alembic upgrade head`. After the first receipt, restore that pair and the 0082 images to roll back.

Sur une machine de test, `make measure-imports` mesure la reprise de 100 fichiers pendant que le chat d’une seconde organisation vérifie ses sources. Le contrôle final compare les deux rapports, ouvre cent citations et télécharge cent originaux en deux séries. Prévoyez au moins une minute supplémentaire pour respecter la limite de téléchargement. Voir le [protocole et les résultats](docs/validation/binary-imports-fr.md).

On a test host, `make measure-imports` measures resuming 100 files while a second organization checks chat sources. The final check compares both reports, opens a hundred citations and downloads a hundred originals in two groups. Allow at least one extra minute for the download limit. See the [procedure and results](docs/validation/binary-imports-en.md).

Depuis 0024, choisissez **Simuler** pour vérifier les destinations et les versions avant **Confirmer l’import**. L’API accepte `POST imports/{batch_id}/preview` puis `POST imports/{batch_id}/commit` avec `Idempotency-Key`. Une nouvelle simulation invalide l’ancienne. La commande de charge confirme désormais les 100 fichiers ensemble et rejoue la même décision. Les mesures 0023 utilisaient les requêtes individuelles. Sauvegardez les deux volumes avant migration. Le retour en 0023 exige leur restauration si des reçus existent.

From 0024, choose **Preview** to check destinations and versions before **Confirm import**. The API accepts `POST imports/{batch_id}/preview` then `POST imports/{batch_id}/commit` with `Idempotency-Key`. A new preview invalidates the previous one. The load command now confirms all 100 files together and replays the same decision. The 0023 measurements used individual requests. Back up both volumes before migration. Rolling back to 0023 requires restoring them if receipts exist.

Depuis 0025, associez plusieurs sélections ou collez une image dans le **Centre d’import**. Pendant la réception, ajoutez des fichiers via `POST imports/{batch_id}/items` avec `Idempotency-Key` ou retirez une ligne via `DELETE imports/{batch_id}/items/{position}`. Les lots antérieurs restent reprenables sans ajout. Sauvegardez les volumes ensemble avant migration. Si le retour en 0024 refuse de perdre des reçus ou des identifiants distincts, restaurez cette sauvegarde.

From 0025, combine selections or paste an image in **Import center**. During reception, append files with `POST imports/{batch_id}/items` and `Idempotency-Key` or remove a row with `DELETE imports/{batch_id}/items/{position}`. Existing batches remain resumable without additions. Back up the volumes together before migration. If reverting to 0024 would lose receipts or distinct IDs and is refused, restore this backup.

Le contrôle `make check` interrompt et redémarre le worker du projet Compose de test pendant un import de sept fichiers. Il vérifie reprise, relecture de la confirmation, OCR, rapports et erreurs permanentes. Dans le **Centre d’import**, **Arrêter les traitements** étend l’annulation aux indexations en cours du contributeur. L’API conserve l’annulation historique par défaut et accepte `include_processing=true` pour cet arrêt. Vérifiez `retryable` avant toute relance.

`make check` interrupts and restarts the test Compose project’s worker during a seven-file import. It verifies resumption, confirmation replay, OCR, reports and permanent failures. In **Import center**, **Stop processing** extends cancellation to the contributor’s active indexing jobs. The API preserves legacy cancellation by default and accepts `include_processing=true` to stop these jobs. Check `retryable` before retrying.

À partir de 0023, le responsable peut relever **Taille par fichier** jusqu’à 64 Mio pour les PDF et les images du centre d’import. Le réglage initial reste à 8 Mio. Le navigateur charge `@noble/hashes` à la demande pour calculer le SHA-256 par tranches de 1 Mio. Les fichiers binaires confirmés restent dans le volume privé pendant l’indexation et la revue. Vérifiez le parcours avec `make check`, notamment `tests/test_large_originals.py` sur un PDF de plus de 50 Mio. Sauvegardez les deux volumes avant migration. Si une version, un lot ou un plafond est incompatible avec 0022, restaurez les deux sauvegardes avec l’ancienne version.

From 0023, owners can raise **File size** to 64 MiB for PDFs and images in Import center. The initial setting remains 8 MiB. The browser loads `@noble/hashes` on demand for incremental SHA-256 over 1 MiB slices. Confirmed binary files remain on the private volume through indexing and review. Run `make check`, including `tests/test_large_originals.py` with a PDF larger than 50 MiB. Back up both volumes before migration. If a version, batch or limit is incompatible with 0022, restore both backups and the previous release.

La révision 0022 ajoute la reprise par parties binaires de 1 Mio. Dans le [centre d’import](http://127.0.0.1:8417/aide?lang=fr#import-stage), **Déposer** vérifie les octets en privé. **Envoyer** lance le traitement. Après une coupure, rattachez le même fichier sous 24 h. Les exemples [API](http://127.0.0.1:8417/docs/api?lang=fr#start_upload), les quotas et la reprise sur perte de réponse sont vérifiés par `make check`. Sauvegardez base et volume privé ensemble à l’arrêt avant `alembic upgrade head`. Un retour à 0021 exige de terminer les dépôts actifs ou de restaurer la sauvegarde.

Revision 0022 enables resumable 1 MiB binary parts. In the [import center](http://127.0.0.1:8417/aide?lang=en#import-stage), **Transfer** verifies bytes privately. **Send** starts processing. Reattach the same file within 24 hours after a disconnect. Run `make check` to verify [API examples](http://127.0.0.1:8417/docs/api?lang=en#start_upload), quotas and lost replies. Stop writers and back up the database and private volume together before `alembic upgrade head`. Finish active transfers or restore the backup before returning to 0021.

Ouvrez un lot personnel puis **Rapport**. Le filtre s’applique à toutes les pages des exports CSV et JSON, selon les droits au téléchargement. Gardez les chemins CSV protégés dans votre tableur. Les tests de révocation et de transfert sont dans `tests/test_import_reports.py`. Aucun changement de schéma pour les rapports.

Open a personal batch and choose **Report**. CSV and JSON exports include all matching pages under current permissions at download time. Keep CSV paths protected in your spreadsheet. See `tests/test_import_reports.py` for revocation and transfer tests. Reports require no schema change.

### Archives avec reprise · Resumable archives

Depuis 0075, choisissez **Centre d’import → Nouveau lot → Choisir une archive → Préparer le lot**. Vérifiez la destination puis choisissez **Déposer et ouvrir**. Un autre appareil peut reprendre avec le même compte et le même fichier dans les 24 heures. Après vérification, **Ouvrir l’archive** suffit. Contrôlez les refus, doublons et conflits avant **Simuler** puis **Confirmer l’import**. Le ZIP et les entrées ne sont jamais publiés lors de l’ouverture. Consultez [les mesures et les limites](docs/validation/archive-zip-fr.md).

From 0075, choose **Import center → New batch → Choose archive → Prepare batch**. Check the destination and choose **Transfer and open**. Another device can resume with the same account and file within 24 hours. Once verified, choose **Open archive**. Check rejections, duplicates and conflicts before **Preview** and **Confirm import**. Opening the ZIP never publishes it or its entries. See [measurements and limits](docs/validation/archive-zip-en.md).

Depuis 0076, déposez aussi un TAR, TAR.GZ, TGZ ou GZ par lot. Conservez l’extension originale avant .gz pour un document seul. Le nom inclus dans l’en-tête est ignoré. Contrôlez les chemins et les refus avant publication. Pour revenir à 0075, exportez les rapports concernés puis terminez ou annulez et oubliez ces lots, ou restaurez les volumes et images sauvegardés ensemble. Consultez [les mesures et les limites TAR et Gzip](docs/validation/archive-tar-fr.md).

From 0076, drop one TAR, TAR.GZ, TGZ or GZ per batch as well. Keep the original file extension before .gz for a single document. The header filename is ignored. Review paths and rejections before publishing. To return to 0075, export the affected reports, finish or cancel and forget these batches, or restore the paired volumes and images. See [TAR and Gzip measurements and limits](docs/validation/archive-tar-en.md).

Depuis 0077, importez un volume 7Z sans chiffrement. Comparez les chemins des homonymes dans **Simuler**. Le lecteur isolé utilise libarchive et vérifie l’intégrité avant publication. Contrôlez `archives` dans le registre. Pour revenir à 0076, terminez ou annulez les lots 7Z, exportez les rapports puis oubliez ces lots, ou restaurez les volumes et images appariés. Voir [mesures 7Z et refus](docs/validation/archive-7z-fr.md).

From 0077, import one unencrypted 7Z volume. Compare paths of identically named files in **Preview**. The isolated reader uses libarchive and checks integrity before publication. Check `archives` in the registry. To return to 0076, finish or cancel 7Z batches, export their reports and forget them, or restore paired volumes and images. See [7Z measurements and rejections](docs/validation/archive-7z-en.md).

`POST imports/archives` accepte les métadonnées et exige `Idempotency-Key`. Après transfert binaire et vérification, `PUT imports/{batch_id}/expand` fournit les entrées. Le chemin `POST imports/zip` en base64 reste disponible. L’ouverture libère la connexion pendant la décompression. Vérifiez le refus après révocation et la reprise après une écriture altérée avec `tests/test_archive_release.py`. Suspendre les écritures et traitements, sauvegarder base et fichiers ensemble, puis appliquer `alembic upgrade head`. Pour revenir à 0074, terminer ou annuler les lots d’archive binaire puis les oublier après export de leurs rapports. Pour les conserver, restaurer ensemble base, fichiers et images précédents.

`POST imports/archives` accepts metadata and requires `Idempotency-Key`. After binary transfer and verification, `PUT imports/{batch_id}/expand` returns the entries. The legacy base64 endpoint `POST imports/zip` remains available. Expansion releases the connection during decoding. Run `tests/test_archive_release.py` to check denial upon revocation and recovery after a damaged write. Pause writes and processing, back up database and files together, then run `alembic upgrade head`. To return to 0074, finish or cancel binary archive batches and forget them after exporting their reports. To retain them, restore the previous database, files and images together.

La migration 0012 ajoute les lots personnels, la réservation d’espace des ZIP et les plafonds par organisation. Sauvegardez la base et les fichiers ensemble avant mise à niveau. Ouvrez **Documents → Centre d’import → Nouveau lot**. Préparez un dossier, des fichiers ou un ZIP, contrôlez les collisions, puis envoyez les fichiers retenus. Après une coupure, rattachez les originaux au lot sous 24 h. Le suivi expire après 30 jours. Le responsable règle **Paramètres → Stockage et imports**. Les quotas incluent versions, brouillons, images, fichiers ZIP en attente et réservations des dépôts. Prévoyez séparément l’espace des index et sauvegardes. `make check` vérifie la reprise, les quotas concurrents, les refus d’accès, les archives malformées, le contrat et la restauration.

Migration 0012 adds personal batches, storage reservations for ZIP entries and organization limits. Back up the database and files together before upgrading. Open **Documents → Import center → New batch**. Prepare a folder, files or a ZIP, review collisions and submit selected files. After an interruption, reattach original files to the batch within 24 hours. History expires after 30 days. The owner uses **Settings → Storage and imports**. Quotas cover versions, drafts, images, staged ZIP files and upload reservations. Allow separately for indexes and backups. `make check` tests resumption, concurrent quota enforcement, access denials, malformed archives, contract coverage and recovery.

### Articles et brouillons privés / Articles and private drafts

**0084.** Après une coupure en cours d’édition, reprendre la même action dans la fenêtre ouverte. `Idempotency-Key` protège l’ouverture d’une révision, l’illustration et l’envoi binaire d’une pièce. Tester `tests/test_draft_actions.py` et les parcours d’édition. À l’arrêt, sauvegarder base et fichiers ensemble avant `alembic upgrade head`. Après le premier reçu de ces opérations, restaurer cette paire et les images de 0083 pour revenir en arrière.

**0084.** If the connection drops during editing, repeat the same action in the open dialog. `Idempotency-Key` covers opening a revision, adding an illustration and submitting an attachment’s bytes. Check `tests/test_draft_actions.py` and the editing journeys. Stop services and back up the database and files together before `alembic upgrade head`. After the first receipt for these operations, restore that pair and the 0083 images to roll back.

La migration 0013 ajoute les brouillons par contributeur, leurs illustrations et le type article. Sauvegardez ensemble la base et les fichiers. Mettez à niveau API et worker ensemble. Avec 0038, **Documents → Créer un article** ouvre l’éditeur dans le dossier courant. Vérifiez la destination, commencez sur une page vierge ou choisissez Procédure, FAQ ou Résolution d’incident. La première sauvegarde est rejouable et ne nécessite aucun fournisseur de génération. À partir de 0039, ouvrez le même brouillon dans deux onglets, modifiez les deux puis choisissez **Comparer → Créer une copie**. Les deux textes restent privés et les illustrations référencées sont conservées. Rédigez en mode riche ou Markdown, vérifiez l’aperçu, puis publiez. Les images locales normalisées sont incorporées au fichier Markdown téléchargeable. Leur description et les cellules de tableaux alimentent la recherche. Les versions, les règles de validation et les quotas s’appliquent aux articles. Tiptap et ProseMirror sont chargés à la demande pour l’édition de texte structuré, des tableaux et des images. `make check` vérifie notamment les conflits de sauvegarde, la révocation pendant la soumission et la restauration des images privées.

Migration 0013 adds contributor drafts, their illustrations and the article type. Back up the database and files together. Upgrade the API and worker together. With 0038, **Documents → Create article** opens the editor in the current folder. Check the destination and start with a blank page, Procedure, FAQ or Incident resolution. You can replay the first save without a generation provider. From 0039, open one draft in two tabs, edit both and choose **Compare → Create copy**. Both texts stay private and referenced illustrations are retained. Write in rich text or Markdown, check Preview and publish. Normalized local images are embedded in the downloadable Markdown file. Search uses their descriptions and table cells. Versioning, review rules and quotas apply to articles. Tiptap and ProseMirror load on demand to edit structured text, tables and images. `make check` covers save conflicts, revocation during submission and recovery of private images.

Avec 0040, le texte exact et ses repères forment une structure versionnée. Dans **Aperçu** ou **Lire l’article**, le sommaire renvoie au titre choisi. Vérifier `tests/test_article_structure.py`, les exemples de brouillons et `web/tests/articles.spec.ts`. Un retour à 0039 après création de repères exige la restauration des deux volumes sauvegardés avant migration.

With 0040, the exact text and its block map form a versioned structure. In **Preview** or **Read article**, Contents jumps to the chosen heading. Check `tests/test_article_structure.py`, the draft examples and `web/tests/articles.spec.ts`. Returning to 0039 after creating block identifiers requires both volumes backed up before migration.

Avec 0041, une citation renvoie au bloc de départ ou à la cellule de l’article publié. Dans `tests/test_article_anchors.py` et `web/tests/article-citations.spec.ts`, vérifier les deux titres identiques, les 15 minutes pendant une panne d’indexation, puis les 5 minutes après reprise. Sur le corpus déterministe, le Recall@5 reste à 5/6 en lexical et 6/6 en hybride. Pour les deux questions de l’article en français et anglais, la première version est retrouvée 2 fois sur 2 avant et après. Le repère du bon titre passe de 0/2 à 2/2. Pour revenir à 0040 après indexation d’un article avec repères, restaurer les deux volumes sauvegardés avant migration.

With 0041, a citation links to the starting block or cell in the published article. In `tests/test_article_anchors.py` and `web/tests/article-citations.spec.ts`, verify duplicate headings, 15 minutes during an indexing failure and 5 minutes after recovery. On the deterministic corpus, Recall@5 stays at 5/6 for lexical search and 6/6 for hybrid search. Both French and English questions find the first article version before and after the change. Correct heading targets improve from 0/2 to 2/2. To return to 0040 after indexing an article with targets, restore both volumes backed up before migration.

L’éditeur envoie le Markdown et les illustrations par `multipart/form-data`. La dépendance verrouillée `python-multipart` sépare les octets et les champs UTF-8 sous plafonds explicites. Le serveur conserve aussi les requêtes JSON des clients existants. Vérifier `tests/test_editor_uploads.py`, les exemples cURL et les parcours Playwright d’import et de collage. Reconstruire l’API avant de servir le nouveau client. Aucun changement de base. Pour revenir en arrière, restaurer ensemble les images précédentes et recharger l’éditeur après sauvegarde.

The editor submits Markdown and illustrations using `multipart/form-data`. The locked `python-multipart` dependency separates bytes from UTF-8 fields under explicit limits. The server still accepts JSON requests from existing clients. Check `tests/test_editor_uploads.py`, the cURL examples and Playwright import and paste journeys. Rebuild the API before serving the new client. No database changes. To roll back, restore the previous images together and reload the editor after saving.

Avec 0042, dans **Créer un article**, choisissez l’audience puis **Importer un .md** sur la page vierge. Dans **Markdown**, utilisez **Exporter en Markdown** pour télécharger le brouillon enregistré avec ses illustrations. Vérifier `tests/test_article_markdown.py` et `web/tests/article-files.spec.ts`, y compris la reprise d’une création sans doublon et la révocation en cours d’analyse. En présence de reçus Markdown, le retour à 0041 exige les deux volumes sauvegardés avant migration.

With 0042, choose the audience under **Create article** and use **Import .md** on the blank page. Under **Markdown**, use **Export Markdown** to download the saved draft including its illustrations. Check `tests/test_article_markdown.py` and `web/tests/article-files.spec.ts`, including recovery without duplication and revocation during parsing. Once Markdown receipts exist, restoring 0041 requires both volumes backed up before migration.

Le collage Word ou HTML passe par **Vérifier le collage** avant insertion. Les commandes **Encadré** et **Bloc de code** sont disponibles dans l’éditeur. Rejouer `tests/test_article_paste.py` et `web/tests/article-paste.spec.ts` avec `make check`. Pas de migration supplémentaire.

Word or HTML paste opens **Review pasted content** before insertion. The editor includes **Callout** and **Code block**. Exercise `tests/test_article_paste.py` and `web/tests/article-paste.spec.ts` with `make check`. No additional migration.

Dans **Éditeur**, collez une image, décrivez-la et confirmez avec **Insérer**. `make check` couvre la perte de réponse dans `web/tests/article-clipboard.spec.ts` et la révocation pendant la conversion dans `tests/test_article_clipboard.py`. Pas de migration supplémentaire.

In **Editor**, paste an image, describe it and confirm with **Insert**. `make check` covers lost responses in `web/tests/article-clipboard.spec.ts` and revocation during conversion in `tests/test_article_clipboard.py`. No additional migration.

Avec 0043, après une coupure en publiant un article, choisissez **Renvoyer la demande** pour retrouver la même version. Conservez `Idempotency-Key` et suivez `Location` (diagnostic de cette version). `make check` couvre deux demandes simultanées, le transfert et la perte de réponse. Sauvegardez base et fichiers avant migration. En présence de reçus, restaurez les deux pour revenir en arrière.

With 0043, select **Resend request** to recover the same version after a connection loss while publishing an article. Keep `Idempotency-Key` and follow `Location` for that version’s diagnostic. `make check` covers concurrent requests, transfers and a lost response. Back up the database and files before migrating. Restore both to roll back if receipts exist.

La migration 0045 lie une relecture à deux contributeurs de la même audience et à une seule révision. Dans **Mes brouillons**, utilisez **Demander une relecture**, puis **Relectures**. `make check` vérifie les accès aux illustrations, les commentaires privés, la reprise après coupure et la purge. Sauvegardez la base et les fichiers avant migration. Après la première demande, restaurez les deux volumes pour revenir à 0044.

Migration 0045 binds a review to two contributors to the same audience and one revision. In **My drafts**, choose **Request review**, then **Peer reviews**. `make check` verifies access to illustrations, private comments, recovery after interruption and deletion. Back up the database and files before migrating. After the first request, restore both volumes to return to 0044.

Avec 0046, ouvrez **Pièces jointes** sur le brouillon enregistré. Contrôlez le texte de chaque pièce avant de publier. Le fichier d’origine est facultatif. `make check` couvre les reprises, les révocations et la restauration dans `tests/test_article_attachments.py`, `web/tests/article-attachments.spec.ts` et `tests/recovery.py`.

With 0046, open **Attachments** on a saved draft. Check each transcript before publishing. The original file is optional. `make check` covers retries, revocation and restoration in `tests/test_article_attachments.py`, `web/tests/article-attachments.spec.ts` and `tests/recovery.py`.

Avec 0047, **Consulter la source → Ouvrir la pièce** mène au passage cité de la pièce autorisée. Republiez les articles de 0046 pour indexer leurs pièces. `make check` vérifie les limites cumulées, le rappel, la révocation et les repères dans `tests/test_attachment_citations.py` et `web/tests/attachment-citations.spec.ts`. Sauvegardez les deux volumes avant migration. Si un repère de pièce existe, restaurez-les ensemble pour revenir à 0046.

With 0047, **Open source → Open attachment** takes you to the cited passage of the authorized file. Republish 0046 articles to index their attachments. `make check` verifies combined limits, recall, revocation and locations in `tests/test_attachment_citations.py` and `web/tests/attachment-citations.spec.ts`. Back up both volumes before migrating. If attachment locations exist, restore both together to return to 0046.

Avec 0044, **Insérer un lien → Document interne** conserve un repère opaque. **Document lié** contrôle la publication à l’ouverture. `make check` couvre les refus, la perte d’accès pendant la lecture et l’absence de texte de la cible dans l’index de l’article. Sauvegardez les deux volumes avant migration. En présence d’articles ou de liens dans les brouillons, restaurez les deux ensemble pour revenir à 0043.

With 0044, **Insert link → Internal document** stores an opaque reference. **Linked document** checks the publication on opening. `make check` covers denials, revocation during reading and the absence of target text in the article index. Back up both volumes before migrating. With articles or linked drafts, restore both together to return to 0043.

### Suivi des contenus / Content reviews

La migration 0014 ajoute aux documents et articles une attribution facultative, une échéance de révision et une expiration à la seconde. Dans **Documents → Révisions**, les contributeurs peuvent filtrer par responsable, vérifier une version précise puis fixer une autre date en UTC. Une échéance de révision laisse le contenu disponible. L’expiration coupe l’accès aux sources et aux réponses dépendantes, même si le worker est arrêté. Un renouvellement explicite peut rétablir les liens de la même version. Une archive reste archivée. Sauvegardez ensemble la base et les fichiers, appliquez la migration et actualisez API et worker ensemble. `make check` couvre les conflits, les transferts, l’expiration pendant la génération et le refus après restauration.

Migration 0014 adds optional ownership, a review date and second-precision expiry to documents and articles. In **Documents → Reviews**, contributors can filter assigned work, check a specific version and set another UTC date. Due reviews keep content available. Expiry cuts off sources and dependent answers even with the worker stopped. Explicit renewal can restore links to the same version. Archived content remains archived. Back up files and database together, migrate and update the API and worker together. `make check` covers conflicts, transfers, expiry during generation and denial after recovery.

### Suivi de l’indexation / Indexing activity

Depuis **Documents → Centre d’import → Suivi de l’indexation**, un contributeur peut filtrer les dernières versions qui lui sont accessibles en écriture. **Diagnostic** détaille les phases, les échecs et les compteurs d’extraction. En cas d’échec, vérifiez l’original avant de relancer. La migration 0015 conserve les documents existants sans inventer de mesures. Les erreurs de purge sont isolées et reprises après une minute. Sauvegardez ensemble base et fichiers puis mettez à niveau l’API et le worker ensemble. `make check` couvre les baux périmés, les refus d’accès, les mesures OCR, les purges et la restauration.

In **Documents → Import center → Indexing activity**, contributors can filter the latest versions they can edit. **Diagnostics** shows processing stages, failures and extraction counts. Check the original before retrying a failure. Migration 0015 preserves existing documents without fabricating past measurements. Failed purges are isolated and retried after one minute. Back up the database and files together, then update the API and worker together. `make check` covers stale leases, access denials, OCR measurements, purges and recovery.

Avec la migration 0026, **Extraction conservée** signale un résultat privé de moins de 24 h. Après une panne du calcul des vecteurs, cliquez sur **Réessayer** et vérifiez le diagnostic de la même version. Le worker renouvelle le bail avant chaque travail borné et alterne les organisations éligibles. `make check` vérifie la reprise après interruption, les droits et la purge. Arrêtez les écritures, sauvegardez les volumes ensemble et mettez à niveau la base, l’API et le worker. Le retour à 0025 supprime les points de reprise et leurs indicateurs. Les originaux permettent de refaire l’extraction.

With migration 0026, **Extraction saved** identifies a private result less than 24 hours old. After an embedding outage, select **Retry** and check diagnostics for the same version. The worker renews its lease before bounded work and shares turns between eligible organizations. `make check` exercises crash recovery, permissions and cleanup. Stop writes, back up both volumes together and upgrade the database, API and worker. Reverting to 0025 removes checkpoints and their indicators. The originals allow extraction to run again.

Avec 0027, ouvrez **Calcul des vecteurs** dans le diagnostic pour distinguer les fenêtres calculées des fenêtres reprises. Les lots incomplets restent hors de la recherche. Après arrêt des écritures et sauvegarde des deux volumes, migrez avec `alembic upgrade head` puis démarrez ensemble API et worker. Un retour à 0026 supprime les lots intermédiaires et leurs mesures. Les vecteurs publiés sont conservés.

With 0027, expand **Embedding progress** in diagnostics to distinguish computed windows from recovered ones. Incomplete batches stay out of search. Stop writes, back up both volumes, run `alembic upgrade head` and start the API and worker together. Rolling back to 0026 discards intermediate batches and their measurements. Published vectors remain available.

**Essai de fin de passage · End-of-passage check**

`tests/test_embedding_checkpoints.py` vérifie le dernier segment d’un paragraphe contenant `INC-0427` face à six documents concurrents. Il interroge séparément la composante vectorielle et la recherche hybride. Sur le Mac M5 Pro, avant et après 0027, MiniLM multilingue local et le modèle déterministe placent tous deux le bon passage au premier rang dans les deux recherches. Sur cet exemple unique, MiniLM reçoit trois fenêtres, 610 octets de texte et 344 tokens avec chevauchement et tokens spéciaux. La citation restitue le paragraphe entier. Ce cas vérifie la couverture de la fin du texte. Il ne mesure pas à lui seul la qualité générale.

`tests/test_embedding_checkpoints.py` checks the final segment of a paragraph containing `INC-0427` against six competing documents. It queries the vector component and hybrid search separately. On the M5 Pro Mac, before and after 0027, local multilingual MiniLM and the deterministic model both ranked the correct passage first in both searches. In this single example, MiniLM receives three windows, 610 bytes of text and 344 tokens including overlaps and special tokens. The citation returns the whole paragraph. This case checks coverage of the end of the text. It cannot measure overall quality by itself.

Avec 0028, ouvrez **Diagnostic → Inspecter les blocs**. Chaque bloc d’une nouvelle version prête présente les passages, les positions Unicode, le mode de lecture et les transformations constatées. Une cellule sépare sa valeur du contexte ajouté pour la recherche. Les lecteurs voient le mode de lecture sur la citation. Le parcours et les refus sont testés dans `tests/test_source_blocks.py`. Après arrêt des écritures et du worker, sauvegardez les volumes ensemble, lancez `alembic upgrade head` puis démarrez ensemble API et worker. Un retour à 0027 impose la restauration de cette sauvegarde si des blocs existent.

With 0028, open **Diagnostics → Inspect blocks**. Each block in a newly ready version shows passages, Unicode ranges, reading method and recorded transformations. A cell separates its value from context added for search. Readers see the method on citations. `tests/test_source_blocks.py` covers the workflow and denials. Stop writes and the worker, back up both volumes together, run `alembic upgrade head` and start the API and worker together. Reverting to 0027 requires restoring that backup if any blocks exist.

À partir de 0029, **Diagnostic → Rapport par page** montre la couverture d’un PDF au contributeur. Dans `make check`, `tests/test_page_recovery.py` vérifie les interruptions, la concurrence et les droits. Le parcours OCR de Playwright ouvre un PDF de quatre pages. Sauvegardez base et fichiers ensemble avant migration. Si un rapport existe, le retour arrière exige la restauration des sauvegardes avec l’ancienne version.

From 0029, **Diagnostics → Page report** shows PDF coverage to contributors. In `make check`, `tests/test_page_recovery.py` verifies interruptions, concurrency and access. The Playwright OCR flow opens a four-page PDF. Back up files and database together before migration. Once a report exists, rollback requires restoring both backups with the previous release.

Depuis 0030, une couche PDF suspecte déclenche une relecture. Consultez le [protocole et les résultats OCR](docs/validation/pdf-layers-fr.md). Terminez les relectures en cours et sauvegardez les volumes avant la migration. Après une première alerte, restaurez les sauvegardes et le code précédent pour revenir en arrière.

From 0030, suspect PDF text layers trigger review. See the [OCR protocol and results](docs/validation/pdf-layers-en.md). Finish active reviews and back up the volumes before migration. After the first warning, restore the backups and previous code to roll back.

Avec 0031, choisissez un motif lors de la relecture d’un bloc OCR. **Historique des corrections** compare le texte antérieur au texte enregistré et à l’image d’origine. Après publication, ouvrez le diagnostic dans l’audience d’origine. `make check` vérifie les conflits de révision, le transfert et la révocation pendant le rendu. Sauvegardez base et fichiers à l’arrêt avant la migration. Un retour à 0030 refuse de supprimer un historique existant. Restaurez alors la sauvegarde appariée sur de nouveaux volumes.

With 0031, choose a reason when correcting an OCR block. **Correction history** compares the earlier reading with the saved text and original image. After publication, open diagnostics in the original audience. `make check` verifies revision conflicts, transfers and revocation during rendering. Stop writes and back up the database and files together before upgrading. Reverting to 0030 refuses to discard existing history. In that case restore the paired backup to new volumes.

Avec 0032, ouvrez **Rapport par page** pour les PDF et les images. Le TIFF conserve les numéros physiques, même avec une page blanche. Les PNG et WebP animés restent refusés. `make check` vérifie la reprise, les extensions d’images, une rotation et la citation de la troisième page avec Tesseract local. Arrêtez les écritures et sauvegardez les deux volumes avant migration. Le retour à 0031 refuse de perdre un rapport d’image ou une rotation. Restaurez alors la sauvegarde appariée.

With 0032, open **Page report** for PDFs and images. TIFF preserves physical page numbers even with a blank page. Animated PNG and WebP files remain unsupported. `make check` tests recovery, image extensions, rotation and a third-page citation with local Tesseract. Stop writes and back up both volumes before migrating. Reverting to 0031 refuses to lose an image report or rotation. In that case restore the paired backup.

Avec 0055, importez un GIF fixe ou animé ou une photo HEIC ou HEIF. Chaque vue d’un tour du GIF est une page, même blanche. Pour une photo, le lecteur retient l’image principale orientée. Exportez séparément les vues des séquences et collections refusées. Choisissez **Aperçu seul** pour empêcher le téléchargement des originaux et des métadonnées. Le contributeur peut vérifier la zone avant validation. Sauvegardez base et fichiers ensemble avant migration. Le retour à 0054 refuse ces formats dans les versions, envois en attente et pièces. Restaurez alors les deux volumes.

With 0055, upload a still or animated GIF or a HEIC or HEIF photo. Each frame of one GIF cycle counts as a page, including blank frames. For a photo, the reader uses the oriented primary image. Export individual views of unsupported sequences and collections. Choose **Preview only** to keep originals and their metadata out of downloads. Contributors can check the region before approval. Back up the database and files together before upgrading. Downgrading to 0054 refuses these formats in versions, pending uploads and attachments. In that case restore both volumes.

Le [comparatif GIF et HEIF](docs/validation/images-fr.md) documente la dépendance de lecture, la licence des binaires et le coût. Sur le corpus étendu de `tests/ocr_checks.py`, 15 fichiers propres et 21 vues, Tesseract local reconnaît les 384 caractères sans erreur et laisse les trois vues blanches sans passage. Médiane par fichier de 289 ms et p95 de 990 ms.

The [GIF and HEIF comparison](docs/validation/images-en.md) covers the reader dependency, binary license and cost. On the extended `tests/ocr_checks.py` corpus of 15 clean files and 21 frames, local Tesseract reads all 384 characters correctly and leaves the three blank frames without passages. Median file time was 289 ms and p95 was 990 ms.

**Mesure historique sur images en 0032 · Historical image benchmark for 0032**

Le test `tests/ocr_checks.py` de 0032 produisait sept images fixes (« Incident P1 : 15 minutes ») et le même TIFF de trois pages dans ses deux extensions. Sur Mac M5 Pro, worker Docker arm64, 4 processeurs virtuels, 7,74 Gio, Tesseract local FR+EN, neuf fichiers et treize pages en série, le texte est identique avant et après. Les deux pages blanches sont sans passage. Les 18 valeurs numériques attendues et les 240 caractères du corpus sont corrects. Le test utilise des scans propres générés avec Pillow. Il ne couvre ni l’écriture manuscrite ni les scans dégradés.

In 0032, `tests/ocr_checks.py` generated seven still images (“Incident P1 : 15 minutes”) and one three-page TIFF under each of its two extensions. On an M5 Pro Mac with a Docker arm64 worker, 4 vCPUs, 7.74 GiB and local FR+EN Tesseract, the same nine serial files and thirteen pages yielded identical readings before and after the change. Both blank pages produced no passages. All 18 expected numeric values and 240 reference characters were correct. The sample uses clean scans generated by Pillow. It does not cover handwriting or degraded scans.

| Extraction sur le même corpus · Same corpus | Médiane par fichier · File p50 | p95 | Fichiers/s · Files/s | Pic du conteneur · Container peak |
| --- | ---: | ---: | ---: | ---: |
| 0031, fichier entier · Whole file | 706 ms | 986 ms | 1.33 | 171,884,544 B |
| 0032, par page avant optimisation · Per page before optimization | 707 ms | 2,286 ms | 0.96 | 169,369,600 B |
| 0032, lecteurs chargés à la demande et bytecode préparé · On-demand readers and precompiled bytecode | 271 ms | 933 ms | 2.42 | 135,110,656 B |

Durées des seuls appels d’extraction, démarrage du sous-processus inclus, sur un passage par variante. Le p95 au rang supérieur est le maximum sur ces neuf cas. Le pic vient de `memory.peak` dans un conteneur de mesure neuf. La préparation du bytecode à la construction et le chargement à la demande évitent de recompiler les mêmes modules pour chaque vue. Sur la troisième page tournée, la citation ouvre la bonne zone. Voir le scénario `web/tests/ocr.spec.ts`.

Extraction calls only, including subprocess startup, one run per variant. Nearest-rank p95 is the maximum of the nine observations. The peak comes from `memory.peak` in a fresh measurement container. Compiling bytecode at build time and loading readers on demand avoids recompiling the same modules for each frame. The citation opens the correct region on the rotated third page. See `web/tests/ocr.spec.ts`.

Avec 0033, une page non lue impose une revue de la version si des passages restent utilisables. **Valider la lecture partielle** exige une confirmation de toutes les pages exclues. Le fichier téléchargé reste intégral. `tests/test_partial_publication.py` et `web/tests/partial.spec.ts` vérifient la revue, la réponse, sa source et les refus. Arrêter les écritures et le worker, sauvegarder les deux volumes, appliquer `alembic upgrade head` et redémarrer les services de la même version. Pour revenir à 0032 en présence d’exclusions, restaurer les deux volumes sauvegardés.

From 0033, an unread page requires a review when usable passages remain. **Approve partial reading** requires confirmation of all excluded pages. The downloaded file remains complete. `tests/test_partial_publication.py` and `web/tests/partial.spec.ts` cover review, the answer, its source and denials. Stop writes and the worker, back up both volumes, apply `alembic upgrade head` and restart matching service versions. To revert to 0032 when any exclusions exist, restore both backed-up volumes.

**Choix de la langue OCR · OCR language selection**

Depuis 0034, le responsable peut choisir **Automatique** sous **OCR et validation**. Le mode mixte reste le réglage initial. `tests/ocr_checks.py` vérifie sept scans, deux en français, deux en anglais, un mixte et deux courts, avec deux rotations. Sur le même Mac M5 Pro et le worker Linux ARM64 isolé, une exécution par mode donne les mesures suivantes. Les deux modes conservent les 154 caractères et les huit groupes numériques. Le p95 est le maximum sur ces sept observations. Sur un document réel, vérifier les chiffres avant publication.

From 0034, the owner can choose **Automatic** under **OCR and review**. Mixed recognition remains the default. `tests/ocr_checks.py` checks seven scans, two French, two English, one mixed and two short, with two rotations. On the same M5 Pro Mac and isolated Linux ARM64 worker, one pass in each mode gave the following measurements. Both modes preserve all 154 characters and eight numeric groups. The p95 is the maximum of these seven observations. Check numbers before publishing real content.

| Langues · Languages | p50 | p95 | Fichiers/s · Files/s | Pic du conteneur · Container peak |
| --- | ---: | ---: | ---: | ---: |
| 0033 · FR+EN | 269 ms | 499 ms | 3.14 | 131,358,720 B |
| 0034 · Automatique · Automatic | 323 ms | 552 ms | 2.73 | 131,395,584 B |

Sauvegarder les volumes ensemble avant `alembic upgrade head`. Le retour à 0033 impose la restauration en présence de lectures ou réglages automatiques. Back up both volumes together before `alembic upgrade head`. Returning to 0033 requires restoration when automatic readings or settings exist.

### Relire des pages · Reread pages

Avec 0035, ouvrez **À vérifier → Relire des pages** sur un PDF ou une image disposant d’un rapport complet. Cochez les pages, choisissez le mode et la langue, puis lancez la lecture. Dans les 24 h, rouvrez la revue et choisissez **Comparer les lectures**. Appliquer le texte aux pages sélectionnées laisse la version en revue. Validez séparément. `tests/test_recognitions.py` reproduit la reprise, la révocation, la concurrence et les défauts d’intégrité. `web/tests/reread.spec.ts` relit la page 3 du PDF avec Tesseract et vérifie la correction de « Annexe À » en « Annexe A » quand le moteur ajoute l’accent. Sauvegardez base et fichiers avant `alembic upgrade head`. Après la première demande, le retour à 0034 nécessite de restaurer les deux volumes.

With 0035, open **In review → Reread pages** on a PDF or image with a complete report. Select pages, mode and language, then start the reading. Within 24 hours, reopen review and choose **Compare readings**. Applying text to selected pages leaves the version in review. Approve separately. `tests/test_recognitions.py` covers resumption, revocation, concurrency and integrity failures. `web/tests/reread.spec.ts` rereads PDF page 3 with Tesseract and checks the correction from “Annexe À” to “Annexe A” when the engine adds an accent. Back up the database and files before `alembic upgrade head`. After the first request, returning to 0034 requires restoring both volumes.

Avec 0036, choisissez **Traitement → Corriger la transcription → Préparer la revue** sur la dernière version publiée d’un PDF ou d’une image avec un rapport complet. La commande réserve une copie de l’original, conserve corrections et exclusions et exige une autre validation. `tests/test_transcription_copy.py` vérifie le rejeu, la révocation, l’ancienne citation et la réutilisation des vecteurs. Sauvegardez les deux volumes avant `alembic upgrade head`. Après une copie, le retour à 0035 exige leur restauration conjointe.

With 0036, choose **Processing → Correct transcript → Prepare review** on the latest published version of a PDF or image with a complete report. This reserves a copy of the original, preserves corrections and exclusions and requires fresh approval. `tests/test_transcription_copy.py` covers replay, revocation, the previous citation and vector reuse. Back up both volumes before `alembic upgrade head`. After a copy, restore them together to return to 0035.

Avec 0037, ouvrez **Traitement → Relire des pages** sur un scan en échec avec un rapport complet et sans texte exploitable. Choisissez des pages non blanches puis comparez le texte à l’original. Seule une transcription utilisable et approuvée peut rejoindre la recherche. Vérifiez aussi l’expiration et le refus à vide avec `tests/test_empty_scan.py` dans `make check`.

With 0037, open **Processing → Reread pages** on a failed scan with a complete report and no usable text. Select nonblank pages and compare the result against the original. Only usable, approved text can enter search. Check expiry and rejection of empty submissions with `tests/test_empty_scan.py` in `make check`.

### Références et chiffres cités · References and figures

Pour un code isolé comme **P1**, cherchez le code seul. Les formes P10, REF_P1 et P1.5 restent distinctes. Une étiquette exacte seule permet de trouver une publication. Il faut une occurrence dans le titre, la section ou le passage pour soumettre une preuve au modèle. Une phrase comme « Quel délai pour P1 ? » conserve la recherche par sens. Vérifiez avec `tests/test_short_codes.py` et le scénario du dossier Opérations de `tests/test_folders.py`.

Search for a code such as **P1** on its own. P10, REF_P1 and P1.5 are separate codes. An exact tag alone can surface a publication. The title, section or passage must contain the code before the model receives evidence. A phrase such as “What is the response time for P1?” retains semantic search. Check `tests/test_short_codes.py` and the Operations folder scenario in `tests/test_folders.py`.

Depuis la migration 0016, la recherche tient compte du titre et de la section. Dans **Assistant**, saisissez le code complet, par exemple `REF-4260`, puis ouvrez la citation pour comparer le chiffre et son unité. Une recherche peut retourner des références proches. L’assistant s’abstient si une référence composée demandée manque dans les huit résultats admissibles. Vérifier `tests/test_relevance.py` et le scénario `probes.spec.ts`. Sur PostgreSQL 17, prévoir une fenêtre de maintenance avec espace libre pour la réécriture des colonnes générées et des index. Sauvegarder la base et les fichiers avant migration. Mettre à jour API et worker ensemble. Retour vers 0015 avec les écritures suspendues et les versions précédentes des services.

After migration 0016, search includes titles and sections. In **Assistant**, enter the full code, for example `REF-4260`, then open the citation to compare the figure and its unit. Search may return similar references. The assistant abstains if any requested compound reference is absent from the eight eligible results. Check `tests/test_relevance.py` and `probes.spec.ts`. On PostgreSQL 17, allow downtime and free space to rewrite the generated columns and indexes. Back up the database and files before migrating. Upgrade the API and worker together. Roll back to 0015 with writes suspended and the previous service versions.

### Word et Writer · Word and Writer

La migration 0056 relit les originaux DOCX et ODT prêts et retire les extractions impossibles à vérifier. Arrêtez les écritures, l’API et les workers. Sauvegardez les deux volumes et montez le volume privé avant la migration. Pour revenir à 0055a avec des documents concernés, restaurez les volumes appariés hors ligne. Contrôlez `tests/test_word_migration.py` avant de rouvrir les accès. Dans **Documents**, interrogez la sélection sur le délai P1 France, ouvrez la source puis **Voir la section**. Vérifiez le titre parent, le délai de 15 minutes et la note INC-0427. Pour `capture.docx` et `capture.odt`, ouvrez **Vérifier le texte** avec la validation des scans activée, puis **Relire des illustrations**. Contrôlez le passage 3 de la partie 2. Après publication, rouvrez la citation. Renvoyez les fichiers déjà traités pour obtenir les nouveaux repères. [Protocole Word et Writer](docs/validation/word-fr.md).

Migration 0056 reads ready DOCX and ODT originals again and withdraws unverifiable extracts. Stop writes, the API and workers. Back up both volumes and mount the private one before migrating. To return to 0055a with affected documents, restore the paired volumes offline. Check `tests/test_word_migration.py` before reopening access. In **Documents**, ask the selection about the P1 support delay for France, open the source then **View section**. Check the parent heading, the 15 minute response time and the INC-0427 note. For `capture.docx` and `capture.odt`, enable scan review, open **Review text**, then **Reread pictures**. Check passage 3 in part 2. Reopen the citation after publication. Upload a new version of earlier files for the new references. [Word and Writer procedure](docs/validation/word-en.md).

### RTF

La migration 0057 contrôle les anciens fichiers RTF et leurs pièces jointes selon la procédure hors ligne de 0056. Avec des données RTF, revenir en arrière impose de restaurer les deux volumes appariés. Dans **Documents**, vérifiez la section du délai France dans `support.rtf` et la zone citée dans `capture.rtf`. Préférez un PDF contrôlé pour les dessins flottants. [Vérifier le lecteur RTF](docs/validation/rtf-fr.md).

Migration 0057 checks older RTF files and attachments using the 0056 offline procedure. With RTF data, rollback requires restoring both paired volumes. In **Documents**, check the French response time section in `support.rtf` and the cited region in `capture.rtf`. Use a verified PDF for floating pictures. [Check the RTF reader](docs/validation/rtf-en.md).

### Word 97–2003 · DOC

La migration 0058 autorise les DOC binaires. Avant de partager un ancien fichier, retirez les révisions et les données privées ou utilisez **Aperçu seul**. Dans **Voir la section**, contrôlez le délai et la note du fichier `support.doc`. Dans **Vérifier le texte**, comparez le passage 3 de `capture.doc` à sa zone d’origine. Un DOC chiffré, avec macros ou dessins libres exige un nouvel export vérifié. Le retour à 0057 refuse toute version, pièce ou import DOC en attente. Restaurez alors la base et les originaux sauvegardés ensemble. [Procédure et comparaison](docs/validation/doc-fr.md).

Migration 0058 enables binary DOC. Before sharing an older file, remove revisions and private data or use **Preview only**. In **View section** check the delay and note from `support.doc`. In **Review text** compare passage 3 of `capture.doc` with its original region. Encrypted files, macros and free-floating drawings require a new verified export. Rolling back to 0057 refuses any DOC version, attachment or pending import. In that case restore the paired database and original file backups. [Procedure and comparison](docs/validation/doc-en.md).

### Apple Pages

Après migration 0059, importez un fichier Pages récent en un seul fichier, révisions acceptées ou refusées. Comparez les deux rubriques Escalade dans `support.pages` avec **Voir la section** et vérifiez la zone du passage 3 de `capture.pages`. Pour préserver les commentaires privés, choisissez **Aperçu seul** ou publiez un export expurgé. Le retour à 0058 refuse les versions, pièces et imports Pages en cours. Si nécessaire, restaurez les volumes appariés. [Procédure et limites](docs/validation/pages-fr.md).

After migration 0059, upload a modern single-file Pages document after accepting or rejecting its tracked changes. Compare the Escalade headings in `support.pages` with **View section** and check the region for passage 3 in `capture.pages`. To keep comments private, choose **Preview only** or share a redacted export. Rollback to 0058 refuses Pages versions, attachments and pending imports. If needed, restore the paired volumes. [Procedure and limits](docs/validation/pages-en.md).

### Colonnes et libellés PDF · PDF columns and labels

Pour contrôler les [schémas SVG](docs/validation/svg-fr.md), lancez `make check`. Dans `support.svg`, vérifiez les 15 minutes sur la forme `fr-escalation`. La lecture des libellés est native, l’aperçu est un PNG statique. Avant la migration hors ligne 0060, suspendre les écritures et les traitements, sauvegarder la base et les fichiers ensemble puis monter les originaux correspondants. Contrôler les retraits de XML, DITA, DITAMAP et de leurs pièces. Relire l’original, recréer un brouillon ou charger une nouvelle version. Le retour à 0059 exige l’absence de versions, de pièces et d’entrées SVG en attente ou préparées. Après usage, restaurer les deux volumes et images antérieures et isoler les anciennes lectures suspectes.

To verify [SVG diagrams](docs/validation/svg-en.md), run `make check`. In `support.svg` check 15 minutes on shape `fr-escalation`. Labels are native text and the preview is a static PNG. Before offline migration 0060 pause writes and processing, back up database and files together, then mount the matching originals. Check withdrawn XML, DITA, DITAMAP and related attachments. Read the original again, recreate a draft or upload a new version. Rollback to 0059 requires no SVG versions, attachments or waiting or staged entries. After use restore both volumes and previous images and isolate questionable older readings.

Les [deux encodages Draw.io](docs/validation/drawio-fr.md) doivent restituer la même forme `response` sur deux pages avec des valeurs différentes. Vérifier le passage 8 et la page 2 avec `make check`. Appliquer 0061 hors ligne selon la procédure de 0060 pour écarter les anciennes lectures XML de dessins. Une version, pièce ou entrée Draw.io en attente ou préparée bloque la descente. Après utilisation, restaurer les volumes appariés avec les images précédentes en isolant les lectures concernées.

The [two Draw.io encodings](docs/validation/drawio-en.md) must show the same `response` shape ID on two pages with different values. Check passage 8 and page 2 with `make check`. Apply 0061 offline as for 0060 to withdraw earlier XML readings of drawings. A Draw.io version, attachment or waiting or staged item prevents downgrade. After use restore paired volumes with the earlier images and isolate affected readings.

Pour [vérifier une boîte MBOX](docs/validation/mailbox-fr.md), importer `support.mbox` en aperçu seul et vérifier le message 2, la pièce 2 et le ticket INC-0427. Une boîte partage une audience et une version. Séparer les messages dont les droits diffèrent. Sauvegarder la base et les fichiers avant 0074.

Pour [vérifier le lecteur Outlook](docs/validation/outlook-parts-fr.md), importer `support.msg` en aperçu seul et vérifier la déclaration d’envoi, la pièce 2 et le ticket INC-0427. La migration 0073 retire les anciennes lectures MSG. Monter les originaux après sauvegarde et préparer leur nouvelle lecture.

Un courriel dont une pièce est écartée reste hors recherche jusqu’à validation, y compris dans un article. Examiner le numéro et le motif dans **Pièces écartées**. Vérifier les deux cas avec `tests/test_mail_approval.py`.

Pour [vérifier le lecteur de courriels](docs/validation/mail-parts-fr.md), importer `support.eml` en aperçu seul et retrouver la seconde pièce Délais.txt avec son numéro et la ligne 1. La migration 0072 retire les anciennes lectures EML sans identité de partie. Sauvegarder la base et les fichiers ensemble, monter les originaux et préparer les nouvelles lectures avant la mise à niveau.

Pour vérifier les renvois DITA, exécuter `python -m tests.corpus` avec un `FILES_DIR` temporaire. Importer `dita.zip` en aperçu seul et comparer le passage 6 de Guide au sujet support. Vérifier le retrait des renvois après remplacement avec `tests/test_dita_links.py`. Appliquer 0071 hors ligne après sauvegarde. Réimporter ensemble les sujets et cartes plus anciens pour activer les renvois.

Pour les [sujets et cartes DITA](docs/validation/dita-sections-fr.md), contrôler l’identifiant, le numéro d’étape et les lignes du bloc. La migration 0070 retire les anciennes lectures incertaines. Sauvegarder la base et les fichiers ensemble et monter les originaux avant la migration.

Pour les [éléments XML](docs/validation/xml-elements-fr.md), contrôler la position de chaque nom dans son parent et les lignes de l’original. La migration 0069 retire les anciens extraits dont les titres et les éléments masqués ne peuvent être vérifiés. Sauvegarder base et fichiers ensemble, puis contrôler les originaux et les pièces jointes avant la reprise.

Pour les [fichiers de code](docs/validation/source-code-fr.md), contrôler les lignes et le nom de la déclaration. Expurger les secrets avant l’import. La migration 0068 retire les anciens extraits pouvant contenir des commentaires. Sauvegarder la base et les fichiers ensemble, puis vérifier les originaux avant la réouverture.

Pour les [journaux texte](docs/validation/log-events-fr.md), comparez les tickets et leurs lignes physiques. Utilisez un export expurgé sans codes de terminal. Le profil de lecture change sans migration après 0067. Conserver les volumes appariés et les images précédentes pour un retour hors ligne.

Les [valeurs structurées](docs/validation/data-values-fr.md) conservent le chemin de la clé, les indices et les lignes du fichier. Retirer les secrets avant l’import dans tous les modes. Pour 0067, arrêter les écritures et les services, sauvegarder les volumes ensemble et monter les originaux. Vérifier les retraits de configurations et de JSON incertains. Restaurer les volumes appariés et les images précédentes hors ligne pour revenir à 0066 si des versions, pièces ou entrées en attente subsistent.

Les [procédures AsciiDoc et reStructuredText](docs/validation/handbooks-fr.md) conservent leurs titres, lignes et cellules simples en lecture statique. Pour 0066, suspendre les écritures, l’API et les workers. Sauvegarder base et fichiers ensemble, monter les originaux correspondants et vérifier les anciens aperçus retirés. Si des versions, pièces ou imports en attente de ces formats subsistent, restaurer cette sauvegarde avec les images précédentes pour revenir à 0065.

Les [pages HTML, HTM, XHTML et livres EPUB](docs/validation/web-fr.md) conservent leurs lignes et blocs. Dans un livre, vérifier aussi le chapitre. Pour 0065, arrêter les écritures, l’API et les workers puis sauvegarder base et fichiers ensemble. Monter les originaux correspondants. Contrôler les retraits des anciens aperçus, les pièces et les historiques avant réouverture. Si des versions, pièces ou imports en attente de ces formats subsistent, restaurer cette sauvegarde avec les images précédentes pour revenir à 0064.

Un [fichier Markdown](docs/validation/markdown-fr.md) conserve ses repères de bloc, de cellule et de ligne. Pour 0064, arrêter les écritures, l’API et les workers et sauvegarder base et fichiers ensemble. Monter les originaux correspondants. Contrôler les retraits des anciens aperçus et les pièces de brouillon avant réouverture. Si des fichiers .md importés, des pièces ou des entrées en attente subsistent, restaurer cette sauvegarde avec les images précédentes pour revenir à 0063.

Pour un [texte brut](docs/validation/text-fr.md), vérifier le chemin et les lignes du bloc cité dans la même version. Les titres explicitement soulignés distinguent les chapitres homonymes. Importer à nouveau les anciens fichiers pour ajouter les repères. Aucun changement de schéma après 0063.

Pour une [source LaTeX](docs/validation/latex-fr.md), importer le document autonome et vérifier les lignes du bloc cité. Choisir **Aperçu seul** si le fichier contient des commentaires privés. Avant 0063, arrêter API et workers et sauvegarder base et fichiers ensemble. Une version, pièce ou entrée .tex ou .latex en attente bloque le retour à 0062. Après utilisation, restaurer cette sauvegarde avec les images précédentes.

Pour un [dessin Visio](docs/validation/visio-fr.md), contrôler la page et la forme dans l’aperçu PNG. Conserver les valeurs des formules dans le VSDX. Exporter les tracés complexes en PDF. Avant 0062, arrêter API et workers et sauvegarder base et fichiers ensemble. Un VSDX conservé ou en attente bloque le retour à 0061. Après utilisation, restaurer cette sauvegarde avec les images précédentes.

Pour vérifier les [tarifs numérisés](docs/validation/pdf-scans-fr.md), lancez `make check`. Dans `scan-tables.pdf`, vérifiez les deux pages, les alertes et la cellule B2 du tableau 2 en page 2 avant et après validation. Les guides couvrent la correction des libellés et la relecture privée. Alignez API et workers et sauvegardez base et fichiers ensemble avant mise à jour.

To [check an MBOX mailbox](docs/validation/mailbox-en.md), upload `support.mbox` in preview-only mode and verify message 2, attachment 2 and ticket INC-0427. A mailbox shares one audience and version. Split messages when permissions differ. Back up the database and files before 0074.

To [check the Outlook reader](docs/validation/outlook-parts-en.md), upload `support.msg` in preview-only mode and verify the declared sending time, attachment 2 and ticket INC-0427. Migration 0073 withdraws previous MSG readings. Mount the originals after backup and plan reprocessing.

A message with a skipped attachment stays out of search until approved, including inside an article. Check the number and reason under **Skipped attachments**. Test both cases with `tests/test_mail_approval.py`.

To [check the email reader](docs/validation/mail-parts-en.md), upload `support.eml` in preview-only mode and verify line 1 in the second Délais.txt attachment. Migration 0072 withdraws earlier EML readings without part identity. Back up the database and files together, mount the originals and plan reprocessing before the upgrade.

To test DITA references run `python -m tests.corpus` with a temporary `FILES_DIR`. Import `dita.zip` in preview-only mode and compare passage 6 of Guide to topic support. Check withdrawal after replacement with `tests/test_dita_links.py`. Apply 0071 offline after backup. Import earlier topics and maps together again to enable references.

For [DITA topics and maps](docs/validation/dita-sections-en.md), check the identifier, step number and block lines. Migration 0070 withdraws uncertain earlier readings. Back up files and database together and mount originals before migration.

For [XML elements](docs/validation/xml-elements-en.md), check the position of each name within its parent and the original lines. Migration 0069 withdraws older excerpts whose headings and hidden elements cannot be verified. Back up files and database together and check originals and attachments before resuming.

For [source files](docs/validation/source-code-en.md), check the lines and declaration name. Redact secrets before import. Migration 0068 withdraws old excerpts that might contain comments. Back up files and database together and check originals before reopening.

For [plain text logs](docs/validation/log-events-en.md), compare tickets and physical lines. Use a redacted export without terminal codes. The reader profile changes without a migration after 0067. Keep the matching volumes and previous images for offline rollback.

[Structured values](docs/validation/data-values-en.md) retain key paths, indices and physical lines. Remove secrets before import in all modes. For 0067 stop writes and services, back up both volumes together and mount the originals. Check withdrawn configurations and uncertain JSON readings. Restore the matching volumes and previous images offline to return to 0066 if versions, attachments or pending entries remain.

The [AsciiDoc and reStructuredText readers](docs/validation/handbooks-en.md) retain headings, lines and simple cells in a static reading. For 0066 stop writes, the API and workers. Back up the database and files together, mount the matching originals and check withdrawn previews. If versions, attachments or pending imports of these formats remain, restore that backup with the previous images to return to 0065.

Imported [HTML, HTM and XHTML pages and EPUB books](docs/validation/web-en.md) retain lines and blocks. For books check the chapter too. For 0065 stop writes, the API and workers, then back up the database and files together. Mount the matching originals. Check withdrawn previews, attachments and history before reopening access. If versions, attachments or pending imports of these formats remain, restore that backup with the previous images to return to 0064.

An imported [Markdown file](docs/validation/markdown-en.md) retains its block, cell and line references. For 0064 stop writes, the API and workers and back up the database and files together. Mount matching originals. Check withdrawn previews and draft attachments before reopening access. If imported .md files, attachments or pending entries remain, restore that backup with the previous images to return to 0063.

For a [plain text source](docs/validation/text-en.md), check the path and lines of the cited block in the same version. Explicitly underlined headings distinguish chapters with matching subheadings. Upload older files again to add line numbers. No schema change after 0063.

For a [LaTeX source](docs/validation/latex-en.md), upload a standalone document and check the lines of the cited block. Choose **Preview only** for files with private comments. Before 0063, stop API and workers and back up the database and files together. Any .tex or .latex version, attachment or pending import blocks rollback to 0062. After use, restore that backup with the previous images.

For a [Visio drawing](docs/validation/visio-en.md), check the page and shape in the PNG preview. Keep stored formula values in the VSDX. Export complex paths as PDF. Before 0062, stop API and workers and back up the database and files together. A retained or pending VSDX blocks rollback to 0061. After use, restore that backup with the previous images.

To verify [scanned prices](docs/validation/pdf-scans-en.md), run `make check`. In `scan-tables.pdf`, check both pages, alerts and cell B2 in table 2 on page 2 before and after approval. The guides cover label corrections and private review copies. Align API and worker versions and back up the database and files together before updating.

Pour vérifier un [formulaire PDF](docs/validation/pdf-fields-fr.md), lancez `make check`. Dans `fields.pdf`, la page 2 associe le délai P1 France à 15 minutes. Vérifiez la zone, le choix Pro et la case cochée. Choisissez **Aperçu seul** si le fichier contient des champs privés.

To check a [PDF form](docs/validation/pdf-fields-en.md), run `make check`. In `fields.pdf`, page 2 pairs the French P1 response time with 15 minutes. Check the region, the Pro option and the selected checkbox. Use **Preview only** for files with private fields.

Pour vérifier la ligne d’un [tarif PDF](docs/validation/pdf-tables-fr.md), lancez `make check`. Dans `tables.pdf`, comparez les quatre cellules B2. Le tarif Pro France 2026 doit ouvrir la page 2, le tableau 2 et la ligne A2:C2 avec 149 € HT.

To check the row of a [PDF price](docs/validation/pdf-tables-en.md), run `make check`. In `tables.pdf`, compare the four B2 cells. The 2026 Pro France price should open page 2, table 2 and row A2:C2 with 149 € HT.

Pour contrôler deux procédures côte à côte dans un PDF ou PDF/A, relancez `make check`. Ouvrez la citation française de [Permanence Atlas](docs/validation/columns-fr.md). Vérifiez la page 2, le libellé A-12 et la colonne 2. L’index existant garde ses anciens repères. Pour bénéficier de cette lecture, envoyez une nouvelle version. Aucune migration après 0059 pour ce changement.

To check side-by-side procedures in a PDF or PDF/A, run `make check`. Open the French procedure citation from [Permanence Atlas](docs/validation/columns-en.md). Check page 2, label A-12 and column 2. Existing indexes keep their previous locations. Upload a new version to use the new reading order. This change requires no migration beyond 0059.

### Présentations et tableurs · Presentations and spreadsheets

**Keynote · 0054.** Pour une capture PNG ou JPEG, contrôler la zone sur la diapositive citée. Exécuter `make measure-presentations` pour vérifier les quatre formats de présentation. Pour un fichier KEY en un seul paquet iWork, contrôler la diapositive, le bloc et la cellule. Choisir **Aperçu seul** pour empêcher le téléchargement du fichier qui contient encore les notes. Sauvegarder la base et les fichiers avant migration. Le retour à 0053 refuse les versions, pièces ou imports en attente au format KEY. [Exemple, mesures et limites](docs/validation/keynote-fr.md).

**Keynote · 0054.** For a PNG or JPEG screenshot, check the region on the cited slide. Run `make measure-presentations` to verify the four slide formats. For a single-file iWork presentation, check the slide, block and cell. Choose **Preview only** to keep readers from downloading a file that still contains notes. Back up the database and files before migrating. Downgrading to 0053 refuses KEY versions, attachments or pending imports. [Example, measurements and limitations](docs/validation/keynote-en.md).

Sur un fichier PPTX, ODP, PPT ou KEY avec capture intégrée, **Vérifier le texte** puis **Zone d’origine** permet de comparer la ligne avec son emplacement. Le rapport suit les diapositives physiques. Les liens externes et transformations d’image incompatibles exigent un export sûr. Choisir **Aperçu seul** si l’original contient des notes ou des zones sensibles. Appliquer 0055a et mettre à jour API et worker ensemble. Vérifier aussi la copie de relecture après publication. Une copie Office ou une revue Office vide bloque le retour à 0055. Importer à nouveau les anciens fichiers à relire. Pour revenir aux anciens lecteurs après traitement, restaurer la base et le volume de fichiers sauvegardés avant mise à jour.

For a PPTX, ODP, PPT or KEY file with an embedded screenshot, use **Review text** and **Original region** to compare the line with its location. The report follows physical slides. External links and unsupported picture transformations require a safe export. Choose **Preview only** for originals containing private notes or sensitive areas. Apply 0055a and update API and worker together. Check the review copy after publication. An Office copy or empty Office review blocks rollback to 0055. Upload earlier files again to read their pictures. To return to older readers after processing, restore the database and file volume backed up before the update.

Avec `make check`, `tests/slide_capture.py` insère la même image dans les présentations Atlas PPTX et ODP. Le rendu Impress du fichier ODP a aussi été contrôlé dans LibreOffice avec un profil jetable. Les chiffres 999 hors du recadrage et 777 sous un cache ne doivent apparaître ni dans le contexte ni dans l’aperçu. Le délai P1 est le premier résultat lexical et hybride dans les deux langues, contre aucun passage attendu parmi les cinq premiers avant lecture des images. Sur Mac M5 Pro, worker arm64 4 processeurs virtuels, Tesseract français et anglais lit la première diapositive en 310 ms pour PPTX et 312 ms pour ODP, sous-processus inclus, sur une exécution de chaque format. Le test Playwright vérifie la zone du bloc 2 et le retrait des droits. Cette mesure porte sur une image synthétique nette.

During `make check`, `tests/slide_capture.py` inserts the same picture into both Atlas presentations, PPTX and ODP. The ODP slide was also visually checked in LibreOffice Impress using a disposable profile. The cropped number 999 and covered number 777 must stay out of both model context and preview. P1 response time ranks first in lexical and hybrid search in both languages. Before image reading there was no expected passage among the first five. On an M5 Pro Mac with a 4-vCPU arm64 worker, French and English Tesseract read the first slide in 310 ms for PPTX and 312 ms for ODP, including subprocess startup, in one run per format. Playwright verifies the region in block 2 and revocation. This measurement uses a clean synthetic image.

**PowerPoint 97–2003 · 0053.** Sauvegarder ensemble la base et les originaux avant migration. Le retour à 0052 refuse les versions, pièces ou imports en attente et préparés au format PPT. Dans ce cas restaurer les deux sauvegardes. Dans **Importer**, choisir **Aperçu seul** pour un diaporama contenant des notes ou des éditions privées. Les captures PPT doivent être des images PNG ou JPEG intégrées. Vérifier la [capture sur la diapositive 1 et les tableaux sur la diapositive 3](docs/validation/ppt-fr.md) avec `make check`.

**PowerPoint 97–2003 · 0053.** Back up the database and originals together before migration. Downgrading to 0052 refuses PPT versions, attachments and pending or staged imports. Restore both backups in that case. In **Upload**, choose **Preview only** for a deck with private notes or previous edits. PPT pictures must be embedded PNG or JPEG files. Check [the picture on slide 1 and both tables on slide 3](docs/validation/ppt-en.md) with `make check`.

**Migration 0052.** Avant la mise à niveau, arrêter les écritures, sauvegarder les deux volumes et recenser les ODP et PPTX, y compris les pièces jointes. Une diapositive masquée par style ou une colonne de largeur nulle pouvait entrer dans les réponses. Les anciennes extractions concernées sont retirées. Dans **Versions**, choisir **Relire l’original** ou remplacer le fichier. Pour un article, vérifier les pièces depuis le brouillon de l’auteur et republier. Le retour à 0051 exige l’absence de données de présentation. Sinon restaurer hors ligne. Ne jamais réexposer les anciennes extractions.

**Migration 0052.** Before upgrading, stop writes, back up both volumes and inventory ODP and PPTX files including attachments. A slide hidden by style or a zero-width column could appear in answers. Affected old extracts are withdrawn. In **Versions**, choose **Read original again** or replace the file. For articles, check attachments from the author’s draft and publish again. Rolling back to 0051 requires no presentation data. Otherwise restore offline. Never expose the old extracts again.

Dans les présentations PPTX et ODP, la cellule B2 du bloc 3 de la diapositive 3 est distincte de celle du bloc 2. Sur les quatre cas FR/EN de `tests/test_presentations.py`, la proportion de cellules attendues dans les cinq premiers résultats passe de 0/4 à 4/4 en lexical et hybride. Les deux fichiers réels de test sont générés avec LibreOffice depuis `docs/validation/fixtures/make_slides.py`. Les notes privées et diapositives masquées ne sont pas citées. Voir [ordre des formes](https://learn.microsoft.com/en-us/dotnet/api/documentformat.openxml.presentation.shapetree) et [OpenDocument](https://docs.oasis-open.org/office/OpenDocument/v1.3/os/part3-schema/OpenDocument-v1.3-os-part3-schema.html).

In PPTX and ODP decks, B2 in block 3 on slide 3 is distinct from B2 in block 2. Across four French and English cases in `tests/test_presentations.py`, expected cells in the top five improve from 0/4 to 4/4 in lexical and hybrid search. Both actual test files are generated with LibreOffice from `docs/validation/fixtures/make_slides.py`. Private speaker notes and hidden slides are excluded from citations. See [shape order](https://learn.microsoft.com/en-us/dotnet/api/documentformat.openxml.presentation.shapetree) and [OpenDocument](https://docs.oasis-open.org/office/OpenDocument/v1.3/os/part3-schema/OpenDocument-v1.3-os-part3-schema.html).

La migration 0051 autorise les tableaux Numbers récents en fichier unique. Précisez le tableau dans la question, puis vérifiez la feuille, le tableau et l’adresse de la citation avant de choisir **Voir la ligne**. La colonne masquée reste dans l’original. Si nécessaire, utilisez **Aperçu seul** ou publiez un export expurgé. [Mesures et limites Numbers](docs/validation/numbers-fr.md).

Migration 0051 enables modern single-file Numbers tables. Include the table name in your question and check the sheet, table and address in the citation before choosing **View row**. Hidden columns are still present in the original. Use **Preview only** or share a redacted export if needed. [Numbers measurements and limitations](docs/validation/numbers-en.md).

La migration 0050 autorise XLSB. La lecture isolée garde les résultats enregistrés, les en-têtes et les adresses. Vérifiez le format dans **Importer** et préférez **Aperçu seul** si l’original contient des données masquées. [Mesures et limites XLSB](docs/validation/xlsb-fr.md).

Migration 0050 enables XLSB. The isolated reader preserves saved results, headers and addresses. Check the format in **Upload** and choose **Preview only** for originals containing hidden data. [XLSB measurements and limitations](docs/validation/xlsb-en.md).

Le diagnostic d’une version Numbers, XLSX, XLSB, XLS ou ODS signale les erreurs de cellule explicites. En Numbers, XLSX et ODS, il repère aussi les formules sans résultat lisible. Dans **Traitement**, consultez les 20 premières adresses concernées. Le moteur ne calcule aucune formule. Si aucune valeur n’est exploitable (`unresolved_cells`), remplacez le fichier par un export contenant les valeurs vérifiées.

The version diagnostic for Numbers, XLSX, XLSB, XLS or ODS reports explicit cell errors. For Numbers, XLSX and ODS it also detects formulas without readable results. In **Processing**, check the first 20 affected addresses. The engine never evaluates formulas. If no value can be used (`unresolved_cells`), replace the file with an export containing verified values.

Une citation de cellule propose **Voir la ligne** pour contrôler l’offre, la date et la devise sans ouvrir l’original. Sur les questions française et anglaise de `tests/test_sheet_context.py`, le montant complet de Tarifs 2026!D12 passe de 0/2 à 2/2 dans les cinq premiers résultats lexicaux et hybrides. La cellule passe des rangs 4 et 2 en lexical, 5 et 4 en hybride au premier rang pour les deux langues. Le corpus de référence reste à 5/6 et 6/6. Les quatre parcours navigateur utilisent aussi MiniLM local sur CPU lors de l’essai séparé avec génération déterministe.

A cell citation offers **View row** to verify the plan, date and currency without opening the original. For the French and English questions in `tests/test_sheet_context.py`, the complete price at Tarifs 2026!D12 goes from 0/2 to 2/2 in the lexical and hybrid top five. The cell moves from ranks 4 and 2 in lexical search and 5 and 4 in hybrid search to first in both languages. The reference corpus stays at 5/6 and 6/6. A separate run of the four browser scenarios uses local MiniLM on CPU with deterministic generation.

`make measure-sheets` · Mac Apple M5 Pro, 64 GiB, Docker arm64, 4 vCPU, 8 308 359 168 B · Numbers, XLSX, XLSB, XLS, ODS, CSV, TSV × 5 · 35/35 repères et valeurs exacts / exact locations and values · p50 182.7 ms · p95 208.3 ms · 5.39 fichiers/s / files/s · CPU 6.511 s · pic mémoire / peak 126 300 160 B. Extraction seule des petits fichiers synthétiques, hors indexation et génération. Small synthetic files, extraction only, excluding indexing and generation.

La migration 0017 permet l’import XLS binaire. Les nouveaux imports XLSX et XLS conservent les dates, taux, monnaies explicites et formats usuels de codes à zéros initiaux. Pour actualiser une ancienne extraction, remplacer le classeur par une version recalculée et vérifier la cellule citée. `xlrd` lit les valeurs binaires en mémoire dans le parseur isolé. `xlwt` produit uniquement les exemples fictifs des tests. Avant migration, sauvegarder la base et les fichiers. Mettre à niveau l’API et le worker ensemble. Le retour vers 0016 exige l’absence de versions XLS et d’import en attente de ce type. Sinon restaurer la sauvegarde dans un environnement isolé.

Migration 0017 enables binary XLS uploads. New XLSX and XLS imports retain dates, percentages, explicit currencies and common leading-zero code formats. To refresh older extractions, replace the workbook with a recalculated version and verify the cited cell. `xlrd` reads binary values in memory in the isolated parser. `xlwt` only produces synthetic test files. Back up the database and files before migrating. Upgrade the API and worker together. Rolling back to 0016 requires no XLS versions or outstanding XLS imports. Otherwise restore the backup in isolation.

### Manuels et messages · Manuals and messages

La migration 0018 ajoute EPUB, XHTML, MSG et RTF. Le lecteur DITA accepte les déclarations publiques OASIS usuelles et garde les étapes et blocs de code. Les textes UTF-16 et UTF-32 nécessitent une marque d’ordre des octets. Depuis 0073, le lecteur MSG vérifie aussi les pièces par valeur. Sauf en aperçu seul, un lecteur autorisé peut télécharger l’original. Avant migration, sauvegarder base et fichiers et suspendre les écritures. Mettre à jour API et worker ensemble. Le retour vers 0017 est bloqué si une version ou un import en cours utilise une nouvelle extension. Restaurer alors la sauvegarde sur une instance isolée.

Migration 0018 adds EPUB, XHTML, MSG and RTF. DITA topics accept common OASIS public declarations and retain steps and code blocks. UTF-16 and UTF-32 text require a byte-order mark. Starting with 0073, the MSG reader also checks attachments stored by value. Authorized readers can download the original unless the file is preview only. Back up the database and files and suspend writes before migration. Upgrade the API and worker together. Rollback to 0017 is blocked if a version or ongoing import uses a new extension. In that case restore the backup on an isolated instance.

### Compatibilité et recette · Compatibility and acceptance

Les [douze critères V2](docs/validation/v2-fr.md) donnent les sources attendues, les périmètres et les cas qui bloquent la livraison. Garder les [mesures par format](docs/validation/format-evidence-fr.md) séparées de la [comparaison V1/V2](docs/validation/reference-search-fr.md). Pour un courrier, vérifier le numéro du message et de la pièce citée, même quand les noms de fichiers sont identiques.

The [twelve V2 criteria](docs/validation/v2-en.md) list expected sources, scopes and release blockers. Keep [format measurements](docs/validation/format-evidence-en.md) separate from the [V1/V2 comparison](docs/validation/reference-search-en.md). For mail, check the message and attachment numbers even when filenames are identical.

[Douze contrôles de recette](docs/validation/acceptance-fr.md) relient chaque parcours à l’aide, à l’API et aux tests serveur et navigateur. Exécuter `make install` et `make check` sur un clone avec historique. La comparaison lit les contrats JSON à la révision `dd68192247b986197e18221edb157b23ea82455b` avec Git. En cas de clone superficiel, récupérer l’historique avant le contrôle. L’API 1.3 conserve les chemins et les requêtes de la version 1.2. `make check` génère un client TypeScript depuis le contrat publié et l’exécute sur un TXT, un XLSX et un scan à valider. Les clients actuels lisent `latest.details ?? latest` et demandent le fichier source avec `?original=true`. Un ancien client reçoit les passages UTF-8 pour les formats ajoutés après la V1. Ne jamais ignorer une restriction inconnue pour relancer une question.

[Twelve acceptance checks](docs/validation/acceptance-en.md) connect each workflow with help, API, server and browser tests. Run `make install` and `make check` in a clone with history. The check reads JSON contracts at revision `dd68192247b986197e18221edb157b23ea82455b` using Git. Fetch history before running the check on a shallow clone. API 1.3 retains the paths and requests from version 1.2. `make check` generates a TypeScript client from the released contract and runs it against a TXT file, an XLSX workbook and a scan awaiting review. Current clients read `latest.details ?? latest` and request the source file with `?original=true`. Older clients get UTF-8 passages for formats added after V1. Never discard unknown restrictions to retry a question.

Le [corpus Atlas](tests/test_atlas_matrix.py) de `make check` relie les six publications aux droits et au contexte envoyé au modèle. Contrôlez les ensembles A/B/C/E, B/C et C, puis la question témoin de 15 à 25 minutes. Les refus couvrent aussi un ZIP de deux entrées pour un plafond de un, un faux fichier texte et une citation inventée.

The [Atlas corpus](tests/test_atlas_matrix.py) in `make check` ties six publications to access rights and the model context. Verify the A/B/C/E, B/C and C sets and the test question as the delay changes from 15 to 25 minutes. Denials also cover a two-entry ZIP with a one-file limit, a disguised text upload and a fabricated citation.

### Valeurs sur une même ligne · Values on the same line

Si une procédure donne plusieurs délais, demandez la priorité précise et comparez la réponse à l’entrée correspondante dans la citation. Une association ambiguë peut conduire à une abstention. Contrôler les cas français et anglais dans `tests/test_evidence.py`. Seules les nouvelles réponses sont concernées.

When a procedure lists multiple response times, ask for a specific priority and compare the answer with the corresponding entry in the citation. An ambiguous association can result in abstention. Check French and English cases in `tests/test_evidence.py`. Only new answers are affected.

### Vérification par format · Checking each format

Après `make install`, libérez les ports 55484 et 18521. Sur une machine de test avec Docker et cgroup v2, lancez `make measure-formats` puis `REFERENCE_PROFILE=minilm make measure-formats`. Le [bilan par famille](docs/validation/format-evidence-fr.md) distingue les 71 extensions de documents, les archives et les articles. La CI exécute la vérification des extensions avec les vecteurs de test, les vrais lecteurs et Tesseract.

After `make install`, free ports 55484 and 18521. On a test host with Docker and cgroup v2, run `make measure-formats` followed by `REFERENCE_PROFILE=minilm make measure-formats`. The [family report](docs/validation/format-evidence-en.md) distinguishes the 71 document suffixes, archives and articles. CI runs the extension checks with test vectors, real readers and Tesseract.

### Classement des cellules · Ranking cells

Pour retrouver un montant, précisez le nom du produit, l’année et le libellé de la colonne. L’encadré de source conserve le texte du fichier. Consultez le [contrôle sur 42 colonnes](docs/validation/bilingual-cells-fr.md) et lancez `make check`. Aucune migration ni réindexation. Rejouez les questions témoins après changement de version.

To find an amount, specify the product name, year and column heading. Source details preserve the original wording. See the [42-column checks](docs/validation/bilingual-cells-en.md) and run `make check`. No migration or reindexing is needed. Rerun saved checks after an upgrade.

### Corpus de recherche V1 · V1 retrieval corpus

Après `make install`, sur un clone complet avec Docker, lancez `make measure-reference` puis, pour MiniLM quantifié sur CPU, `REFERENCE_PROFILE=minilm make measure-reference`. Chaque révision migre sa base jetable sur le port local 55484. Dans les résultats V2, distinguez les huit textes historiques et le dossier mixte de 262 passages. Le second contrôle compare les rangs aux mêmes données avec toutes les règles de classement actives. Les [résultats par question](docs/validation/reference-search-fr.md) détaillent le Recall@5, les citations, les refus et les temps. La CI utilise la génération et les vecteurs de test sur la révision courante.

After `make install`, in a full clone with Docker, run `make measure-reference` and then `REFERENCE_PROFILE=minilm make measure-reference` for quantized MiniLM on CPU. Each revision migrates a disposable database on local port 55484. The V2 results distinguish the eight historical texts from a mixed folder with 262 passages. The latter check compares ranks on the same data with all ranking rules enabled. The [per-question results](docs/validation/reference-search-en.md) cover Recall@5, citations, denials and timings. CI runs test generation and vectors against the current revision.

Pour vérifier la compatibilité des vecteurs de MiniLM, exécutez `bash scripts/local-model.sh` puis `MODEL_DIR="$PWD/.local/minilm" .venv/bin/python -m tests.measure_vocabulary`. Comparez les deux empreintes sur la même machine. Le vocabulaire commun aux calculs et au découpage ne nécessite aucune réindexation.

To check MiniLM vector compatibility, run `bash scripts/local-model.sh` and then `MODEL_DIR="$PWD/.local/minilm" .venv/bin/python -m tests.measure_vocabulary`. Compare both fingerprints on the same host. Sharing a vocabulary for inference and segmentation requires no reindexing.

### Sélection entre pages · Selection across pages

Dans Documents, cochez des lignes sur plusieurs pages puis ouvrez **Vérifier la sélection** avant l’action groupée. La limite est de 50 choix. Un changement de vue remet les choix à zéro. Le guide `/aide?lang=fr#library-pages` et le scénario [Playwright](web/tests/library-pages.spec.ts) montrent le retrait d’une ligne et la vérification des accès.

In Documents, check rows across pages and open **Review selection** before a group action. The limit is 50 choices. Changing views clears the choices. See `/aide?lang=en#library-pages` and the [Playwright scenario](web/tests/library-pages.spec.ts) for removing one row and checking access.

### Vocabulaire local · Local vocabulary

Sur un PDF étiqueté, vérifiez le numéro de page de la citation. Le classement peut privilégier le contenu suivant une brève couverture. Les [mesures de référence](docs/validation/tagged-search-fr.md) distinguent le comportement avec MiniLM de celui des modèles de test.

For tagged PDFs, check the page number in the citation. Ranking may prefer content following a short cover. The [reference measurements](docs/validation/tagged-search-en.md) distinguish MiniLM from test models.

Avec la migration 0019, une étiquette complète trouvée dans une question contribue au classement d’un passage par publication autorisée. Un contributeur peut étiqueter les procédures P1 avec `urgent` dans son équipe sans imposer cette correspondance ailleurs. Les étiquettes ne servent jamais de texte cité. Une modification effective relance les questions témoins de cette publication et peut entraîner des appels d’embedding. Après sauvegarde, appliquer Alembic et mettre à niveau l’API et le worker ensemble. Le retour par `alembic downgrade 0018` puis restauration des images précédentes conserve les étiquettes.

With migration 0019, a complete tag in a question contributes to the rank of one passage per authorized publication. Contributors can tag their team’s P1 procedures with `urgent` without imposing this association elsewhere. Tags are never citation text. Actual changes rerun the source’s saved checks and can incur embedding calls. After backup, run Alembic and upgrade the API and worker together. Roll back with `alembic downgrade 0018` and restore both previous images. Tags remain intact.
