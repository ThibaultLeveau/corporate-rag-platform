# Citer un fichier Markdown importé

## Protocole

Le fichier synthétique `tests/data/support.md` de 462 octets oppose deux délais de support sous des intertitres identiques. Les cinq marqueurs MASKED sont placés dans un en-tête, un commentaire, une destination de lien, son titre et une image. Seul le libellé INC-0427 du lien doit rester. La référence attendue pour la France est le bloc 6 à la ligne 11, sous Atlas France › Escalade. La cellule B2 de la ligne 30 donne 12 heures pour Opale.

Après `make install`, exécuter depuis un dépôt avec l’historique complet. Les deux processus vérifient le même fichier et effectuent 500 lectures en mémoire après une lecture initiale. La version antérieure correspond au parent du commit qui ajoute le lecteur Markdown dédié.

```sh
set -eu
echo '9582465d7d1f495e96ed35028c3b9d18c46ea09343e817aba0ffddc9163ec899  tests/data/support.md' | shasum -a 256 -c -
mkdir -p .local
scratch=$(mktemp -d .local/markdown.XXXXXX)
first=$(git log -1 --format=%H --diff-filter=A -- service/markdown_source.py)
test -n "$first"
git worktree add --detach "$scratch/old" "$first^"
PYTHONPATH="$scratch/old" .venv/bin/python docs/validation/fixtures/bench_markdown.py before
PYTHONPATH=. .venv/bin/python docs/validation/fixtures/bench_markdown.py
git worktree remove "$scratch/old"
rmdir "$scratch"
```

## Extraction et recherche

Sur Mac Apple M5 Pro, Python 3.12.16, le découpage par expression régulière donnait 5 passages sans ligne et gardait les cinq marqueurs privés. Les 16 passages obtenus avec `markdown-it-py` 4.3.0 (MIT, déjà utilisé pour les articles) ne contiennent aucun marqueur. Médiane de 25,54 à 363,54 µs, centile 95 au rang 475 de 27,92 à 492,17 µs. CPU cumulé de 14,62 à 200,56 ms et pic résident du processus de 39 223 296 à 42 516 480 octets. L’ouverture du processus, le stockage et l’indexation sont exclus. Aucune nouvelle bibliothèque requise.

Avec PostgreSQL et les modèles déterministes, « Quel délai pour le support P1 France ? » et « France P1 support delay? » ciblent la phrase de la ligne 11, seule et rattachée au bon chemin. Dans la version précédente, le texte était présent mais la preuve exacte manquait parmi les cinq premières pour les deux questions. Le nouveau lecteur place la preuve au premier rang pour les deux questions en lexical et hybride. Le corpus commun conserve 5/6 et 6/6.

## Contrôles et limites

Dans `make check`, suivre `tests/test_markdown_sources.py`, `tests/test_word_sources.py`, `tests/test_word_migration.py`, `tests/upgrade.py` et `web/tests/word-sections.spec.ts`. Vérifier les versions retirées, les brouillons avec et sans original, l’accès après révocation et les réponses antérieures. Le lecteur ne produit aucun HTML. Le code littéral peut contenir des exemples d’instructions et reste consultable. Les images, annotations HTML et destinations de liens ne deviennent pas du texte de preuve. Pour une page avec HTML actif ou une grille irrégulière, fournir une copie statique vérifiée.
