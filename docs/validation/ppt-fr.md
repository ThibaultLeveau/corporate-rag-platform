# Vérifier un PowerPoint binaire

## Source et résultat

1. Rejouer `make check`. Le fichier `tests/data/atlas.ppt` vient du même document de trois pages que les versions ODP et PPTX. Pour le reconstruire, utiliser sur une copie de travail `python docs/validation/fixtures/make_ppt.py "$SHEETJS"`. LibreOfficeDev 26.8.0.0.alpha0 écrit un PPT synthétique. La distribution autonome SheetJS CE 0.20.3 (Apache 2.0) désignée par SHEETJS est vérifiée par empreinte. Elle retire la miniature et les propriétés du fichier. Les flux PowerPoint et utilisateur restent identiques. La CI lit le fichier versionné de 20 480 octets.
2. Vérifier 15 passages. La deuxième diapositive masquée, les notes et les formes retirées n’apportent aucune preuve. Le bloc 2 de la diapositive 3 contient un tarif belge de 179 € HT. La même cellule B2 du bloc 3 doit afficher **149 € HT** pour la France et sa ligne doit indiquer 12 mois. Un dossier d’édition plus récent remplace les anciennes références. Une boucle ou une grille ambiguë interrompt l’extraction.
3. Dans `tests/test_presentations.py`, interroger le tarif Pro France 2026 dans chaque langue. Avant cette révision, le fichier était refusé et aucune source ne pouvait être retrouvée. Avec le lecteur, B2 arrive en première position pour les deux questions dans les deux modes, soit un Recall@5 de 2/2 en lexical et en hybride. `tests/test_powerpoint.py` vérifie le refus de l’original en aperçu seul et les accès directs depuis une autre organisation. `web/tests/slide-tables.spec.ts` ouvre la preuve au clavier.

## Comparaison

Sur Mac Apple M5 Pro, Python 3.12.16, lancer séparément les deux commandes ci-dessous. Le second parcours convertit uniquement cette présentation synthétique en ODP avec LibreOfficeDev puis lit l’ODP. Les cellules transformées en listes par le convertisseur restent repérables. Aucune conversion externe ne s’exécute dans le service.

```sh
PYTHONPATH=. .venv/bin/python docs/validation/fixtures/bench_ppt.py ppt
PYTHONPATH=. .venv/bin/python docs/validation/fixtures/bench_ppt.py odp
```

Un processus neuf par méthode. Après une lecture de chauffe, chronométrer dix lectures depuis le disque. Le temps processeur couvre les dix lectures et leurs vérifications, convertisseur compris le cas échéant. Le pic est le maximum de mémoire résidente d’un processus individuel rapporté par macOS, démarrage inclus. Le p95 par rang supérieur correspond ici au maximum des dix essais.

| Lecteur | CPU ms | Médiane ms | p95 ms | Pic résident en octets |
| --- | --- | --- | --- | --- |
| olefile 0.47 · BSD + Corporate RAG | 7.828 | 0.778 | 1.150 | 39 157 760 |
| LibreOfficeDev · MPL 2.0 + ODP | 5 207.008 | 553.334 | 611.032 | 120 569 856 |

Les deux méthodes retrouvent les cellules attendues. La lecture directe réutilise la dépendance olefile existante. D’après Docker image inspect, l’image arm64 du worker avec l’interface et la documentation passe de 241 030 036 à 241 410 144 octets. LibreOfficeDev occupe 423 908 Kio sur ce Mac et reste absent de l’image. Ces mesures concernent un seul fichier, hors embeddings. Un visuel sans texte demande une reconnaissance distincte.

[MS-PPT](https://learn.microsoft.com/en-us/openspecs/office_file_formats/ms-ppt/5bda8009-6612-4679-a6eb-6fb83cbcf195) · [SlideShowSlideInfoAtom](https://learn.microsoft.com/en-us/openspecs/office_file_formats/ms-ppt/10dc4455-c5d8-4720-8646-8cde8644a040) · [MS-ODRAW](https://learn.microsoft.com/en-us/openspecs/office_file_formats/ms-odraw/376e9c97-16df-45f2-bd6b-a67ba657ef4c) · [LibreOffice](https://www.libreoffice.org/about-us/licenses/)
