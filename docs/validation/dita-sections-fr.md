# Distinguer une consigne DITA d’un libellé de carte

## Témoins et repères

Dans `tests/data/support.dita`, viser le paragraphe France du sujet support à la ligne 14. Dans `tests/data/support.ditamap`, viser le [titre de navigation](https://docs.oasis-open.org/dita/dita/v1.3/os/part1-base/langRef/base/topicref.html) à la ligne 11. Les deux portent l’identifiant fr et mentionnent 15 minutes. Leur texte est identique. Un titre de carte peut être périmé. Ne jamais le présenter comme extrait du sujet lié.

Contrôler le chemin Atlas › France et le ticket voisin INC-0427. Vérifier que les 45 minutes de Belgique, les brouillons, les chemins cibles et les ressources privées restent hors contexte. Un [identifiant local](https://docs.oasis-open.org/dita/dita/v1.3/os/part1-base/archSpec/base/uri-based-addressing.html) peut se répéter dans deux sujets différents. Une répétition ambiguë dans le même sujet déclenche un refus.

## Reproduction et mesures

Après `make install`, exécuter depuis la racine d’une copie complète.

```sh
set -eu
mkdir -p .local
shasum -a256 -c - <<'HASH'
48251e0f17629cf5f668fa0e9078d17d6a374e4303fa1219ba41952debb567fe  tests/data/support.dita
0b8846d2c62ea52101ca05f664131b7fae6294df82a123cd76f48555d9ccb929  tests/data/support.ditamap
HASH
first=$(git log -1 --format=%H --diff-filter=A -- service/dita_tree.py)
test -n "$first"
scratch=$(mktemp -d .local/dita.XXXXXX)
git worktree add --detach "$scratch/old" "$first^"
bench=docs/validation/fixtures/bench_dita.py
PYTHONPATH="$scratch/old" .venv/bin/python -P "$bench" before
PYTHONPATH=. .venv/bin/python -P "$bench" dom
PYTHONPATH=. .venv/bin/python -P "$bench" current
git worktree remove "$scratch/old"
rmdir "$scratch"
```

Les trois lecteurs utilisent [defusedxml 0.7.1](https://pypi.org/project/defusedxml/) sous licence PSF. Le parcours précédent fusionnait les paragraphes. La comparaison minidom cherche uniquement fr dans les deux structures connues, après retrait de la déclaration publique. Elle ne donne pas les lignes. Le lecteur SAX conserve les blocs, les étapes et les lignes, sans nouvelle dépendance. Pour valider le repère, le script exige le texte isolé, le bon identifiant, les titres et les deux bornes de ligne. Il exclut aussi les leurres masqués.

Sur Mac Apple M5 Pro avec Python 3.12.16, effectuer une chauffe puis 250 lectures en mémoire par fichier et par mode. Mesurer la médiane et le p95 par lecture, le CPU sur la boucle et le pic résident par processus. Les durées excluent les vecteurs.

| Lecture | Format | Octets | Texte exact | Repère exact | Médiane µs | p95 µs | CPU ms | Pic en octets |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| before | dita | 773 | 0 | 0 | 49.79 | 101.08 | 14.69 | 38912000 |
| before | ditamap | 970 | 0 | 0 | 40.46 | 64.33 | 10.89 | 38912000 |
| dom | dita | 773 | 1 | 0 | 41.1 | 67.21 | 11.48 | 41451520 |
| dom | ditamap | 970 | 1 | 0 | 41.25 | 46.75 | 10.53 | 41451520 |
| current | dita | 773 | 1 | 1 | 172.46 | 260.62 | 46.17 | 40828928 |
| current | ditamap | 970 | 1 | 1 | 163.38 | 287.62 | 45.31 | 40828928 |

La taille de l’image locale du worker arm64, avec l’interface et les guides, passe de 266 426 438 à 266 668 518 octets au premier contrôle en navigateur.

## Recherche et refus

Dans `make check`, contrôler `tests/test_dita_sources.py`, les migrations dans `tests/upgrade.py` et `tests/test_word_migration.py`, les commandes cURL et `web/tests/data-values.spec.ts`. Interroger sur le délai du support P1 France dans les deux langues. Le Recall@5 du passage attendu passe de 0/4 à 4/4. Les deux lecteurs retrouvent leur preuve au premier rang en lexical et hybride. Sur le corpus commun la recherche conserve 5/6 et 6/6. Vérifier l’aperçu seul, les pièces jointes, le refus après révocation et les retraits en 0070. Les entités et les DTD personnalisées sont refusées. Aucune cible n’est téléchargée.
