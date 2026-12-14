# Vérifier un classeur XLSB

## Fichiers et contrôles

1. Rejouer `make check`. Le fichier synthétique `tests/data/atlas.xlsb` est écrit par SheetJS CE 0.20.3 (Apache 2.0) avec des colonnes implicites. Pour le régénérer depuis la racine, exécuter `node scripts/make-xlsb.cjs /chemin/vers/package/dist/xlsx.full.min.js`. Le script vérifie le SHA-256 de la distribution. Ce générateur facultatif ne fait partie ni de l’application ni de la CI.
2. `tests.xlsb.workbook()` écrit les mêmes cellules avec des colonnes explicites. D12 contient alors un calcul 100 + 200 dont le résultat enregistré diffère volontairement. Vérifier les 22 cellules visibles des deux variantes dans `tests/test_xlsb.py`. Les valeurs de la colonne C, de la ligne 13, du format masqué en G12 et de la feuille 2027 ne figurent pas dans les passages. F12 est une erreur.
3. Rejouer `tests/test_sheet_context.py` et `web/tests/sheet-context.spec.ts`. Avant ce lecteur, le fichier était refusé par l’API. Avec le lecteur, D12 de Tarifs 2026 apparaît au rang 1 sur les deux questions en français et anglais en recherche lexicale et hybride. La ligne A12:E12 montre **149 € HT**. Aucun passage de l’équipe sœur ou du mauvais dossier ne parvient au modèle. Une révocation invalide la consultation. Sur les six questions de référence, Recall@5 reste à 5/6 en lexical et 6/6 en hybride.

## Comparaison

Mac Apple M5 Pro, Python 3.12.16. Dans un processus neuf par lecteur, charger les octets en mémoire, effectuer un passage de chauffe puis 50 lectures de chaque fichier, compact puis standard. Utiliser les deux premières feuilles via `CalamineWorkbook.from_filelike` et `to_python(skip_empty_area=False)`, ou `open_workbook` et `rows()`, ou `service.extract.parse("xlsb", data)`. Comparer D12 et la présence du marqueur MASKED. Les deux bibliothèques candidates renvoient un montant absent en compact et 149 sans unité en standard. Les deux renvoient des valeurs masquées à ces appels. Le lecteur retenu décode les deux variantes, élimine ces valeurs et construit les passages typés.

Chaque paire indique compact / standard. Le temps processeur couvre les 50 lectures. Le pic résident compte tout le processus, dépendances comprises. La comparaison porte sur ces appels et ces fichiers, sans généralisation à de gros classeurs.

| Lecteur | CPU ms | Médiane ms | p95 ms | Pic résident en octets |
| --- | --- | --- | --- | --- |
| python-calamine · MIT | 2.5 / 2.4 | 0.044 / 0.047 | 0.086 / 0.062 | 19 546 112 / 19 890 176 |
| pyxlsb · LGPLv3+ | 39.2 / 38.3 | 0.826 / 0.754 | 1.099 / 1.212 | 18 497 536 / 18 513 920 |
| Corporate RAG | 19.3 / 18.9 | 0.357 / 0.365 | 0.564 / 0.498 | 39 600 128 / 39 600 128 |

Aucune bibliothèque supplémentaire dans l’image du worker. Les images locales arm64 avant et après intégration du lecteur mesurent 240 045 033 puis 240 059 253 octets, interface et documentation comprises. Rejouer `make measure-sheets` pour la mesure isolée sur les six formats. Les mises en forme conditionnelles, dessins et feuilles spéciales restent hors couverture. En cas de doute, contrôler les valeurs dans une copie fiable et produire un export expurgé.

[MS-XLSB](https://learn.microsoft.com/en-us/openspecs/office_file_formats/ms-xlsb/acc8aa92-1f02-4167-99f5-84f9f676b95a) · [BrtRowHdr](https://learn.microsoft.com/en-us/openspecs/office_file_formats/ms-xlsb/b68fcd32-e1bc-4c2f-8a39-26ff10c646f5) · [python-calamine 0.10.0](https://pypi.org/project/python-calamine/0.10.0/) · [pyxlsb 1.0.10](https://pypi.org/project/pyxlsb/1.0.10/) · [SheetJS CE 0.20.3](https://cdn.sheetjs.com/xlsx-0.20.3/xlsx-0.20.3.tgz)
