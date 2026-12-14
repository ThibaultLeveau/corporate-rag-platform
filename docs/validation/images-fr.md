# Contrôler une animation et une photo

## Repères et OCR

1. Exécuter `make check`. Dans `tests/ocr_checks.py`, les dix extensions d’image ont chacune un scan fixe. Deux photos HEIC et HEIF supplémentaires exigent une rotation. Un GIF et deux TIFF ont trois pages chacun. La deuxième, blanche, ne produit aucun passage. Le délai P1 doit figurer page 3. Un commentaire GIF et une description de photo contiennent une valeur piège, absente des passages.
2. Contrôler les refus dans `tests/test_scan_formats.py` et la reprise dans `tests/test_image_pages.py`. Vérifier une vue isolée et la même vue lue en séquence. Un GIF tronqué, une collection ou un fichier dépassant le plafond ne doit pas produire un succès sur la seule première vue.
3. Rejouer `web/tests/camera-scans.spec.ts`. Sur la photo en aperçu seul, le contributeur voit la zone pendant la revue. Après validation, l’original et la zone sont refusés. Sur le GIF, la source ouvre la troisième vue avec « P1 sous 15 minutes ». Retirer l’accès à l’équipe et vérifier que cette preuve disparaît. Les modèles de CI sont déterministes, l’OCR utilise Tesseract local.

En 0054, ces trois extensions étaient refusées. Le corpus précédent donnait 0 erreur sur 240 caractères propres, en 0055 le corpus étendu donne 0 sur 384. Sur Mac M5 Pro, worker Docker arm64, 4 processeurs virtuels, 7,74 Gio, Tesseract français et anglais, une passe en série sur 15 fichiers et 21 vues donne 6 135 ms. Les médianes et p95 au rang supérieur sont de 289 et 990 ms par fichier, 286 et 500 ms par vue. Le chronomètre inclut le démarrage du sous-processus et exclut la fabrication des fichiers. Le pic du conteneur de 231 981 056 octets inclut aussi l’encodage des photos synthétiques. Trois vues blanches, aucune erreur sur le délai. Ces scans propres ne mesurent pas la fiabilité des prises de vue de terrain.

## Comparer les lecteurs

Depuis une copie de travail avec les dépendances installées, utiliser un dossier de test vide. La seconde bibliothèque HEIF reste dans un environnement de comparaison indépendant.

```sh
mkdir -p .local/images
FILES_DIR="$PWD/.local/images" .venv/bin/python -m tests.corpus
uv venv --python 3.12 .local/heif
uv pip install --python .local/heif/bin/python pillow==13.0.0 pi-heif==1.4.0
for method in gif gif-checked heif-checked; do
  PYTHONPATH=. .venv/bin/python docs/validation/fixtures/bench_images.py "$method" .local/images
done
.local/heif/bin/python docs/validation/fixtures/bench_images.py pi .local/images
```

| Lecture | Octets | CPU sur 50 lectures (ms) | Médiane (ms) | p95 (ms) | Pic RSS (octets) |
| --- | ---: | ---: | ---: | ---: | ---: |
| GIF · Pillow | 11872 | 166.7 | 3.37 | 3.89 | 30801920 |
| GIF · gif-checked | 11872 | 158.5 | 3.13 | 3.43 | 48513024 |
| HEIC · pi | 8820 | 119.4 | 2.35 | 2.53 | 31391744 |
| HEIC · heif-checked | 8820 | 121.7 | 2.42 | 2.60 | 42483712 |

Sur Mac M5 Pro, 64 Gio, Python 3.12.16, chaque processus lit les mêmes octets en mémoire après une passe de chauffe, sans OCR. Le pic inclut les imports. Les quatre variantes retrouvent la taille et la zone contrastée dans le bon sens. Les lectures GIF retrouvent trois vues, dont une blanche. Ces écarts de temps courts ne démontrent pas un gain de vitesse. La vérification supplémentaire borne le nombre de vues et contrôle leur structure avant rendu.

[Pillow 13.0.0](https://pypi.org/project/Pillow/) (MIT-CMU) assure déjà la composition GIF. La dépendance ajoutée pour HEIF est [pillow-heif 1.9.0](https://pypi.org/project/pillow-heif/), code BSD 3 clauses, binaires distribués sous GPLv2 avec libheif 1.23.7, libde265 1.1.3 et x265. Consulter les [licences des bibliothèques embarquées](https://github.com/bigcat88/pillow_heif/blob/master/LICENSES_bundled.txt) avant de redistribuer l’image. L’encodage HEVC sert uniquement aux données fictives. [pi-heif 1.4.0](https://pypi.org/project/pi-heif/) (LGPLv3, lecture seule, libheif 1.23.0) a un pic plus faible mais son éditeur annonce son arrêt. Le worker passe de 241 418 381 à 248 622 707 octets sur cette machine.
