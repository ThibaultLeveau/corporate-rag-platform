# Contrôler une valeur XML répétée

## Témoins et repères

Dans `tests/data/support.xml` de 594 octets, le premier élément zone donne 45 minutes pour la Belgique, le deuxième masque une ancienne valeur et le troisième donne 15 minutes pour la France. Contrôler les lignes 12 et 13 du troisième délai et son ticket INC-0427. Le brouillon dans le titre Atlas doit rester absent de la réponse, du chemin et du contexte.

Les [noms étendus XML](https://www.w3.org/TR/REC-xml-names/) distinguent les espaces de noms même si le préfixe change. Le repère reprend la [notation des noms qualifiés](https://www.w3.org/TR/xpath-31/) de la forme Q{urn:atlas:delai}delai[1]. C’est une adresse de lecture. Aucune expression XPath fournie par le fichier ou le client n’est exécutée.

## Reproduction et mesures

Après `make install`, exécuter depuis la racine d’une copie complète. Le script compare le fichier et une version de 43 659 octets répétant cent fois les trois zones dans la même racine.

```sh
set -eu
mkdir -p .local
echo '042bacdd5315d7aff5da781e510fc5da6c0cd4dc674aab3f0d3265dc14aa792b  tests/data/support.xml' | shasum -a256 -c -
first=$(git log -1 --format=%H --diff-filter=A -- service/xml_sources.py)
test -n "$first"
scratch=$(mktemp -d .local/xml.XXXXXX)
git worktree add --detach "$scratch/old" "$first^"
bench=docs/validation/fixtures/bench_xml.py
PYTHONPATH="$scratch/old" .venv/bin/python -P "$bench" before
PYTHONPATH=. .venv/bin/python -P "$bench" dom
PYTHONPATH=. .venv/bin/python -P "$bench" current
git worktree remove "$scratch/old"
rmdir "$scratch"
```

Les trois lecteurs utilisent [defusedxml 0.7.1](https://pypi.org/project/defusedxml/) sous licence PSF. L’ancien parcours ElementTree mélangeait les valeurs et recopiait le commentaire dans le titre. Le comparateur minidom sélectionne les nœuds attendus dans la seule structure connue. Il vérifie la valeur sans donner les lignes. Le traitement par [événements SAX](https://docs.python.org/3.12/library/xml.sax.handler.html) conserve le chemin, les titres et les lignes physiques. Aucune nouvelle dépendance.

Sur Mac Apple M5 Pro avec Python 3.12.16, effectuer une chauffe puis 250 lectures du petit fichier et 15 du grand. Mesurer la médiane et le p95 par lecture en mémoire, le CPU sur la boucle et le pic résident par processus. Un repère exact exige aussi la valeur, le bon titre, le chemin complet et les deux bornes. Le grand exemple donne 701 passages contre 301 auparavant. Les durées excluent les vecteurs.

| Lecture | Répétitions | Valeurs exactes | Repères exacts | Médiane µs | p95 µs | CPU ms | Pic en octets |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| before | 1 | 0 | 0 | 38.02 | 44.88 | 10.12 | 43 483 136 |
| before | 100 | 0 | 0 | 2399.67 | 6140.96 | 39.78 | 44 220 416 |
| dom | 1 | 1 | 0 | 36.75 | 42.67 | 9.47 | 41 418 752 |
| dom | 100 | 100 | 0 | 3049.12 | 6675.88 | 49.68 | 41 713 664 |
| current | 1 | 1 | 1 | 121.87 | 156.21 | 31.81 | 41 828 352 |
| current | 100 | 100 | 100 | 10587.33 | 16607.75 | 169.36 | 47 071 232 |

La taille de l’image locale du worker arm64, avec l’interface et les guides, passe de 266 216 340 à 266 426 438 octets au premier contrôle en navigateur.

## Recherche et refus

Dans `make check`, vérifier `tests/test_xml_sources.py`, les migrations avec `tests/upgrade.py` et `tests/test_word_migration.py`, les commandes cURL et `web/tests/data-values.spec.ts`. Interroger sur le délai du support P1 France dans les deux langues. Le Recall@5 de l’élément attendu passe de 0/2 à 2/2. Le bon délai arrive en tête en lexical et hybride. Sur le corpus commun la recherche conserve 5/6 et 6/6. Vérifier le refus après révocation et les pièces attachées scellées. Les attributs métier ne sont pas des valeurs indexées. Les instructions et les styles de visibilité ambigus sont refusés. Les anciens titres à risque sont retirés en 0069.
