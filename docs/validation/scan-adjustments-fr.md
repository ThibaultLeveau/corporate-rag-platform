# Lecture de scans dégradés

## Échantillon et reproduction

Le [scénario OCR](../../tests/ocr_checks.py) imprime « P1 sous 15 minutes » et « P1 within 15 minutes » sur une image de 1 400 × 320 pixels. Pour chaque langue, il construit un PNG net, un PNG pâle, un PDF pâle tourné de 90°, un PNG bruité incliné de 3°, un PDF bruité et un PNG à la fois pâle et bruité. Le gris du texte pâle va de 242 à 255. Le bruit ajoute 2 % de points noirs avec une graine fixe.

Lancer `make check`. Les douze lignes `DEGRADED` donnent la langue, la variante, l’angle, le format, l’état, le nombre d’erreurs et les millisecondes. `SCORES` rassemble les totaux. Pour comparer à l’ancien lecteur, exécuter le même scénario avec `measure_degraded(check=False)` sur le worker précédent. Ce paramètre permet de mesurer les erreurs avant correction. La CI exige les textes, les deux nombres, les méthodes et les repères exacts. La distance de Levenshtein se calcule sur la transcription entière, espaces inclus. Les deux nombres d’une page sont comptés corrects lorsque la séquence numérique est identique.

## Mesures

Mac Apple M5 Pro, Docker arm64, 4 processeurs virtuels, 8 308 359 168 octets alloués. Tesseract local sur CPU avec langues française et anglaise. Un passage du corpus par lecteur, dans un conteneur neuf. Temps du parseur isolé, rendu et reconnaissance inclus. Le p95 est le maximum sur ces douze observations. Le pic mémoire vient de `memory.peak` du groupe de contrôle du worker.

| Mesure | Avant | Avec ajustements |
| --- | ---: | ---: |
| Erreurs sur 228 caractères | 194 | 0 |
| Taux d’erreur | 85,09 % | 0 % |
| Séquences numériques exactes | 2/12 | 12/12 |
| Pages pâles déclarées blanches à tort | 4 | 0 |
| Médiane | 372 ms | 291 ms |
| p95 | 603 ms | 584 ms |
| Durée cumulée | 4 580 ms | 4 091 ms |
| Débit | 2,62 pages/s | 2,93 pages/s |
| Pic mémoire | 148 549 632 octets | 148 897 792 octets |

## Vérifications et limites

Le contrôle de la page mesure aussi le sens de lecture et les coordonnées après retour à la vue initiale. La vérification séparée de treize pages d’images nettes donne zéro erreur sur 240 caractères. Dans [le parcours navigateur](../../web/tests/values.spec.ts), le contributeur compare les vues puis valide. La question limitée à ce fichier cite la bonne page avec 15 minutes. L’autre session sans accès reçoit un refus sur les deux lectures. Le parcours est aussi vérifié avec MiniLM local et une génération de test.

Les 61 tests ciblés passent avant et après. Sur les six questions de référence, le Recall@5 lexical reste à 5/6 et l’hybride à 6/6 avec les modèles de test. Le scan corrigé, les titres et sections, l’identifiant technique, la page du PDF étiqueté et sa citation restent à 1 sur leurs contrôles respectifs.

Ces exemples synthétiques ne représentent pas les écritures manuscrites, graphiques, fonds complexes ou défauts optiques. Une réduction du bruit peut supprimer de la ponctuation. La revue reste obligatoire après ajustement. Les variations de durée et de mémoire sur douze pages ne suffisent pas à dimensionner un VPS.
