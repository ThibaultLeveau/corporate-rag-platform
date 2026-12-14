# Contrôler les pièces homonymes d’un courriel

## Message fictif

Recréer `tests/data/support.eml` avec `python docs/validation/fixtures/make_mail.py`. Le courriel de 1 315 octets contient deux variantes du corps et deux pièces nommées Délais.txt. Chercher le délai du support P1 France dans le message 1, pièce 2, ligne 1. Les 15 minutes et le ticket INC-0427 sont dans la même pièce. Les 45 minutes et INC-0472 sont dans la première. MAIL-782 vient du corps. Le contexte de la seconde pièce ne doit contenir que ses deux paragraphes.

L’[auteur déclaré](https://www.rfc-editor.org/rfc/rfc5322.html#section-3.6.2) et la date ne sont pas authentifiés. La politique de lecture préfère le texte simple parmi les [variantes MIME](https://www.rfc-editor.org/rfc/rfc2046.html#section-5.1.4) et sélectionne la [racine liée](https://www.rfc-editor.org/rfc/rfc2387.html#section-3.2). Aucun accès aux ressources distantes. Le [nom de fichier](https://www.rfc-editor.org/rfc/rfc2183.html#section-2.3) ne sert jamais de chemin. Les pièces écartées gardent un rang et un motif. Le message original peut encore contenir leurs données.

## Reproduire les mesures

Après `make install`, exécuter depuis la racine d’une copie complète.

```sh
set -eu
mkdir -p .local
shasum -a256 -c - <<'HASH'
21a20a17bb6cf5831eb58e18573b35120b26d0f1ac13b1815a57b1b9b4030cc4  tests/data/support.eml
HASH
first=$(git log -1 --format=%H --diff-filter=A -- service/rfc822.py)
test -n "$first"
scratch=$(mktemp -d .local/mail.XXXXXX)
git worktree add --detach "$scratch/old" "$first^"
bench=docs/validation/fixtures/bench_mail.py
PYTHONPATH="$scratch/old" .venv/bin/python -P "$bench" before
PYTHONPATH=. .venv/bin/python -P "$bench" stdlib
PYTHONPATH=. .venv/bin/python -P "$bench" current
git worktree remove "$scratch/old"
rmdir "$scratch"
```

Les trois méthodes utilisent [email de Python 3.12](https://docs.python.org/3.12/library/email.message.html), licence PSF. Le lecteur précédent ignorait les pièces. La référence stdlib lit le texte sélectionné et les pièces de premier niveau avec get_body et iter_attachments. Elle ne produit pas les repères du produit. Le lecteur retenu vérifie la structure, les signatures et les limites puis utilise les adaptateurs existants sans nouvelle dépendance. Pour valider le repère, le script exige le bon numéro, le nom, le type, la ligne et l’absence du témoin privé. Mesures locales macOS sur 250 lectures après échauffement, hors création du processus. RSS inclut l’interpréteur. Les temps ne prédisent pas le coût de l’OCR d’une pièce.

| Mode | Texte | Repère | Médiane µs | P95 µs | CPU total ms | RSS max octets |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| before | 0 | 0 | 980.04 | 1176.88 | 252.26 | 40615936 |
| stdlib | 1 | 0 | 1195.33 | 1444.33 | 308.39 | 39419904 |
| current | 1 | 1 | 2633.46 | 3761.96 | 697.75 | 43204608 |

La taille de l’image locale du worker arm64, avec l’interface et les guides, passe de 266 587 071 à 267 177 672 octets au premier contrôle en navigateur.

## Recherche et accès

Dans `make check`, contrôler `tests/test_mail_parts.py`, les migrations dans `tests/upgrade.py` et `tests/test_word_migration.py`, les exemples cURL et `web/tests/data-values.spec.ts`. Le Recall@5 de la pièce attendue passe de 0/2 à 2/2. Les recherches lexicale et hybride retrouvent la première ligne au premier rang. Les scores du corpus commun restent à 5/6 et 6/6. Vérifier aussi la collision de cellules de deux CSV, l’accès à une région de PDF placé dans une pièce d’article et les refus sur les versions remplacées ou en aperçu seul.
