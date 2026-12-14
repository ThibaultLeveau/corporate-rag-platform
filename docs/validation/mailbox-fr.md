# Vérifier le message et la pièce d’une boîte MBOX

## Témoin

Exécuter `python docs/validation/fixtures/make_mbox.py`. Les deux messages de `tests/data/support.mbox` (2 747 octets) ont les mêmes informations visibles d’en-tête et deux pièces nommées Délais.txt chacun. Seul le message 2 donne le délai France. Vérifier la première ligne de sa seconde pièce et le ticket INC-0427, sans les tickets INC-0008 et INC-0472. La boîte partage une seule version et une seule audience.

Le lecteur vérifie les [séparateurs de message](https://www.rfc-editor.org/rfc/rfc4155.html#section-2) et applique la [convention mboxrd](https://manpages.debian.org/bookworm/mutt/mbox.5.en.html) aux lignes du corps commençant par des chevrons devant From. Pour des conventions différentes ou un en-tête Content-Length, exporter des fichiers EML. Les enveloppes de transport et les destinataires ne servent pas à la recherche. Vérifier les lignes avec fins LF et CRLF. Un message illisible ou chiffré interrompt la lecture. Publier séparément les éléments vérifiés.

## Mesures

Après `make install`, exécuter depuis la racine d’une copie complète.

```sh
set -eu
mkdir -p .local
shasum -a256 -c - <<'HASH'
b27903653cdefcd309107526815e1b35b469cbaa770ec9063cbf35b06cf2013a  tests/data/support.mbox
HASH
first=$(git log -1 --format=%H --diff-filter=A -- service/mbox.py)
test -n "$first"
scratch=$(mktemp -d .local/mbox.XXXXXX)
git worktree add --detach "$scratch/old" "$first^"
bench=docs/validation/fixtures/bench_mbox.py
PYTHONPATH="$scratch/old" .venv/bin/python -P "$bench" before
PYTHONPATH=. .venv/bin/python -P "$bench" stdlib
PYTHONPATH=. .venv/bin/python -P "$bench" current
git worktree remove "$scratch/old"
rmdir "$scratch"
```

La version initiale refuse MBOX. Le temps correspondant mesure ce refus. La référence [mailbox.mbox de Python 3.12](https://docs.python.org/3.12/library/mailbox.html#mbox) sous licence PSF lit le fichier local et le module email reconnaît les deux pièces. Le lecteur du produit se limite aux octets reçus, utilise email et produit aussi les repères vérifiés. Aucune nouvelle dépendance. Pour valider le repère, le script exige le numéro du message, celui de la pièce, son nom, son type et sa ligne sans témoin privé ni adresse de transport. Les mesures sur Mac portent sur 250 lectures après échauffement, hors OCR et inférence. Le pic résident inclut Python.

| Mode | Texte | Repère | Médiane µs | P95 µs | CPU total ms | RSS max octets |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| before | 0 | 0 | 0.83 | 0.96 | 0.24 | 44761088 |
| stdlib | 1 | 0 | 2204.17 | 2693.29 | 565.75 | 39829504 |
| current | 1 | 1 | 5412.69 | 6391.92 | 1383.01 | 43466752 |

La taille de l’image locale du worker arm64, avec l’interface et les guides, passe de 267 417 603 à 267 681 880 octets au premier contrôle en navigateur.

## Recherche et accès

Dans `make check`, contrôler `tests/test_mbox.py`, `tests/test_mail_parts.py`, la migration 0074, les exemples cURL et `web/tests/data-values.spec.ts`. Le Recall@5 de la pièce attendue passe de 0/2 à 2/2. Le bon délai arrive en tête en lexical et hybride. Sur le corpus commun la recherche conserve 5/6 et 6/6. Vérifier la pagination avant l’ouverture de la zone PDF dans la deuxième page de résultats. L’aperçu seul et le retrait des droits bloquent la lecture de cette zone.
