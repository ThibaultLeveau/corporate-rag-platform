# Vérifier le lecteur RTF

## Reproduire sur des données fictives

Dans l’environnement Python du projet, depuis la racine, utiliser `tests/data/support.rtf` (8 256 octets) et `tests/data/capture.rtf` (20 954 octets). La première commande facultative régénère les deux fichiers sur une machine de test avec LibreOffice. Les octets de l’export peuvent varier. Consulter uniquement les fichiers synthétiques sur une machine isolée. Avec LibreOffice 26.8 alpha, l’export PDF du premier document contient les deux délais régionaux, la note INC-0427, la note de fin et la cellule B2. Le second montre le délai P1 de 15 minutes sans les deux autres mentions placées en dehors du rognage.

```sh
python -m docs.validation.fixtures.make_rtf
uv venv --python 3.12 .local/rtf-eval
uv pip install --python .local/rtf-eval/bin/python striprtf==0.0.35
for file in support capture; do
  .local/rtf-eval/bin/python -m docs.validation.fixtures.bench_rtf striprtf "$file"
  .venv/bin/python -m docs.validation.fixtures.bench_rtf native "$file"
done
make check
```

## Restitution

Dans `tests/test_word_sources.py`, poser « Quel délai pour le support P1 France ? » et « France P1 support delay? ». Seul le paragraphe 6 du chapitre Atlas France › Escalade convient. Dans `tests/test_slide_capture.py`, poser « Quel délai pour P1 ? » et « P1 response time? » sur l’illustration 1 de la partie 2. Les preuves exactes passent de 0/4 à 4/4 dans les cinq premiers résultats en lexical et en hybride avec les modèles de test. Chaque preuve arrive première. Le contrôle porte aussi sur le contenu envoyé au modèle et la révocation. `tests/test_rich_text.py` reproduit le cas d’un style masqué hérité dont le contenu se retrouvait dans le passage.

## Comparaison

Mac Apple M5 Pro, 64 Gio, Python 3.12.16. Utiliser un processus neuf par couple lecteur et fichier. Un passage de chauffe puis 50 lectures sur les octets en mémoire, hors OCR et démarrage. Le lecteur intégré produit des blocs structurés avec l’image prête à traiter. Le convertisseur de texte [striprtf 0.0.35](https://pypi.org/project/striprtf/0.0.35/) (BSD-3-Clause) renvoie le marqueur masqué du premier fichier, omet la note et ne restitue pas d’image sur le deuxième. Ces appels mesurent des résultats différents. La mémoire résidente inclut le processus et ses dépendances. Aucun ajout de bibliothèque au worker. Taille mesurée des images arm64 de test avant et après ajout du lecteur, interface comprise, 252 855 475 et 252 868 750 octets.

| Lecteur | Fichier | Médiane en ms | Centile 95 en ms | CPU cumulé en ms | Pic en octets |
| --- | --- | ---: | ---: | ---: | ---: |
| striprtf | support | 0,355 | 0,378 | 18,00 | 22 233 088 |
| Corporate RAG | support | 0,914 | 1,014 | 46,37 | 38 846 464 |
| striprtf | capture | 2,322 | 2,394 | 116,40 | 22 020 096 |
| Corporate RAG | capture | 0,620 | 0,680 | 31,45 | 40 615 936 |

Sur une exécution indépendante dans le worker, les trois appels isolés par partie, Tesseract français et anglais compris, totalisent 961 ms. L’image prend 362 ms. La zone de 1 587 × 244 pixels donne « P1 sous 15 minutes ». Cet échantillon propre ne mesure pas la qualité générale. Les dessins flottants, tableaux imbriqués et images ambiguës exigent un export contrôlé. Consulter la [description du format RTF](https://www.loc.gov/preservation/digital/formats/fdd/fdd000473.shtml) et les [destinations et commandes d’image](https://www.biblioscape.com/rtf15_spec.htm).
