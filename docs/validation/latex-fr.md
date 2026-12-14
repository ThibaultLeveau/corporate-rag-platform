# Retrouver la preuve dans un rapport LaTeX

## Témoin et méthode

`tests/data/support.tex` est une source fictive de 561 octets. On la lit sous les deux extensions .tex et .latex. Deux chapitres utilisent le même titre Escalade. Le paragraphe français contient une mise en gras, un espace insécable et un appel de note. Vérifier également l’ordre de la liste, la deuxième note et la formule. Les métadonnées, le commentaire et l’identifiant du repère contiennent trois leurres distincts.

Après `make install`, exécuter les deux lectures dans des processus séparés, sans moteur TeX. Le comparateur facultatif [pylatexenc 2.10](https://pypi.org/project/pylatexenc/2.10/) (MIT) utilise les options par défaut de [LatexNodes2Text](https://pylatexenc.readthedocs.io/en/v2.10/latex2text/). Il reste réservé à ce témoin, sans lecture de fichiers inclus. Le service utilise la bibliothèque standard et le lecteur de blocs existant.

```sh
set -eu
echo 'e345e082ca48faed267d718e4df24711109b2f7849ec850ab315f11292082d77  tests/data/support.tex' | shasum -a 256 -c -
mkdir -p .local
scratch=$(mktemp -d .local/latex.XXXXXX)
uv venv --python 3.12 "$scratch/venv"
echo 'pylatexenc==2.10 --hash=sha256:3dd8fd84eb46dc30bee1e23eaab8d8fb5a7f507347b23e5f38ad9675c84f40d3' >"$scratch/requirements.txt"
uv pip install --require-hashes --python "$scratch/venv/bin/python" -r "$scratch/requirements.txt"
"$scratch/venv/bin/python" docs/validation/fixtures/bench_latex.py reference
PYTHONPATH=. .venv/bin/python docs/validation/fixtures/bench_latex.py
```

## Résultats et limites

Sur Mac M5 Pro, 64 Gio, Python 3.12.16, une lecture d’échauffement puis 100 lectures du fichier en mémoire par outil. Le temps par lecture exclut la comparaison au résultat initial. Le temps processeur inclut les contrôles d’égalité. Pic résident du processus complet, modules chargés compris. Les mesures excluent démarrage, indexation et génération. L’image locale du worker arm64 passe de 258 855 965 à 259 351 794 octets, sans nouvelle dépendance.

| Lecture | Médiane | p95 au rang 95 | CPU cumulé | Pic en octets |
| --- | ---: | ---: | ---: | ---: |
| Texte pylatexenc | 0,903 ms | 0,987 ms | 89,4 ms | 27 770 880 |
| Blocs du service | 0,195 ms | 0,222 ms | 21,3 ms | 39 256 064 |

Le texte du comparateur conserve les deux délais et écarte les trois leurres. Il omet INC-0427 dans la note, transforme la fraction et perd les numéros de ligne. Le lecteur du service produit 13 blocs avec les deux notes et la formule statique. La mise en page imprimée, les tableaux et les macros personnalisées demandent un export contrôlé. Ces résultats portent sur ce seul rapport.

## Vérification

Lancer `make check`. Sur les quatre combinaisons de langues et d’extensions de `tests/test_word_sources.py`, le refus initial en 422 donnait 0/4 parmi les cinq premières sources. Le bloc 6 du chapitre France arrive en tête en lexical et hybride. Vérifier les lignes 13 et 14, les 15 minutes et la note INC-0427. Ni les 45 minutes de Belgique ni les 400 minutes de l’équipe sœur ne doivent apparaître dans la section. Le corpus commun conserve 5/6 et 6/6. Vérifier les limites, le titre demandé, le texte long, les fichiers liés et les pièces jointes dans `tests/test_latex.py`. Contrôler le refus après révocation et la navigation au clavier en aperçu seul dans `web/tests/word-sections.spec.ts` et `tests/test_word_sources.py`.
