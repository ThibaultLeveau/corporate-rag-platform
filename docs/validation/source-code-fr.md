# Vérifier la déclaration citée dans le code

## Corpus

Les 17 fichiers support totalisent 6 344 octets. Chaque témoin contient le délai belge de 45 minutes, le délai français de 15 minutes pour INC-0427, un ancien délai de 999 minutes en commentaire et une URL littérale dans un autre bloc. Vérifier les lignes de support_france, de l’alias SQL ou du sélecteur CSS. Le texte en commentaire doit disparaître et l’URL doit rester du texte. Aucun programme n’est lancé.

## Reproduction

Après `make install`, exécuter depuis la racine d’une copie complète. Le dossier temporaire permet de tester le lecteur précédent sur les mêmes octets.

```sh
set -eu
mkdir -p .local
set -- tests/data/support.py tests/data/support.js tests/data/support.ts tests/data/support.tsx tests/data/support.jsx tests/data/support.sql tests/data/support.java tests/data/support.sh tests/data/support.css tests/data/support.go tests/data/support.rs tests/data/support.c tests/data/support.cpp tests/data/support.h tests/data/support.cs tests/data/support.php tests/data/support.rb
test "$(shasum -a256 "$@" | shasum -a256 | cut -c1-64)" = "1d89bdc25594f4ec53904a18933ed62678cfb6a8ae6806be6d1b9704320ad64d"
first=$(git log -1 --format=%H --diff-filter=A -- service/source_code.py)
test -n "$first"
scratch=$(mktemp -d .local/source.XXXXXX)
git worktree add --detach "$scratch/old" "$first^"
bench=docs/validation/fixtures/bench_code.py
PYTHONPATH="$scratch/old" .venv/bin/python -P "$bench" before
PYTHONPATH=. .venv/bin/python -P "$bench" pygments
PYTHONPATH=. .venv/bin/python -P "$bench" current
git worktree remove "$scratch/old"
rmdir "$scratch"
```

## Lecteurs et mesures

[Tree-sitter](https://tree-sitter.github.io/py-tree-sitter/) lit la structure et les bornes en octets sans construire le projet. Les paquets locaux sous licence MIT sont verrouillés dans uv.lock. La grammaire JavaScript sert aussi pour JSX, TypeScript pour TSX et C pour les en-têtes .h.

`tree-sitter==0.27.0`, `tree-sitter-python==0.25.0`, `tree-sitter-javascript==0.25.0`, `tree-sitter-typescript==0.23.2`, `tree-sitter-sql==0.3.13`, `tree-sitter-java==0.23.5`, `tree-sitter-bash==0.25.1`, `tree-sitter-css==0.25.0`, `tree-sitter-go==0.25.0`, `tree-sitter-rust==0.24.2`, `tree-sitter-c==0.24.2`, `tree-sitter-cpp==0.23.4`, `tree-sitter-c-sharp==0.24.0`, `tree-sitter-php==0.25.2`, `tree-sitter-ruby==0.23.1`.

[Pygments](https://pygments.org/docs/quickstart/) 2.21.0 sous licence BSD à deux clauses fournit le témoin lexical dans l’environnement de développement. Il repère les commentaires de ces exemples. Le flux de jetons seul ne délimite pas le bloc englobant. Les paquets Tree-sitter installés avec leurs fichiers de support occupent 37 237 412 octets sur ce Mac.

Sur Apple M5 Pro, Python 3.12.16, effectuer une chauffe puis cent lectures du corpus en mémoire par processus. La première mesure compte les fichiers sans leurre avec l’URL préservée. La seconde exige la bonne déclaration, ses lignes exactes, le délai français seul et le bon identifiant. Les durées médiane et p95 portent sur une lecture du corpus. Le CPU couvre les cent lectures et le pic porte sur le processus.

| Lecteur | Sans leurre | Repères exacts | Médiane ms | p95 ms | CPU ms | Pic en octets |
| --- | --- | --- | --- | --- | --- | --- |
| before | 0 | 0 | 0.190 | 0.195 | 19.17 | 39 092 224 |
| pygments | 17 | 0 | 1.630 | 1.738 | 164.53 | 50 085 888 |
| current | 17 | 17 | 1.250 | 1.433 | 128.07 | 47 988 736 |

La taille de l’image locale du worker arm64, avec l’interface et les guides, passe de 261 573 846 à 266 216 340 octets au premier contrôle en navigateur.

## Recherche et limites

Dans `make check`, examiner `tests/test_source_code.py`, `tests/test_word_migration.py`, `tests/upgrade.py`, les exemples cURL et `web/tests/data-values.spec.ts`. Interroger sur le délai du support P1 France dans les deux langues. Avant, le texte mélangeait les deux délais et le commentaire dans les 34 cas. Le Recall@5 de la déclaration exacte passe de 0/34 à 34/34. La bonne fonction, règle ou instruction arrive en tête en lexical et hybride. Sur le corpus commun la recherche conserve 5/6 et 6/6.

Vérifier le refus après révocation et l’indisponibilité des versions retirées. Les déclarations imbriquées restent dans la première déclaration englobante. Les commentaires sont remplacés par des espaces en conservant les lignes. Les chaînes de documentation restent lisibles. Un fichier syntaxiquement complet peut rester ambigu selon le dialecte SQL ou le préprocesseur. Ce contrôle ne valide ni la compilation ni le comportement à l’exécution. Retirer les secrets du fichier avant de l’envoyer.
