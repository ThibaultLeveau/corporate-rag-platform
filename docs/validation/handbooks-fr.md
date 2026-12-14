# Contrôler une procédure AsciiDoc ou reStructuredText

## Lectures indépendantes

Les deux extensions AsciiDoc reprennent les mêmes 478 octets. Le fichier reStructuredText de 509 octets donne la même consigne. Dans chaque cas, les deux titres Escalade appartiennent à deux pays différents. Le délai de 15 minutes vient d’Atlas France au bloc 6, ligne 14 en AsciiDoc et 15 en reStructuredText. Pour Opale, vérifier « 12 heures » en B2 à la ligne 30. Les trois marqueurs MASKED et la destination du lien sont absents des passages.

[Asciidoctor 2.0.26](https://rubygems.org/gems/asciidoctor/versions/2.0.26), sous licence MIT, fournit une conversion HTML et des repères dans le fichier source. Le script Ruby vérifie les lignes et le texte de la conversion de ce témoin en [mode sécurisé](https://docs.asciidoctor.org/asciidoctor/latest/safe-modes/). [Docutils 0.23.1](https://pypi.org/project/docutils/0.23.1/) relève principalement du domaine public avec les exceptions détaillées dans COPYING. Son arbre peut contenir des commentaires. Le test retient les paragraphes, titres et blocs littéraux, sans messages du lecteur. Il désactive la configuration externe, le contenu brut et [l’insertion de fichiers](https://docutils.sourceforge.io/docs/howto/security.html). Réserver ces scripts aux témoins fournis.

Après `make install`, depuis une copie complète du dépôt sur Mac sans répertoire `.local/docs-check`, lancer les commandes suivantes.

```sh
set -eu
mkdir -p .local
mkdir .local/docs-check
(
cd .local/docs-check
curl -fsSL --proto '=https' --proto-redir '=https' --max-time 60 -o asciidoctor-2.0.26.gem https://rubygems.org/gems/asciidoctor-2.0.26.gem
echo '16e3accf1fc206bbd6335848649d7fd65f31d2daa60d85af13d47a8ee4b071c1  asciidoctor-2.0.26.gem' | shasum -a256 -c -
gem unpack --quiet asciidoctor-2.0.26.gem
printf '%s\n' 'docutils==0.23.1 --hash=sha256:08633ce67a7bf227823a363043f0b0e7b6d731e473276349f3a44f5cba39b0e4' > reader.txt
uv venv --python 3.12 env
uv pip install --python env/bin/python --only-binary=:all: --require-hashes -r reader.txt
)

shasum -a256 -c - <<'HASHES'
08c3f6d0541d3bb7303aac448671863022dd09083b1b6d1113aa34073d198b03  tests/data/support.adoc
08c3f6d0541d3bb7303aac448671863022dd09083b1b6d1113aa34073d198b03  tests/data/support.asciidoc
fed86e7afa454d7ca074b18a7267a829a3b882cadf279e942db25b9712f71067  tests/data/support.rst
HASHES
first=$(git log -1 --format=%H --diff-filter=A -- service/handbook.py)
test -n "$first"
scratch=$(mktemp -d .local/handbooks.XXXXXX)
git worktree add --detach "$scratch/old" "$first^"
for fmt in adoc rst; do
  PYTHONPATH="$scratch/old" .venv/bin/python -P docs/validation/fixtures/bench_handbooks.py before "$fmt"
  PYTHONPATH=. .venv/bin/python -P docs/validation/fixtures/bench_handbooks.py current "$fmt"
done
PYTHONPATH=. .venv/bin/python -P docs/validation/fixtures/bench_handbooks.py current asciidoc
DOCUTILSCONFIG=/dev/null .local/docs-check/env/bin/python -P docs/validation/fixtures/bench_handbooks.py docutils rst
/usr/bin/time -l ruby -I.local/docs-check/asciidoctor-2.0.26/lib docs/validation/fixtures/check_handbook.rb
git worktree remove "$scratch/old"
rmdir "$scratch"
```

## Mesures et portée

Sur Apple M5 Pro avec Python 3.12.16 et Ruby 2.6.10, chaque processus effectue une lecture de chauffe puis 250 lectures en mémoire. Les durées médiane et p95 portent sur une lecture. Le CPU couvre la boucle complète et le pic mémoire du processus inclut l’interpréteur.

| Lecture | Éléments | Médiane µs | p95 µs | CPU ms | Pic en octets |
| --- | --- | --- | --- | --- | --- |
| adoc · avant | 1 | 10,29 | 10,83 | 2,65 | 39223296 |
| adoc · après | 16 | 141,75 | 152,38 | 36,2 | 39206912 |
| asciidoc · après | 16 | 146,1 | 182,75 | 37,9 | 39436288 |
| Asciidoctor | 16 | 313,0 | 498,0 | 87,0 | 36798464 |
| rst · avant | 1 | 10,46 | 11,54 | 2,7 | 39174144 |
| rst · après | 16 | 141,54 | 237,75 | 38,06 | 39354368 |
| Docutils | 16 | 1262,29 | 2015,54 | 355,73 | 24346624 |

Les lecteurs de référence effectuent aussi une conversion ou construisent un arbre complet. Les 16 éléments comptés par chaque lecteur de référence confirment les repères vérifiés sur ce témoin. Cette mesure ne compare pas des fonctionnalités identiques. Le worker utilise la bibliothèque standard sans embarquer Ruby ni Docutils. La taille de l’image locale du worker arm64, avec l’interface et les guides, passe de 260 067 791 à 260 624 830 octets au premier contrôle en navigateur.

## Recherche et limites

Dans `make check`, contrôler `tests/test_handbooks.py`, `tests/test_word_sources.py`, `tests/test_word_migration.py`, `tests/upgrade.py`, `web/tests/word-sections.spec.ts` et les cURL. Pour « Quel délai pour le support P1 France ? » et « France P1 support delay? », le passage attendu manquait parmi les cinq premiers en .adoc et .rst et l’extension longue donnait HTTP 422. Après migration et ingestion, les six recherches placent le passage exact au premier rang en lexical et hybride. Le corpus commun garde 5/6 et 6/6. Vérifier la rangée de B2 et la perte immédiate d’accès à la citation et à son contexte après révocation.

L’ancien bloc de texte brut contenait commentaires et destination. Le lecteur statique isole les listes, citations et blocs de code. Il ne résout ni inclusions ni substitutions. Une directive non prise en charge, des titres ambigus ou un tableau irrégulier peuvent exiger un export autonome. Vérifier les originaux avant publication ou retenir l’aperçu seul. La migration 0066 retire les anciennes lectures incertaines. Vérifier les originaux et suivre le manuel pour leur réexamen.
