# Recette de livraison V2

Les contrôles suivants complètent les [douze parcours historiques](acceptance-fr.md). Utilisez un clone complet contenant la V1 `dd68192247b986197e18221edb157b23ea82455b`, avec les [prérequis du dépôt](../../README.md). Exécutez `make install` puis `make check`. Cette commande joue les contrôles serveur et navigateur dans des projets jetables avec de vrais lecteurs, PostgreSQL, pgvector et Tesseract. Les tests de parcours utilisent les deux langues à 390 × 844 et 1440 × 900. Le lien du navigateur de chaque cas montre la manipulation associée. Les tests serveur vérifient les données, les accès et les interruptions.

Conservez la révision, le profil, la machine, le nombre de cas et les états de sortie. Comparez les résultats à données constantes. Toute fuite, publication sans passage, attribution incorrecte ou preuve manquante bloque le cas concerné. N’utilisez aucun compte installé pour ces commandes et exécutez les mesures séparément.

- Rejouez `make measure-reference` et `make measure-formats`, puis répétez ces deux commandes avec `REFERENCE_PROFILE=minilm`. Comparez les [rangs, p95 et citations V1/V2](reference-search-fr.md) et les [71 extensions, six suffixes d’archives et articles](format-evidence-fr.md). Le modèle MiniLM quantifié sur CPU vérifie l’encodage et le classement. Les réponses de test restent déterministes. Une évaluation avec un fournisseur de génération réel doit porter sur la révision effectivement installée.
- Comparez le [taux d’erreur et les chiffres sur les scans](scan-adjustments-fr.md) et les [couches PDF](pdf-layers-fr.md). Les résultats de chaque série concernent uniquement ses images annotées.
- Exécutez `make measure-imports` pour la [charge de cent fichiers](binary-imports-fr.md) puis `make check-incidents` pour les interruptions et reprises. `make example-transfer` et `make example-article` rejouent les deux parcours Python sur données fictives.

<a id="visibility"></a>

## 1. Visibilité chez deux entreprises Atlas

Léa appartient à API dans Ingénierie → Plateforme et à Ventes dans Commerce. Sur six publications, Global retrouve A, B, C et E. Ingénierie donne B et C. API donne C. Vérifiez aussi l’ordre des recherches lexicale et hybride, les totaux, les suggestions, les doublons, les aperçus et les passages remis au modèle. Bloquez la livraison si D de Réseau ou F de l’autre Atlas apparaît, même après avoir limité la liste à un résultat.

`/aide?lang=fr#scope` · `/docs/api?lang=fr#search`

[test_atlas_matrix.py](../../tests/test_atlas_matrix.py) · [test_access_snapshot.py](../../tests/test_access_snapshot.py) · [Navigateur](../../web/tests/assistant.spec.ts)

<a id="folder"></a>

## 2. Retrait du dossier Procédures

Comme lecteur API, interrogez Procédures avec ses sous-dossiers. C indique 15 minutes en page 2. Un autre texte de la même équipe à 99 minutes reste hors du contexte. Comme contributeur, déplacez C à la racine d’API. La citation directe reste lisible par le membre, mais le fil limité à Procédures doit renvoyer 404. La relance « Répète le délai » sur ce fil ne doit appeler aucun modèle de génération. Vérifiez aussi un déplacement pendant le calcul du vecteur.

`/aide?lang=fr#folder-scope` · `/docs/api?lang=fr#ask`

[test_audience_roots.py](../../tests/test_audience_roots.py) · [test_recursive_filter.py](../../tests/test_recursive_filter.py) · [test_subtree_snapshot.py](../../tests/test_subtree_snapshot.py) · [Navigateur](../../web/tests/library.spec.ts)

<a id="transfer"></a>

## 3. Retrait du droit à destination

Comme contributeur des deux audiences, simulez le transfert d’un dossier d’équipe vers les publications communes. Vérifiez les descendants et les liens. Retirez la délégation à destination puis confirmez. Attendez 403, sans transfert partiel. Après rétablissement du droit, le même aperçu donne 409. Préparez un nouvel aperçu. Contrôlez que seul celui-ci peut aboutir si le contenu et les droits restent inchangés.

`/aide?lang=fr#transfer` · `/docs/api?lang=fr#preview_transfer`

[test_move_confirmation.py](../../tests/test_move_confirmation.py) · [test_transfer_links.py](../../tests/test_transfer_links.py) · [test_folders.py](../../tests/test_folders.py) · [test_audience_roots.py](../../tests/test_audience_roots.py) · [Navigateur](../../web/tests/library.spec.ts)

<a id="mixed-pdf"></a>

## 4. Correction d’une seule page

Dans le PDF de quatre pages, distinguez le texte natif, le scan à 90°, la page blanche et la couche de texte erronée. Avant revue, aucun passage ne doit être interrogé. Comme contributeur, contrôlez d’abord la page 4, corrigez en « Support 24 h » et approuvez la bonne révision. Aucune autre lecture de page n’est nécessaire. La source P1 doit ouvrir la zone à 15 minutes en page 2. Refusez un résultat contenant « Support 99 », une page blanche classée en échec ou une correction concurrente écrasée.

`/aide?lang=fr#layer-review` · `/docs/api?lang=fr#submit_review`

[test_pdf_layers.py](../../tests/test_pdf_layers.py) · [ocr_checks.py](../../tests/ocr_checks.py) · [test_recognitions.py](../../tests/test_recognitions.py) · [Navigateur](../../web/tests/reread.spec.ts)

<a id="spreadsheet"></a>

## 5. Tarif Pro sur la bonne feuille

Sur le classeur de contrôle, le lecteur demande « Quel est le tarif Pro 2026 ? ». Ouvrez la citation puis la ligne. Attendez 149 € HT sur `Tarifs 2026!D12`, avec l’en-tête et le produit. Les 119 € HT de 2025, une autre cellule ou une devise manquante invalident le résultat. Répétez en anglais et contrôlez les refus après retrait de l’équipe.

`/aide?lang=fr#sheet-row` · `/docs/api?lang=fr#cited_row`

[test_sheet_context.py](../../tests/test_sheet_context.py) · [price_book.py](../../tests/price_book.py) · [test_bilingual_cells.py](../../tests/test_bilingual_cells.py) · [Navigateur](../../web/tests/sheet-context.spec.ts)

<a id="article"></a>

## 6. Du brouillon à la bonne ancre

Comme auteur, publiez une procédure à 15 minutes avec deux titres identiques puis préparez une révision à 5 minutes. Un onglet périmé doit recevoir 409. Comme lecteur, contrôlez les 15 minutes pendant la rédaction et après l’échec d’indexation. Après reprise, attendez 5 minutes à la seconde ancre et le refus de l’ancienne citation. Restaurer la version 1 doit créer la version 3. Refusez tout brouillon visible avant publication.

`/aide?lang=fr#article-publication` · `/docs/api?lang=fr#publish_article`

[test_article_anchors.py](../../tests/test_article_anchors.py) · [test_draft_conflicts.py](../../tests/test_draft_conflicts.py) · [test_article_publication_diff.py](../../tests/test_article_publication_diff.py) · [Navigateur](../../web/tests/article-citations.spec.ts)

<a id="tail"></a>

## 7. Preuve en fin de paragraphe

Comme contributeur, ouvrez le diagnostic du passage qui se termine par `Urgent P1 INC-0427`. Inspectez les entrées réellement encodées. L’identifiant doit apparaître dans la dernière fenêtre et dans aucune précédente. Ajoutez les six publications concurrentes du scénario. Exigez le rang 1 avec la composante vectorielle seule puis en hybride. Un succès lexical seul ne suffit pas. Rejouez aussi les références `PDK_3.4` et `VDD_IO`.

`/aide?lang=fr#diagnostic-windows` · `/docs/api?lang=fr#version_diagnostic`

[test_embedding_checkpoints.py](../../tests/test_embedding_checkpoints.py) · [test_symbol_references.py](../../tests/test_symbol_references.py) · [Navigateur](../../web/tests/checkpoints.spec.ts)

<a id="resume"></a>

## 8. Interruption en cours d’import

Comme auteur du lot, transférez les sept chemins fictifs. L’exercice interrompt le transfert puis le worker isolé après l’OCR. Rejouez la confirmation et comparez CSV et JSON, y compris les deux Rappel.txt, le doublon, le scan, le fichier protégé et le PDF corrompu. Exigez quatre publications, deux échecs et un élément ignoré. Une nouvelle version, un passage double, un chemin perdu ou la relance d’un refus permanent bloque la validation.

`/aide?lang=fr#import-report` · `/docs/api?lang=fr#import_report_json`

[import_drill.py](../../tests/import_drill.py) · [test_import_reports.py](../../tests/test_import_reports.py) · [test_import_recovery.py](../../tests/test_import_recovery.py) · [Navigateur](../../web/tests/imports.spec.ts)

<a id="revocation"></a>

## 9. Révocation, suppression et réindexation pendant l’OCR

Attendez une vraie lecture OCR dans la pile de test. Faites intervenir le responsable ou le contributeur habilité dans trois essais séparés. Retirez le droit de l’auteur, supprimez le document, puis demandez une réindexation pendant le troisième essai. Les deux premiers essais interdisent une publication tardive. Dans le troisième, attendez `409 index_busy` et la lecture de la publication précédente. Refusez un mélange de profils ou un retard qui empêche la publication du petit texte témoin. Exécutez `make measure-ocr` séparément pour dépasser les trois minutes du bail initial.

`/aide?lang=fr#diagnostic-resume` · `/docs/api?lang=fr#ingestion_queue`

[ocr_drill.py](../../tests/ocr_drill.py) · [ocr_duration.py](../../tests/ocr_duration.py) · [test_page_recovery.py](../../tests/test_page_recovery.py) · [test_processing_deadlines.py](../../tests/test_processing_deadlines.py) · [Navigateur](../../web/tests/ocr.spec.ts)

<a id="limits"></a>

## 10. Limites, fichiers déguisés et instructions importées

Sur l’organisation fictive, le responsable limite le lot à une entrée puis soumet un ZIP de deux fichiers. Attendez 413 sans expansion, puis 422 pour le faux TXT. Le témoin local du HTML ne doit recevoir aucune connexion. Inspectez le message système et les passages remis au modèle. L’instruction du fichier reste dans les données. Vérifiez la réponse à 15 minutes et son repère. Si la génération propose la source 51 absente du contexte, exigez une abstention sans citation.

`/aide?lang=fr#import-limits` · `/docs/api?lang=fr#ingestion_capabilities`

[test_atlas_matrix.py](../../tests/test_atlas_matrix.py) · [test_mail_parts.py](../../tests/test_mail_parts.py) · [test_mail_approval.py](../../tests/test_mail_approval.py) · [Navigateur](../../web/tests/archives.spec.ts)

<a id="checks"></a>

## 11. Question témoin après remplacement

Comme contributeur, conservez la question et la source à 15 minutes au rang 1. Remplacez le texte par 25 minutes. Le témoin signale `changed` sans rang, même après relance. Vérifiez la nouvelle référence avant de la retenir. Exigez le rang 1 pour cette nouvelle preuve. Une ancienne citation encore lisible, une réaffectation automatique à un autre texte ou l’ancien délai hérité du fil invalide le résultat.

`/aide?lang=fr#probe-review` · `/docs/api?lang=fr#get_search_check`

[test_atlas_matrix.py](../../tests/test_atlas_matrix.py) · [test_probes.py](../../tests/test_probes.py) · [Navigateur](../../web/tests/probes.spec.ts)

<a id="restore"></a>

## 12. Migration V1 et restauration sur des volumes neufs

Sur la copie fictive V1, vérifiez les identifiants, les affectations, les originaux, les liens, les conversations autorisées et le modèle après migration. Exécutez aussi le client issu du contrat 1.2. L’exercice de restauration arrête les écritures, copie la base et les fichiers ensemble, puis démarre l’application et le worker dans un projet vierge. Vérifiez les empreintes, les articles, les index, le transfert en attente, les citations et les refus directs. Une divergence ou une ancienne session de nouveau utilisable interdit la réouverture.

`/aide?lang=fr#history` · `/docs/api?lang=fr#health`

[upgrade.py](../../tests/upgrade.py) · [legacy.py](../../tests/legacy.py) · [test_compatibility.py](../../tests/test_compatibility.py) · [recovery.py](../../tests/recovery.py) · [test_incident_recovery.py](../../tests/test_incident_recovery.py) · [Navigateur](../../web/tests/assistant.spec.ts)
