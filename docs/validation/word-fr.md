# Sections Word et Writer

## Reproduire sur des données fictives

Dans l’environnement Python du projet sur macOS, depuis la racine, utiliser les deux fichiers `tests/data/support.docx` et `tests/data/support.odt`. Ils proviennent de la même source ODT plate. Pour les recréer, exécuter `python docs/validation/fixtures/make_word.py` sur une machine de test avec LibreOffice. Les identifiants internes, polices et miniatures peuvent varier. L’export de contrôle en PDF avec LibreOffice 26.8 alpha montre les deux délais, les deux notes et la cellule de 12 heures, sans le texte masqué par un style. LibreOffice sert uniquement à préparer et contrôler ces deux fichiers.

```sh
python -m docs.validation.fixtures.bench_word docx
python -m docs.validation.fixtures.bench_word odt
make check
```

Le test `tests/test_word_sources.py` vérifie les quatorze blocs ou cellules visibles, dont les paragraphes 3 et 6, les notes 7 et 10 et la cellule B2 du premier tableau. Les requêtes « Quel délai pour le support P1 France ? » et « France P1 support delay? » visent le seul paragraphe « Support P1 sous 15 minutes. » sous « Atlas France › Escalade ». Un passage mêlant les deux pays ou dépourvu de ce chemin échoue. Un texte concurrent de 400 minutes appartient à une équipe sœur.

## Résultats

Sur les deux fichiers et les deux questions, le Recall@5 de cette preuve précise passe de 0/4 à 4/4 en lexical et de 0/4 à 4/4 en hybride avec embeddings déterministes. Avant le changement de classement, après séparation des blocs, le passage apparaissait aux rangs 2 ou 3 en lexical et au rang 1 en hybride. En ajoutant le signal de concordance distincte du texte et du titre, il arrive premier dans les huit requêtes. Le corpus de référence commun reste à 5/6 en lexical et 6/6 en hybride. Le contrôle de contexte vérifie l’exclusion du texte masqué et de l’équipe sœur. La source et ses voisins sont indisponibles après révocation.

Sur un Mac Apple M5 Pro, 64 Gio, chaque mesure lance l’extracteur isolé sur les octets déjà en mémoire. Les temps comprennent le démarrage du sous-processus et la validation de la réponse. Les colonnes CPU et mémoire indiquent le temps cumulé des processus enfants et leur maximum de mémoire résidente selon macOS. Le centile 95 est la 19e des 20 durées triées. La base, la génération et les embeddings sont hors mesure.

| Format | Octets | Lectures vérifiées | Médiane en ms | Centile 95 en ms | CPU en ms | Pic en octets |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| DOCX | 7 565 | 20/20 | 108,5 | 112,5 | 2 084,5 | 40 173 568 |
| ODT | 10 860 | 20/20 | 110,3 | 115,2 | 2 127,2 | 40 091 648 |

## Limites

Les deux lecteurs utilisent la dépendance XML protégée existante. Ils suivent l’ordre du corps, les titres déclarés, les éléments de liste, les textes et notes appelées. Les paragraphes n’ont pas de numéro de page imprimée. Les flottants, en-têtes et pieds de page, commentaires et résultats de champs dynamiques sont exclus. Pour les colonnes graphiques et les images non prises en charge, fournir un PDF contrôlé. Les styles invisibles reconnus sont exclus de la recherche. Les masques graphiques et la couleur des caractères ne permettent pas de prouver qu’un original est expurgé. Choisir une copie vérifiée avant tout envoi.

Références de structure pour les [niveaux de plan](https://learn.microsoft.com/en-us/dotnet/api/documentformat.openxml.wordprocessing.outlinelevel?view=openxml-3.0.1), les [propriétés de texte](https://learn.microsoft.com/en-us/dotnet/api/documentformat.openxml.wordprocessing.runproperties?view=openxml-3.0.1), les [notes](https://learn.microsoft.com/en-us/dotnet/api/documentformat.openxml.wordprocessing.footnote?view=openxml-3.0.1), les [lignes](https://learn.microsoft.com/en-us/dotnet/api/documentformat.openxml.wordprocessing.tablerowproperties?view=openxml-3.0.1) et le [schéma ODF](https://docs.oasis-open.org/office/OpenDocument/v1.3/os/part3-schema/OpenDocument-v1.3-os-part3-schema.html).

## Illustrations intégrées

Lancer `python -m docs.validation.fixtures.make_word_pictures` sur la machine de test équipée de LibreOffice. Les deux fichiers `tests/data/capture.docx` et `tests/data/capture.odt` contiennent les mêmes trois parties. Le PNG de 1 400 × 640 pixels inclut deux mentions fictives dans les marges rognées et une description distincte. Un export PDF indépendant confirme la ligne de 15 minutes. Dans `tests/test_word_pictures.py`, les 2 600 × 990 pixels de l’aperçu sont identiques au recadrage de référence redimensionné. Les cas de lien externe, de variante inconnue ou de disposition invérifiable sont refusés.

Exécuter `make check`. Avec la question « Quel délai pour P1 ? » et sa variante « P1 response time? », le passage 3 était absent du top 5 pour les deux fichiers. Il arrive désormais en tête dans les quatre cas en lexical et dans les quatre cas en hybride, sans les marges, la description ou le délai privé de 90 minutes. Les contrôles incluent le téléchargement et la zone en aperçu seul, la correction, la révocation et une publication partielle dont la réponse conserve l’avertissement de la partie omise.

Dans un worker Linux arm64 isolé sur le même Mac, avec Tesseract français et anglais et les fichiers en mémoire, trois appels consécutifs de lecture par partie ont pris au total 916 ms pour le DOCX et 962 ms pour l’ODT. Une seule exécution par fichier. Le processus démarre séparément pour chaque partie. La lecture de l’illustration a pris respectivement 348 et 352 ms. Dans les deux cas, la zone de 1 587 × 245 pixels a donné exactement « P1 sous 15 minutes ». Le maximum du groupe de contrôle du worker, incluant la comparaison des images et le second décodage intégral, atteint 246 112 256 octets. Ces deux cas propres ne mesurent pas la précision générale.

Voir la [zone source](https://learn.microsoft.com/en-us/dotnet/api/documentformat.openxml.drawing.sourcerectangle?view=openxml-3.0.1) et le [dessin aligné](https://learn.microsoft.com/en-us/dotnet/api/documentformat.openxml.drawing.wordprocessing.inline?view=openxml-3.0.1).
