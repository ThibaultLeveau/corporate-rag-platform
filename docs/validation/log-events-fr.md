# Contrôler une citation de journal

## Données

Le journal fictif de 219 octets contient trois événements. Les deux premiers ont exactement le même horodatage. L’événement belge annonce 45 minutes pour INC-0472. Le deuxième indique 15 minutes pour INC-0427 en France sur les lignes 5 à 7. La ligne 8 relève de SYS-0442. Le grand témoin de 22 300 octets alterne cent exemplaires à fins de ligne LF et CRLF. Vérifier les 100 occurrences indépendantes du deuxième événement et leurs bornes, en comptant les lignes vides.

Après `make install`, exécuter depuis une copie complète du dépôt sur Mac.

```sh
set -eu
mkdir -p .local
echo 'd93b25abe016690361b8b1ad9bfb0a1d38931ae7379e1552cdbf92c4d60dbd06  tests/data/support.log' | shasum -a256 -c -
first=$(git log -1 --format=%H --diff-filter=A -- service/log_events.py)
test -n "$first"
scratch=$(mktemp -d .local/log-events.XXXXXX)
git worktree add --detach "$scratch/old" "$first^"
PYTHONPATH="$scratch/old" .venv/bin/python -P docs/validation/fixtures/bench_logs.py before
PYTHONPATH=. .venv/bin/python -P docs/validation/fixtures/bench_logs.py current
git worktree remove "$scratch/old"
rmdir "$scratch"
```

## Mesures

Sur Apple M5 Pro, Python 3.12.16, après une lecture de chauffe, effectuer 250 lectures du petit fichier puis 25 du grand en mémoire. Les durées médiane et p95 portent sur une lecture, le CPU sur la boucle et le pic sur le processus. Un passage exact contient tout l’événement français et aucun autre.

| Lecture | Événements | Passages | Exacts | Médiane µs | p95 µs | CPU ms | Pic en octets |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Avant | 3 | 1 | 0 | 7,33 | 7,92 | 1,91 | 38846464 |
| Après | 3 | 3 | 1 | 32,12 | 40,71 | 8,68 | 38862848 |
| Avant | 300 | 40 | 0 | 606,25 | 735,79 | 15,72 | 39272448 |
| Après | 300 | 300 | 100 | 3287,25 | 4382,25 | 87,25 | 41861120 |

La taille de l’image locale du worker arm64, avec l’interface et les guides, passe de 261 175 779 à 261 573 846 octets au premier contrôle en navigateur. La lecture utilise uniquement la bibliothèque standard. L’indexation du grand fichier demande davantage de passages. Les mesures excluent l’envoi, les embeddings et la base.

## Contrôles et limites

Dans `make check`, vérifier `tests/test_log_events.py`, les exemples cURL et `web/tests/data-values.spec.ts`. Interroger sur le délai du support P1 France dans les deux langues. Le Recall@5 de l’événement exact passe de 0/2 à 2/2. Le deuxième événement arrive premier en lexical et hybride. Sur le corpus commun la recherche conserve 5/6 et 6/6. Vérifier les refus hors équipe et organisation, la révocation, deux pièces avec le même numéro d’événement et un message réparti sur plusieurs passages.

Les lignes de continuation sont reconnues par indentation. Des journaux non indentés peuvent donner plusieurs événements pour une seule opération. Les traces entrelacées nécessitent un export délimité. Un horodatage ne vaut ni clé unique ni preuve de fuseau horaire. Ne jamais fournir un journal réel à ce scénario.
