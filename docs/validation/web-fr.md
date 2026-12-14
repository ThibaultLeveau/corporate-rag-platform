# Vérifier les sources web et les chapitres EPUB

## Données et contrôles indépendants

Le générateur produit trois pages identiques de 1 069 octets et un EPUB de 3 482 octets. Chacun des deux chapitres contient « Atlas France › Escalade » et une cellule B2 pour Opale. Dans le chapitre 1, on trouve OPS-001 et 48 heures. Dans le chapitre 2, on trouve INC-0427 et 12 heures. Le délai de support de 15 minutes appartient au bloc 6 du chapitre 2, ligne 11. Le support en Belgique annonce 45 minutes.

Après `make install`, exécuter ces commandes sur les seuls témoins synthétiques. Le scénario Chromium intercepte les trois pages et bloque toute autre requête. Chaque page contient six marqueurs MASKED invisibles. Le test vérifie chacun dans la mise en page effective, puis compare les captures. Le livre suit l’[ordre de lecture EPUB](https://www.w3.org/TR/epub-33/) et utilise une feuille de style déclarée dans son manifeste. [EPUBCheck 5.4.0](https://github.com/w3c/epubcheck/releases/tag/v5.4.0) a validé le fichier sans erreur ni avertissement. Il utilise une licence BSD à trois clauses et reste hors des images de l’application.

```sh
set -eu
mkdir -p .local
.venv/bin/python docs/validation/fixtures/make_web.py
shasum -a256 -c - <<'HASHES'
2e7041f3b30dbf101a163c257d1d85676f20c9a28be1444b296676cfeff2dbe3  tests/data/support.html
2e7041f3b30dbf101a163c257d1d85676f20c9a28be1444b296676cfeff2dbe3  tests/data/support.htm
2e7041f3b30dbf101a163c257d1d85676f20c9a28be1444b296676cfeff2dbe3  tests/data/support.xhtml
ba6b7368c24e2c4a4237ced62963e6195539084975ebe885d282dc4a21260131  tests/data/support.epub
HASHES
node docs/validation/fixtures/render_web.cjs
cmp .local/ref-html.png .local/ref-htm.png
cmp .local/ref-html.png .local/ref-xhtml.png
curl --proto '=https' --proto-redir '=https' -fsSL --connect-timeout 12 --max-time 180 -o .local/epubcheck.zip https://github.com/w3c/epubcheck/releases/download/v5.4.0/epubcheck-5.4.0.zip
echo "33350c61038e71dfb3d45a76aed04bf5481e6d5500cb780f6e98db8bbd15a28c  .local/epubcheck.zip" | shasum -a256 -c -
.venv/bin/python -m zipfile -e .local/epubcheck.zip .local
docker run --network none --cpus=1 --memory=768m --pids-limit=100 --rm --read-only --tmpfs /tmp:rw,noexec,size=32m --user 10001 --entrypoint java -v "$PWD/.local/epubcheck-5.4.0:/tools:ro" -v "$PWD/tests/data:/evidence:ro" ghcr.io/verapdf/cli@sha256:01c91e29779e26f387c58c281240d0e0188e398855c7802f4c8e9c593e9f45c8 -Xmx412m -jar /tools/epubcheck.jar /evidence/support.epub
```

## Temps de lecture et fidélité

Sur Mac Apple M5 Pro, Python 3.12.16, utiliser une copie avec historique complet. Chaque série comporte 250 lectures du même tampon, après échauffement, hors démarrage, stockage et indexation. Le 95ᵉ centile correspond au rang 238. La colonne CPU cumule le temps du processus pour la série. La dernière colonne donne le pic résident en octets.

```sh
set -eu
scratch=$(mktemp -d .local/web.XXXXXX)
first=$(git log -1 --format=%H --diff-filter=A -- service/web_tree.py)
test -n "$first"
git worktree add --detach "$scratch/old" "$first^"
for fmt in html htm xhtml epub; do
  PYTHONPATH="$scratch/old" .venv/bin/python -P docs/validation/fixtures/bench_web.py "$fmt" before
  PYTHONPATH=. .venv/bin/python -P docs/validation/fixtures/bench_web.py "$fmt"
done
git worktree remove "$scratch/old"
rmdir "$scratch"
```

| Format | Passages | Médiane µs | p95 µs | CPU ms | Pic |
| --- | --- | --- | --- | --- | --- |
| HTML · avant | 5 | 166,54 | 244,33 | 45,22 | 40009728 |
| HTML · après | 17 | 410,83 | 528,33 | 113,67 | 42254336 |
| HTM · avant | 5 | 172,6 | 221,29 | 45,65 | 39960576 |
| HTM · après | 17 | 390,25 | 479,88 | 105,85 | 42352640 |
| XHTML · avant | 5 | 239,02 | 253,38 | 60,97 | 40124416 |
| XHTML · après | 17 | 328,0 | 421,08 | 94,57 | 42303488 |
| EPUB · avant | 10 | 586,75 | 711,21 | 150,66 | 40321024 |
| EPUB · après | 34 | 786,42 | 922,25 | 217,88 | 42582016 |

Le premier lecteur gardait cinq des six marqueurs par page et aucun numéro de ligne. La lecture statique écarte les six marqueurs. Le nouveau contrôle utilise [tinycss2 1.5.1](https://doc.courtbouillon.org/tinycss2/stable/api_reference.html) et webencodings 0.6.1 (BSD à trois clauses) pour analyser la syntaxe des styles sans charger de ressource. L’image locale du worker arm64 avec interface et documentation passe de 259 619 644 à 260 067 791 octets lors du premier contrôle illustré.

## Recherche et limites

Dans `make check`, suivre `tests/test_web_sources.py`, `tests/test_word_sources.py`, `tests/test_word_migration.py`, `tests/upgrade.py`, `web/tests/word-sections.spec.ts` et les cURL. Pour « Quel délai pour le support P1 France ? » et « France P1 support delay? », le passage exact manquait parmi les cinq premiers résultats dans les quatre formats. Après indexation, les huit recherches trouvent le bloc attendu au premier rang en lexical et hybride. Vérifier la cellule B2 ligne 22, son contexte dans le même chapitre et le refus après retrait. Le corpus commun garde 5/6 et 6/6.

Le lecteur vérifie des règles de masquage simples, y compris les sélecteurs de classe, d’identifiant, de balise et de descendance. Il peut écarter un texte rendu visible par une surcharge. Les styles conditionnels, tableaux fusionnés et ressources liées hors publication nécessitent un export statique vérifié. Il ne garantit pas la visibilité au pixel près. Avant publication, vérifier les données privées de l’original. Utiliser l’aperçu seul ou un fichier expurgé.
