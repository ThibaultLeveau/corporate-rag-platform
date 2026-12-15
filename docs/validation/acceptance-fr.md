# Recette documentaire

Pour les conditions de livraison, suivez aussi les [douze critères V2](v2-fr.md).

Depuis un clone avec l’historique de la révision `dd68192247b986197e18221edb157b23ea82455b`, suivez les prérequis du [README](../../README.md), puis exécutez `make install` et `make check`. Utilisez des ports de test libres et une instance jetable. Les contrôles utilisent PostgreSQL, pgvector et des modèles déterministes. Les tests navigateur jouent les parcours associés en français et anglais à 390 × 844 et 1440 × 900. Chaque contrôle serveur complète son parcours navigateur avec des vérifications directes.

Les chemins d’aide et d’API ci-dessous sont relatifs à l’origine de votre instance. Ouvrez-les après connexion avec le rôle indiqué dans le guide. Utilisez uniquement des données fictives. Pour chaque anomalie, relevez la révision Git, le scénario, la langue, les dimensions, le statut HTTP et l’identifiant de corrélation si disponible. Gardez les questions, les extraits et les secrets hors du compte rendu. Vérifiez séparément le modèle d’embedding et la génération réellement configurés avant un déploiement autorisé.

Pour toute nouvelle opération, vérifiez [la politique d’accès](../../tests/test_api_policy.py) et [le parcours cURL](../../scripts/check_examples.py). Une requête privée rejouée sans session ou avec une session révoquée doit renvoyer 401. Attendez 403 pour une écriture sans jeton CSRF et 404 pour l’accès aux ressources d’une autre organisation. Vérifiez le code d’erreur et l’identifiant de requête sans conserver le corps des requêtes.

Dans `/docs/api?lang=fr`, recherchez `document_ids /answers` et appuyez sur Tab puis Entrée. Le titre reçoit le focus. Vérifiez le chemin `org_id`, le champ obligatoire `question` et la sélection facultative `document_ids`. Basculez en anglais et vérifiez que l’opération reste sélectionnée. Consultez le [scénario](../../web/tests/api-guide.spec.ts), la [vue ordinateur](api-fr-desktop.png) et la [vue mobile](api-fr-mobile.png).

Dans `/docs/api?lang=fr`, recherchez `examples.transfer`, appuyez sur Tab puis Entrée. Consultez la [vue ordinateur](transfer-python-fr-desktop.png) et la [vue mobile](transfer-python-fr-mobile.png). Après `make install`, lancez `make example-transfer`. Le [script](../../examples/transfer.py) vérifie que seule la deuxième partie manque après reconnexion, que le rapport passe de la revue à deux publications et que les citations renvoient à la zone corrigée puis à Tarifs 2026!D12. Contrôlez les refus sur le rapport, les régions et les preuves. Les réponses et les embeddings sont déterministes, l’OCR utilise le moteur local.

Recherchez ensuite `examples.article` et ouvrez [le parcours](../../examples/article.py) dans le guide, sur [ordinateur](article-python-fr-desktop.png) et [mobile](article-python-fr-mobile.png). Avec `make example-article`, vérifiez le conflit de révision, le délai de 15 minutes tant que la modification reste privée puis les 5 minutes dans la seconde édition. L’ancre du titre reste stable. Les deux paragraphes sont conservés. Le retrait de l’équipe coupe l’accès dans la session ouverte.

Ouvrez `/docs/api?lang=fr#upload_illustration` sur [ordinateur](editor-form-fr-desktop.png) et [mobile](editor-form-fr-mobile.png). Vérifiez la présence du champ binaire dans le formulaire et celle du champ base64 pour les clients JSON. Testez aussi `import_markdown`. Les [tests du formulaire](../../tests/test_editor_uploads.py) vérifient la reprise avec la même clé, l’intégrité du fichier et le retrait des droits pendant la conversion.

Dans `/docs/api?lang=fr#guide-interface`, vérifiez les 159 opérations. Choisissez **Action utilisateur** et recherchez `Idempotency-Key` sur [ordinateur](interface-map-fr-desktop.png) et [mobile](interface-map-fr-mobile.png). Remplacez la recherche par **Envoyer la question** et appuyez sur Entrée. Comparez l’identifiant de `ask` au contrat, puis revenez au tableau. Le filtre doit rester en place. Contrôlez séparément les cinq opérations **API uniquement** et la lecture automatique de `health`.

Dans `/aide?lang=fr#library-ingestion`, parcourir les neuf chapitres au clavier. Vérifier le [sommaire sur ordinateur](library-guide-fr-desktop.png) et [sur mobile](library-guide-fr-mobile.png). Rechercher « importer un repertoire » sans accents et comparer les étapes sur [ordinateur](library-import-fr-desktop.png) et [mobile](library-import-fr-mobile.png). Ouvrir la simulation, puis recharger et passer en anglais. Le chapitre, l’étape et le rôle demeurent les mêmes. Vérifier l’image de la nouvelle langue et le retour à l’étape des doublons avec Précédent.

## 1. Rejouer les requêtes de la version 1.2

Connectez-vous, publiez un TXT sans métadonnées et posez une question P1. Retrouvez le fil et ouvrez sa source. Un client strict accepte le document sans champ de classement vide. Une session fermée ne peut plus le lire. Dans la pile de test, vérifiez également la [compilation du client V1](../../web/check-v1.js) et son [exécution](../../web/compat/consumer.ts). Le même catalogue contient un XLSX lu en texte avec 149 € HT et un scan en attente dont le téléchargement est refusé. Dans l’application actuelle, le classeur conserve son format et ses octets.

`/aide?lang=fr#history` · `/docs/api?lang=fr#ask` · [Serveur](../../tests/test_compatibility.py) · [Navigateur](../../web/tests/assistant.spec.ts)

## 2. Cumuler les restrictions

Dans Global, choisissez Publications communes uniquement. Interrogez Accueil Atlas et ouvrez sa citation de 27 minutes à la page 2. Comparez avec le document de l’équipe API à 15 minutes. Après le déplacement d’un fichier hors du dossier, vérifiez que le fil précédent est indisponible. Rejouez `tests/test_audience_roots.py` pour contrôler aussi les tentatives après révocation. Consultez `/aide?lang=fr#audience-roots` et `/docs/api?lang=fr#folder_path`.

Choisissez une équipe, un dossier avec ses sous-dossiers et un document étiqueté. Seul le délai de 15 minutes arrive au modèle. L’ajout d’un document d’une équipe sœur bloque toute la requête avant le calcul des vecteurs.

Avec la [matrice Atlas](../../tests/test_atlas_matrix.py) sur données fictives, Léa appartient à API sous Ingénierie → Plateforme et à Ventes sous Commerce. Dans les deux langues, la recherche lexicale puis hybride retrouve A/B/C/E en Global, B/C en Ingénierie et C en API. Les deux appels retrouvent toutes les sources attendues dans les cinq premiers résultats. D appartient à Réseau et F à une autre entreprise Atlas. Vérifier zéro fuite dans les résultats, le contexte du modèle, les totaux, les étiquettes, les aperçus et les suggestions de doublon. Le retrait d’API doit masquer les trois fils dépendants.

`/aide?lang=fr#scope` · `/aide?lang=fr#filter-library` · `/docs/api?lang=fr#search` · [Serveur](../../tests/test_acceptance.py) · [Navigateur](../../web/tests/library.spec.ts)

## 3. Vérifier un déplacement

Comparez les lecteurs avant et après le transfert du dossier. Modifiez une appartenance puis confirmez avec l’ancien aperçu. La confirmation doit échouer. Recommencez avec un aperçu à jour et vérifiez les deux audiences.

`/aide?lang=fr#transfer` · `/docs/api?lang=fr#preview_transfer` · [Serveur](../../tests/test_folders.py) · [Navigateur](../../web/tests/library.spec.ts)

## 4. Reprendre un import

Interrompez un transfert, renvoyez le même manifeste et reprenez le lot. Vérifiez le nombre de versions. Un fichier reçu une seconde fois sous la même référence ne crée aucune version supplémentaire. Un conflit exige un choix explicite.

`/aide?lang=fr#import-resume` · `/docs/api?lang=fr#submit_item` · [Serveur](../../tests/test_imports.py) · [Navigateur](../../web/tests/imports.spec.ts)

## 5. Isoler un échec

Dans le suivi, ouvrez le diagnostic d’un échec. Contrôlez l’étape, la cause et le numéro de version. Relancez uniquement le fichier concerné. Sans droit de contribution, le diagnostic reste inaccessible.

Le [contrôle de sécurité](../../tests/test_atlas_matrix.py) limite le lot à un fichier avant de présenter un ZIP de deux entrées. Attendre 413 sans expansion, puis 422 pour un faux TXT. Pour le HTML, le témoin local ne reçoit aucune connexion. L’instruction du document reste dans les données, le modèle déterministe cite le vrai passage et une référence inventée entraîne une abstention.

`/aide?lang=fr#diagnostic-retry` · `/docs/api?lang=fr#version_diagnostic` · [Serveur](../../tests/test_diagnostics.py) · [Navigateur](../../web/tests/imports.spec.ts)

## 6. Valider un scan

Comparez l’image avec le texte OCR, corrigez la zone puis approuvez la révision courante. Une révision dépassée est refusée. La source publiée donne accès à la zone autorisée.

`/aide?lang=fr#scan-review` · `/docs/api?lang=fr#submit_review` · [Serveur](../../tests/test_review.py) · [Navigateur](../../web/tests/ocr.spec.ts)

## 7. Contrôler une valeur Excel

Importez Tarifs.xls puis ouvrez la cellule B2 de la feuille Atlas. Vérifiez 15 %, le service et la colonne. Les cellules masquées de l’exemple ne figurent pas dans le contexte. Après révocation, la citation devient inaccessible.

`/aide?lang=fr#excel-rate` · `/docs/api?lang=fr#get_citation` · [Serveur](../../tests/test_excel.py) · [Navigateur](../../web/tests/formats.spec.ts)

## 8. Lire les publications structurées

Contrôlez les étapes du sujet DITA, l’ordre des chapitres EPUB et le corps du message Outlook. Les pièces jointes lisibles et approuvées ont leur propre repère dans l’index. Une pièce écartée ne doit fournir aucun extrait. Un lien externe ne provoque aucun téléchargement.

Dans les [trois courriers fictifs](../../tests/test_mail_parts.py), vérifiez la ligne 1 de Délais.txt dans la pièce 2 du message 1 pour EML et MSG, du message 2 pour MBOX. La section donne 15 minutes et INC-0427. Refusez les 45 minutes de la première pièce et le ticket INC-0008 d’un autre message. Une révocation doit bloquer aussi la consultation directe de la section.

`/aide?lang=fr#mail-attachment` · `/aide?lang=fr#outlook-attachment` · `/aide?lang=fr#mailbox-source` · `/docs/api?lang=fr#cited_section`

`/aide?lang=fr#topic-source` · `/docs/api?lang=fr#preview_document` · [Serveur](../../tests/test_publications.py) · [Navigateur](../../web/tests/formats.spec.ts)

## 9. Publier un article

Reprenez un brouillon contenant un tableau et une image. Une autre personne ne peut ni ouvrir le brouillon ni récupérer son image. Après publication, vérifiez le passage cité et le fichier Markdown.

Dans [le brouillon](../../web/public/guide/article-publication-fr-desktop.png), remplacer 15 par 5 minutes et vérifier les valeurs soulignées [sur mobile](../../web/public/guide/article-publication-fr-mobile.png). Vérifier que la version publiée reste à 15 minutes tant que la nouvelle version n’est pas prête, y compris après un échec. Contrôler le refus côté lecteur et relecteur avec [le test de comparaison](../../tests/test_article_publication_diff.py).

`/aide?lang=fr#article-publication` · `/docs/api?lang=fr#compare_publication` · `/aide?lang=fr#article-publish` · `/docs/api?lang=fr#publish_article` · [Serveur](../../tests/test_articles.py) · [Navigateur](../../web/tests/articles.spec.ts)

## 10. Changer de version

Remplacez un document, comparez les passages et restaurez une version prête. Le document reste consultable pendant le traitement. Une restauration concurrente avec un numéro dépassé échoue.

`/aide?lang=fr#restore` · `/docs/api?lang=fr#restore_version` · [Serveur](../../tests/test_versions.py) · [Navigateur](../../web/tests/assistant.spec.ts)

## 11. Rejouer une question témoin

Enregistrez le passage attendu et changez d’index. Contrôlez le rang dans les cinq premiers résultats. Après modification du passage, l’état changed signale qu’il faut revoir la référence. Un autre auteur ne voit pas la question.

Dans la [recette Atlas](../../tests/test_atlas_matrix.py), vérifier le passage à 15 minutes au rang 1. Après remplacement par 25 minutes, le contrôle passe à changed et reste sans rang après relance. La nouvelle référence vérifiée manuellement obtient le rang 1. Seule la nouvelle consigne entre dans le contexte du modèle. La recherche et les refus se vérifient avec les embeddings de test. La génération déterministe contrôle le contrat et les citations.

`/docs/api?lang=fr#get_search_check` · `/aide?lang=fr#probe-result` · `/docs/api?lang=fr#list_search_checks` · [Serveur](../../tests/test_probes.py) · [Navigateur](../../web/tests/probes.spec.ts)

## 12. Retirer puis rétablir une publication

Faites expirer le document du scénario 2. Vérifiez les listes, totaux, conversations et téléchargements en session ouverte. Renouvelez explicitement puis retirez le membre de l’équipe. L’accès disparaît de nouveau. Après suppression, contrôlez la purge des deux versions.

Avec une publication active, testez successivement l’enregistrement des dates, la confirmation par le référent, le retrait immédiat et le renouvellement. Dans [le scénario isolé](../../web/tests/maintenance.spec.ts), interrompez chaque réponse après le succès HTTP 200 du serveur. Revenez dans l’onglet. Contrôlez le message de coupure et les dates saisies. La fiche doit avoir avancé d’une seule révision et le navigateur ne doit rien renvoyer seul. Appuyez sur Entrée pour reprendre la même action. Vérifiez le second succès avec les mêmes champs et la même clé, sans nouvelle révision. Entre deux lectures, modifiez la date depuis une autre session. Actualisez la fiche avant toute nouvelle décision.

`/aide?lang=fr#renew-recovery` · `/docs/api?lang=fr#confirm_review` · `/docs/api?lang=fr#expire_document` · [Décisions concurrentes](../../tests/test_maintenance_requests.py)

`/aide?lang=fr#review-renew` · `/docs/api?lang=fr#schedule_maintenance` · [Serveur](../../tests/test_acceptance.py) · [Navigateur](../../web/tests/maintenance.spec.ts)
