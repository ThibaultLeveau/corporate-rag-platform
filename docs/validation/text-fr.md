# Numéros de ligne des fichiers TXT

## Témoin et méthode

Les 290 octets de `tests/data/support.txt` décrivent une convention de support fictive. Les deux chapitres utilisent le même intertitre. La ligne 5 fixe un délai de 45 minutes en Belgique. La ligne 11 donne les 15 minutes en France, la ligne 13 la référence INC-0427. La ligne 23 conserve l’identifiant technique, les signes et la virgule décimale.

Après `make install`, exécuter ces commandes avec l’historique Git complet. La première lecture utilise la révision précédant le lecteur TXT dédié. Chaque processus vérifie la même source avant de chronométrer 500 lectures en mémoire.

```sh
set -eu
echo 'f5e05a6da09b68bae0fc66e2a5734b2e680e16a68451e9e5f9ecba6d3391af2d  tests/data/support.txt' | shasum -a 256 -c -
mkdir -p .local
scratch=$(mktemp -d .local/text.XXXXXX)
first=$(git log -1 --format=%H --diff-filter=A -- service/plain_text.py)
test -n "$first"
git worktree add --detach "$scratch/old" "$first^"
PYTHONPATH="$scratch/old" .venv/bin/python docs/validation/fixtures/bench_text.py before
PYTHONPATH=. .venv/bin/python docs/validation/fixtures/bench_text.py
git worktree remove "$scratch/old"
rmdir "$scratch"
```

## Mesures

Sur Mac Apple M5 Pro, Python 3.12.16, le lecteur initial donne 7 blocs sans ligne. Le nouveau en donne 12 avec plage physique, dont le bloc 6 à la ligne 11. Les médianes sont 24,71 et 115,08 µs, les 95ᵉ centiles au rang 475 sont 27,71 et 159,25 µs. Les temps CPU cumulés sont 14,80 et 68,23 ms, les pics mémoire du processus 39 206 912 et 39 108 608 octets. Ces mesures locales excluent l’ouverture du processus, le stockage et l’indexation. Aucun paquet supplémentaire.

Sur PostgreSQL avec le modèle de test, « Quel délai pour le support P1 France ? » et « France P1 support delay? » visent le seul passage de la ligne 11 sous Atlas France › Escalade. Avant, chapitre et phrase étaient regroupés. Le texte utile était présent mais la preuve exacte manquait parmi les cinq premiers pour les deux questions. Avec les nouveaux repères, elle arrive première dans les deux langues, en lexical et en hybride. Le corpus commun conserve 5/6 et 6/6.

## Reproduction et limites

Dans `make check`, suivre `tests/test_word_sources.py`, `tests/test_text_sources.py`, `tests/test_source_blocks.py` et `web/tests/word-sections.spec.ts`. Vérifier le refus hors équipe et après révocation. Tester aussi le texte sans titre, les terminaisons de ligne mixtes, le passage long, les octets invalides, la copie déplacée puis restaurée et les pièces de même contenu. Les lignes portent sur le bloc entier. Les balises restent du texte. Les autres conventions de titres, la mise en forme et les pièces intégrées ne sont pas interprétées.
