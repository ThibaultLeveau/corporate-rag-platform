# Contrôler les colonnes d’un PDF et ses libellés de page

## Fichier de référence

Le fichier synthétique `tests/data/columns.pdf` mesure 43 678 octets. Les pages 1 et 2 portent les libellés i et A-12. La seconde dessine deux procédures par lignes entrelacées, sous un titre commun. À gauche, la Belgique dispose de 45 minutes et du code INC-0472. À droite, la France dispose de 15 minutes et du code INC-0427. Le pied de page traverse la séparation.

La CI utilise le fichier versionné. Pour le reconstruire sur Mac arm64 avec Python 3.12.16, lancer les commandes suivantes à la racine. ReportLab 4.4.9 dessine le document, Pillow génère le profil sRGB et pypdf écrit les repères et les métadonnées. Le script verrouillé et le validateur restent hors du service. La [licence des polices Bitstream Vera](fixtures/vera-license.txt) accompagne les sous-ensembles incorporés.

```sh
uv run --locked --script docs/validation/fixtures/make_columns.py
docker run --rm --network none --cpus=1 --memory=768m --pids-limit=100 \
  -v "$PWD/tests/data:/evidence:ro" \
  ghcr.io/verapdf/cli@sha256:01c91e29779e26f387c58c281240d0e0188e398855c7802f4c8e9c593e9f45c8 \
  --flavour 2b --format text /evidence/columns.pdf
PYTHONPATH=. .venv/bin/python docs/validation/fixtures/bench_columns.py tests/data/columns.pdf
```

Deux constructions identiques ont donné l’empreinte SHA-256 `c9895d2f216f2914be3967329d591a7e8833f134d4cc8b1ee2aaea4e83509ff2`. [veraPDF CLI](https://docs.verapdf.org/cli/validation/) 1.31.258 a confirmé PDF/A-2b, en détection automatique puis avec le profil explicite. Contrôle visuel des deux pages avec `pdftoppm -r 85 -png tests/data/columns.pdf /tmp/columns`. Le moteur ne prétend pas certifier les fichiers importés.

## Recherche et lecture

1. Rejouer `make check`. Dans `tests/test_pdf_columns.py`, interroger le délai du support P1 France dans les deux langues et rechercher INC-0427. Avant, un même passage contenait les deux délais et les deux codes. Après, le passage exact contient le pays, le délai et la référence française. Pour ces trois requêtes distinctes, le Recall@5 de ce passage passe de 0/3 à 3/3 en lexical et en hybride. Le document mieux ciblé d’une équipe sœur reste absent. Contrôler aussi les refus en aperçu seul et après révocation.
2. Sur les vecteurs identiques de dix procédures concurrentes, le rang hybride dépendait de l’UUID. Dans l’essai avant correction du départage, le passage français était cinquième dans les deux langues. À distance égale, le rang lexical des mêmes candidats autorisés le place premier. Aucun poids de fusion n’a changé.
3. Dans `tests/ocr_checks.py`, vérifier les deux codes et les deux durées après relecture forcée. Sur le worker Linux arm64, un essai isolé de la page 2 a pris 237 ms en lecture native et 507 ms avec Tesseract français et anglais. Les sept blocs natifs ou les quinze lignes OCR gardent leur libellé. Les lignes OCR restent corrigeables séparément. Le pic mémoire du conteneur sur les deux lectures était de 247 603 200 octets.
4. Dans `web/tests/pdf-columns.spec.ts`, ouvrir la citation au clavier. Vérifier la page physique 2, le libellé A-12 et la colonne 2. La zone doit exclure le délai belge. L’original téléchargé doit rester identique.

## Coût comparé

Sur Mac Apple M5 Pro, exécuter le dernier appel avec PYTHONPATH pointant d’abord sur la révision précédente puis sur la nouvelle. Le script effectue une chauffe et cinquante lectures de la page 2 en mémoire dans un processus neuf par version. Temps hors démarrage, OCR et embeddings. Le p95 utilise le 48e temps trié. La mémoire résidente maximale inclut le démarrage.

| Lecteur | Passages exacts | Médiane ms | p95 ms | CPU total ms | Pic en octets |
| --- | --- | --- | --- | --- | --- |
| Avant | 0 sur 6 | 4,94 | 5,81 | 249,64 | 68 091 904 |
| Après | 1 sur 7 | 5,28 | 6,88 | 269,96 | 68 337 664 |

Ces mesures concernent un seul fichier. Les libellés absents ou dangereux sont omis et des colonnes irrégulières peuvent rester sans numéro. Les tableaux et formulaires demandent des contrôles distincts.
