# Recette du pilote / Pilot verification

[Les 30 capacités et leurs limites / All 30 capabilities and remaining work](https://github.com/ThibaultLeveau/corporate-rag-platform/issues/363)

## Méthode / Method

Sur un Mac arm64, utiliser une pile jetable. Le simulateur HTTP en boucle locale utilise des données fictives. Les règles ACL natives, le formulaire, le Workspace et l’installation sur ServiceNow restent à vérifier. Le paquet n’a reçu aucune certification de compatibilité. Les tests de la file utilisent des doublures des objets Glide.

Use a disposable stack on an arm64 Mac. The loopback HTTP simulator uses synthetic data. Native ACLs, the form, Workspace and installation on ServiceNow still need verification. The package has no release certification. Queue tests use Glide test doubles.

```sh
make install
make check
make measure-servicenow
```

| Scénario / Scenario | Vérification réalisée | Evidence and limits |
| --- | --- | --- |
| 01 | Catalogue, choix des trois usages, brouillon et refus de gestion. | Playwright in FR/EN and owner API tests. |
| 02 | VPN 809, PDF et article. Preuves différentes pour deux lecteurs. | Simulated return, Documents and Assistant. Native display pending. |
| 03 | Génération interdite pendant la recherche. | The test fails on any generation call. |
| 04 | Deux organisations, deux instances et fichier interdit à un lecteur. | Six reviewed publication types and category ancestry. Check native sibling teams and block criteria on the target. |
| 05 | Six sources hors profil, deux modes de classement, numéro KB. | Ranking and direct access covered by Python tests. |
| 06 | Révocation entre récupération et affichage puis pendant la génération, contenu modifié et historique masqué. | Live permission checks. Native user criteria changes pending. |
| 07 | Profil falsifié, état OAuth réutilisé, sujet absent et clone refusés. | Server credentials cannot set the reader identity. |
| 08 | Remplacement de 15 par 5 minutes, traduction EN, refus de langue divergente, expiration, brouillon refusé et retrait. | Check native release families and date boundaries before enabling. |
| 09 | Deux scans successifs, OCR réel de la page 2, refus au second lecteur, masquage puis purge ciblée après simulation. | Real worker OCR in the isolated benchmark. Native file APIs still need validation. |
| 10 | Inventaire sur 1 250 pages à horodatage égal et seconde lecture inchangée. | UTC overlap, empty intermediate page, repeated and expired hints, clock drift and bounded scans. Native changes still need verification. |
| 11 | Échec de persistance, reprise et erreurs 401, 403, 404, 429 et 503. | Empty inventory hides copies. No bulk deletion on remote failure. |
| 12 | File privée, notification directe, annulation, double remise et expiration. | Local protocol and JavaScript tests. No native round trip yet. |
| 13 | HTML actif exclu, illustration distante ignorée, résumé expurgé. | Check native field and attachment ACLs on the target. |
| 14 | Fast, Auto, Deep Think, annulation, abstention, profil interdit, retour à usage unique et séparation des sessions. | A cancelled request cannot start a second call. No shared history or web search. |
| 15 | Purge concurrente avec lecture, conservation de la deuxième connexion, contrôle des fichiers. | PostgreSQL, disk and delayed-worker tests. |
| 16 | Schéma vide et mise à niveau 0094 → 0095 → 0096, retour arrière protégé, rotation et version refusée. | Test actual scoped application upgrade on the target. |

## Mesures locales / Local measurements

Le worker a parcouru 10 000 articles FR/EN et 1 000 PDF sur 1 250 pages. Le test avance l’échéance entre les pages et mesure le débit jusqu’à la file durable PostgreSQL. Il exclut le temps d’attente planifié, l’OCR et le calcul des vecteurs de ces 11 000 copies. Les mesures de recherche portent sur un jeu publié distinct avec une procédure, un fichier joint et un PDF interne. La preuve en ligne borne le pilote à 24 copies externes par connexion et sélection. Une sélection trop large écarte les sources externes.

The worker read 10,000 FR/EN articles and 1,000 PDFs in 1,250 pages. The test advances the next due time between pages and measures throughput to the durable PostgreSQL queue. It excludes scheduled waits, OCR and vector generation for the 11,000 copies. Searches use a separate published set with one procedure, an attachment and an internal PDF. Online verification limits the pilot to 24 external copies per selection and connection. An oversized selection excludes external sources.

| Indicateur / Metric | Résultat / Result |
| --- | --- |
| Inventaire avant isolation du compte technique / Inventory before service account isolation | 228.68 s · 149,250 HTTP |
| Inventaire après correction / Inventory after correction | 71.73 s · 13,500 HTTP · 139.41 articles/s |
| Autre organisation avant import / Other tenant before import, p50 · p95 | 6.11 · 8.03 ms |
| Autre organisation pendant import / Other tenant during import, p50 · p95 | 6.49 · 8.80 ms |
| Recherche avec preuves en ligne / Retrieval with live proofs, p50 · p95 | 9.94 · 10.88 ms · 6 HTTP |
| Ancienne version masquée / Previous version hidden | 15.19 ms |
| Nouvelle version visible, synchronisation manuelle / New version visible, manual sync | 729.87 ms |
| Recall@5 lexical avant et après / before and after | 0.833333 · 0.833333 |
| Recall@5 hybride avant et après / hybrid before and after | 1.0 · 1.0 |

Le corpus de référence du dépôt compte six recherches par mode, quatre citations, neuf refus et quatre abstentions. Ces observations locales ne prédisent ni la latence ni les quotas d’une instance cliente.

The repository reference set has six searches per mode, four citations, nine denials and four abstentions. These local observations cannot predict a customer instance’s latency or quotas.


### Protocole 1.1.0 / Protocol 1.1.0

Deuxième passage sur le même volume avec des parcours navigateur en parallèle. Le coût inclut les contrôles du simulateur et les écritures jusqu’à la file durable. Les deux pièces scannées sont contrôlées séparément dans le moteur OCR de l’image, sans réseau. Les chiffres portent sur le Mac et ne définissent pas un engagement de performance.

Second run at the same volume with browser tests running concurrently. This includes simulator checks and writes through the durable queue. Two scanned files are checked separately using the image’s OCR engine with networking disabled. Mac measurements are not performance guarantees.

| Mesure / Measurement | Résultat / Result |
| --- | --- |
| 10 000 articles, 1 000 PDF, 1 250 pages | 86.66 s · 115.40 articles/s · 13 500 HTTP |
| Autre organisation avant / Other tenant before, p50 · p95 | 6.23 · 9.18 ms |
| Autre organisation pendant / Other tenant during, p50 · p95 | 7.30 · 11.75 ms |
| Recherche vérifiée / Verified retrieval, p50 · p95 | 10.98 · 13.18 ms · 6 HTTP |
| Masquage / Hidden | 17.54 ms |
| Visibilité après lancement manuel / Visible after manual sync | 801.95 ms |
