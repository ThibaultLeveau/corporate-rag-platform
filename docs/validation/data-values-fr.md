# Vérifier une valeur et son chemin dans un fichier de données

## Témoins et comparaison

Les six fichiers de 165 à 205 octets décrivent les mêmes cinq valeurs. Pour la clé Support P1, le délai est de 45 minutes en Belgique et 15 en France. Le ticket français est INC-0427. Vérifier le [pointeur](https://www.rfc-editor.org/rfc/rfc6901) `/Atlas France/Support P1`, la ligne 7 en JSON, 2 en [JSON Lines](https://jsonlines.org/) et 6 dans les autres fichiers. L’enregistrement JSONL vaut 2. Les marqueurs MASKED dans les commentaires de configuration ne doivent figurer ni dans le contexte ni dans l’aperçu.

Le script compare la lecture historique, les nouveaux blocs et une référence sémantique. Les références utilisent json, [tomllib](https://docs.python.org/3.12/library/tomllib.html), [configparser](https://docs.python.org/3.12/library/configparser.html) et la lecture sûre de PyYAML sur les seuls témoins fixes. Elles confirment les valeurs sans produire les repères physiques. L’application consomme les [événements YAML](https://pyyaml.org/wiki/PyYAMLDocumentation) avant toute construction d’objet. [PyYAML 6.0.4](https://pypi.org/project/PyYAML/6.0.4/) sous licence MIT était déjà installé par la chaîne de dépendances de tokenizers. Le projet verrouille son usage direct et réserve types-PyYAML aux contrôles de typage.

Après `make install`, exécuter depuis une copie complète du dépôt sur Mac.

```sh
set -eu
mkdir -p .local
shasum -a256 -c - <<'HASHES'
dbba12288f317c8e458f9b12d658363b2f77e2fe4718ea5141bb1df870bc0a33  tests/data/support.json
4fa765cf83579c9ab0741a519efb63bfb92623070a2d35d551c8c516a00eb8bb  tests/data/support.jsonl
9c3cb99d6fad1a556acc3ffc62afbb6cbb01312152a5374bd0286520218decaa  tests/data/support.yaml
9c3cb99d6fad1a556acc3ffc62afbb6cbb01312152a5374bd0286520218decaa  tests/data/support.yml
e895601d17269dae1be01be327c0db2149a6a06298dd7c24b5c09e4823d6b652  tests/data/support.toml
c849ef94286fd5d1ed53698e4dd8e09f1cb1f5d809d427be509b81bb166a7408  tests/data/support.ini
HASHES
first=$(git log -1 --format=%H --diff-filter=A -- service/data_sources.py)
test -n "$first"
scratch=$(mktemp -d .local/data-values.XXXXXX)
git worktree add --detach "$scratch/old" "$first^"
for fmt in json jsonl yaml yml toml ini; do
  PYTHONPATH="$scratch/old" .venv/bin/python -P docs/validation/fixtures/bench_data.py before "$fmt"
  PYTHONPATH=. .venv/bin/python -P docs/validation/fixtures/bench_data.py current "$fmt"
  PYTHONPATH=. .venv/bin/python -P docs/validation/fixtures/bench_data.py reference "$fmt"
done
git worktree remove "$scratch/old"
rmdir "$scratch"
```

## Coût mesuré

Apple M5 Pro, Python 3.12.16. Après une lecture de chauffe, chaque processus effectue 250 lectures en mémoire. Médiane et p95 par lecture, CPU pour la boucle, mémoire maximale du processus complet. La référence sémantique inclut moins de modules. Ces mesures n’incluent ni le démarrage du worker, ni l’indexation, ni les appels au modèle.

| Lecture | Éléments | Médiane µs | p95 µs | CPU ms | Pic en octets |
| --- | --- | --- | --- | --- | --- |
| json · avant | 1 | 8,46 | 9,79 | 2,28 | 39256064 |
| json · après | 5 | 73,52 | 80,0 | 18,68 | 39256064 |
| json · référence | 5 | 1,17 | 1,33 | 0,34 | 17514496 |
| jsonl · avant | 1 | 8,71 | 9,21 | 2,25 | 39174144 |
| jsonl · après | 5 | 69,81 | 73,79 | 17,76 | 39272448 |
| jsonl · référence | 5 | 1,96 | 2,21 | 0,54 | 17612800 |
| yaml · avant | 1 | 6,92 | 7,38 | 1,8 | 39469056 |
| yaml · après | 5 | 186,92 | 199,33 | 47,44 | 40550400 |
| yaml · référence | 5 | 136,58 | 147,04 | 34,59 | 18743296 |
| yml · avant | 1 | 6,88 | 7,25 | 1,79 | 39239680 |
| yml · après | 5 | 187,79 | 198,96 | 47,49 | 40615936 |
| yml · référence | 5 | 139,46 | 161,96 | 35,93 | 18792448 |
| toml · avant | 1 | 20,08 | 21,17 | 5,13 | 39141376 |
| toml · après | 5 | 96,69 | 196,5 | 27,23 | 39256064 |
| toml · référence | 5 | 12,12 | 12,58 | 3,1 | 17596416 |
| ini · avant | 1 | 30,42 | 56,92 | 8,57 | 39190528 |
| ini · après | 5 | 93,27 | 125,25 | 24,73 | 39387136 |
| ini · référence | 5 | 26,38 | 52,67 | 7,48 | 17711104 |

La taille de l’image locale du worker arm64, avec l’interface et les guides, passe de 260 624 830 à 261 175 779 octets au premier contrôle en navigateur.

## Recherche et limites

Dans `make check`, examiner `tests/test_data_readers.py`, `tests/test_data_paths.py`, `tests/test_word_migration.py`, `tests/upgrade.py`, `web/tests/data-values.spec.ts` et les cURL. Pour « Quel délai pour le support P1 France ? » et « France P1 support delay? », le bloc isolant la valeur française manquait dans les cinq premiers résultats des six formats. L’ancien résultat réunissait tous les pays. Avec les lecteurs structurés, la bonne valeur arrive en tête des douze recherches, en lexical comme en hybride. Le corpus commun conserve un Recall@5 de 5/6 en lexical et de 6/6 en hybride. Le document de l’équipe sœur reste absent.

Vérifier la perte d’accès pendant une session, y compris au contexte. Deux enregistrements qui partagent le même chemin gardent leurs propres voisins. Contrôler les indices à partir de zéro, le codage ~1 de la barre oblique et ~0 du tilde. Les affectations TOML partagent leur plage de lignes avec toutes les valeurs imbriquées. Les scalaires YAML sont lus comme du texte, sans exécuter les balises. Un export sans alias, sans héritage INI et sans doublons peut être nécessaire. Expurger les secrets avant l’import dans tous les cas.
