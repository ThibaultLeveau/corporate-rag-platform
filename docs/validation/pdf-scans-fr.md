# Contrôler les prix d’un PDF numérisé

## Deux modes de lecture du même imprimé

Le [générateur des grilles](pdf-tables-fr.md) produit aussi `tests/data/scan-tables.pdf`, 133 280 octets, SHA-256 `cc41f25fda127190be346f5d694905c77159360067f77e4dd7cdd3bb3f0fe832`. La page physique 1 contient une seule image. Sur la deuxième, la bande de titre reste native. Les quatre grilles de neuf cases reprennent à l’identique les offres Belgique et France. Contrôler visuellement les deux pages avec `pdftoppm -png`.

```sh
uv run --locked --script docs/validation/fixtures/make_columns.py
docker build -t local-pdf-grid-test .
docker run --rm --network none --read-only --memory=768m --cpus=1 --pids-limit=100 \
  -v "$PWD/tests/data:/evidence:ro" -i local-pdf-grid-test \
  python - < docs/validation/fixtures/bench_pdf_scans.py
```

## Qualité et coût

Le script compare chaque case avec sa transcription attendue à partir de sa position physique. Il compte les éditions de caractères, espaces compris, et compare séparément les suites de chiffres. Le chronomètre couvre la lecture par PDFium et l’OCR local sur un fichier déjà ouvert. Cinq lectures de deux pages dans un worker Linux arm64, Tesseract 5.5 français et anglais, Mac Apple M5 Pro, 64 Gio. Pour la référence, monter aussi le dossier `service` de la version des formulaires du lot #169 en lecture seule sur `/app/service` avec le même fichier et le même script.

| Mesure | Avant | Avec retrait des filets |
| --- | ---: | ---: |
| Cases avec texte et adresse | 0/36 | 36/36 |
| Cases exactes | 0/36 | 35/36 |
| Erreurs de caractères | 356/356 | 1/356 |
| Valeurs numériques exactes | 0/20 | 20/20 |
| Médiane par page | 233,3 ms | 304,0 ms |
| p95 par page, rang supérieur | 259,7 ms | 334,9 ms |
| CPU avec processus enfants, dix pages | 2 325,4 ms | 3 037,6 ms |
| Pic résident du lecteur Python | 81 760 Kio | 81 404 Kio |

Les cinq passages donnent les mêmes comptes. Un espace manque entre 179 et € en page 2, tableau 1. Deux cases ont un score faible ou une valeur signalée. Vérifier la devise et enregistrer la correction avant validation. Ce test n’estime pas la qualité de photos obliques ou de documents dégradés. Les lignes inclinées, les cellules vides ou multilignes et les filets touchant le texte ne garantissent pas un repère de cellule.

## Preuves et refus

Lancer `make check`. Dans `tests/test_pdf_tables.py`, poser les deux questions de tarif Pro France 2026 avec OCR déterministe. En lexical et en hybride, le Recall@5 de la cellule exacte passe de 0/2 à 2/2. Premier résultat dans les deux langues. Le test du worker et `web/tests/pdf-columns.spec.ts` utilisent le moteur OCR réel. Vérifier le passage 44, la ligne A2:C2 et le délai de 12 mois. Dans `tests/test_scan_tables.py`, contrôler correction, réouverture, restauration et séparation des pièces. Les documents interdits, les versions retirées et les zones des originaux protégés doivent rester inaccessibles.
