# Vérifier deux pièces Outlook homonymes

## Témoin

Exécuter `python -m tests.outlook_files` pour recréer `tests/data/support.msg` (5 120 octets). Ce conteneur CFB v3 synthétique contient une note IPM.Note, deux [stockages de pièces](https://learn.microsoft.com/en-us/openspecs/exchange_server_protocols/ms-oxmsg/8590d60d-4173-4ca8-9cb2-190aae006fbd) et un destinataire privé. L’objet est Atlas · Permanence. L’[heure d’envoi déclarée](https://learn.microsoft.com/da-dk/office/client-developer/outlook/mapi/pidtagclientsubmittime-canonical-property) est le 17 mars 2026 à 8 h UTC. L’auteur indiqué est Léa Martin. Le premier Délais.txt indique 45 minutes pour la Belgique, le second 15 minutes pour la France et le ticket INC-0427.

Contrôler la [méthode de stockage](https://learn.microsoft.com/en-us/office/client-developer/outlook/mapi/pidtagattachmethod-canonical-property) et le [masquage](https://learn.microsoft.com/en-us/office/client-developer/outlook/mapi/pidtagattachmenthidden-canonical-property) avant d’ouvrir les octets. Vérifier que les fichiers liés, objets incorporés, messages imbriqués et éléments de présentation ne donnent pas de texte. Seul le rang et le motif d’exclusion peuvent apparaître. Les propriétés d’un enfant ne doivent pas fournir le corps du message.

## Mesures

Depuis la racine d’une copie complète après `make install`, exécuter ce contrôle indépendant en ligne sur le seul témoin fictif. Le répertoire affiché contient l’installation de comparaison. Il reste hors du produit.

```sh
set -eu
mkdir -p .local
shasum -a256 -c - <<'HASH'
4a4434669f7002dee595ffe9152e609cf5b6d7d6cbef3f663c148fa7f6730e21  tests/data/support.msg
HASH
first=$(git log -1 --format=%H --diff-filter=A -- tests/outlook_files.py)
test -n "$first"
scratch=$(mktemp -d .local/msg.XXXXXX)
git worktree add --detach "$scratch/old" "$first^"
bench=docs/validation/fixtures/bench_outlook.py
PYTHONPATH="$scratch/old" .venv/bin/python -P "$bench" before
npm install --prefix "$scratch" --ignore-scripts --no-fund --no-audit @kenjiuno/msgreader@1.29.0
NODE_PATH="$PWD/$scratch/node_modules" node docs/validation/fixtures/bench_outlook.cjs
PYTHONPATH=. .venv/bin/python -P "$bench" current
git worktree remove "$scratch/old"
printf "%s\n" "$scratch"
```

Le lecteur antérieur avec [olefile 0.47](https://pypi.org/project/olefile/0.47/) sous licence BSD lit le texte principal. [MsgReader 1.29.0](https://github.com/HiraokaHyperTools/msgreader) sous licence Apache-2.0 confirme l’objet, l’auteur, la date et les deux fichiers dans l’ordre attendu. Son rôle est de lire le conteneur. Le lecteur du produit réutilise olefile et contrôle aussi le texte, la première ligne, le nom, le type, le rang et l’absence du témoin privé. Aucune nouvelle dépendance du service. L’ouverture dans Outlook reste à vérifier.

Mesures sur Mac pour 250 lectures après échauffement. Les processus sont distincts et les interpréteurs différents. Le CPU cumule tous les threads. Le pic résident inclut le moteur du langage. Ces coûts excluent l’OCR et l’inférence.

| Mode | Texte | Repère | Médiane µs | P95 µs | CPU total ms | RSS max octets |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| before | 0 | 0 | 92.21 | 148.75 | 25.20 | 39796736 |
| msgreader | 1 | 0 | 72.73 | 161.58 | 35.71 | 51806208 |
| current | 1 | 1 | 353.27 | 454.25 | 92.52 | 43794432 |

La taille de l’image locale du worker arm64, avec l’interface et les guides, passe de 267 177 672 à 267 417 603 octets au premier contrôle en navigateur.

## Recherche et accès

Dans `make check`, vérifier les deux questions de `tests/test_mail_parts.py`, les refus de `tests/test_outlook_files.py`, la migration 0073 et les exemples cURL. Le Recall@5 de la pièce attendue passe de 0/2 à 2/2. Le bon délai arrive premier en lexical et hybride. Sur le corpus commun la recherche conserve 5/6 et 6/6. Ouvrir la seconde pièce dans `web/tests/data-values.spec.ts` et le corps seul dans `web/tests/formats.spec.ts`. Un article avec une pièce non téléchargeable ne donne aucun accès à la zone du PDF intégré.
