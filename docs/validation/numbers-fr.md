# Contrôler deux tableaux Numbers

## Scénario

1. Rejouer `make check`. Le fichier synthétique `tests/data/atlas.numbers` a été produit avec numbers-parser 4.23.2. Pour régénérer les données depuis la racine sur une copie de travail, utiliser `uv run --locked --script docs/validation/fixtures/make_numbers.py`. Les identifiants internes peuvent changer. Le générateur et son verrou restent hors de l’image et de la CI.
2. Sur Tarifs 2026, lire D12 dans Belgique puis France. Les résultats attendus sont **179 €** et **149 €**. Le lecteur restitue 26 cellules visibles. La colonne C et la ligne 13 de chaque tableau ne créent aucun passage. Le test vérifie aussi les feuilles masquées, les positions par identifiant, les tableaux homonymes, une formule sans résultat, un zéro enregistré, le chiffrement, les doublons et les longueurs de décompression.
3. Avant ce lecteur, les deux questions de `tests/test_numbers.py` échouaient à l’import. Après indexation, France D12 est première en français et anglais en recherche lexicale et hybride. Sur le corpus de référence, Recall@5 reste à 5/6 et 6/6. L’équipe sœur reste absente du contexte. Dans `web/tests/sheet-context.spec.ts`, ouvrir la citation puis la ligne A12:F12. Vérifier 12 mois, la date 2026-01-01 et la remise de 15 %. Le retrait de l’équipe ferme la source.

## Comparaison

Mac Apple M5 Pro, Python 3.12.16, un processus neuf par lecteur. Ouvrir le fichier depuis le disque, faire un essai de chauffe puis 50 lectures avec vérification du résultat. Chronométrer `Document(path)` et `rows(values_only=True)` pour les deux tableaux, ou `service.extract.parse("numbers", path.read_bytes())` suivi des triplets tableau, adresse et valeur. Le premier appel renvoie 149 sans unité et inclut les marqueurs masqués. Le deuxième construit les passages typés, conserve la devise et filtre les cellules. Le CPU couvre 50 lectures et le pic résident inclut les dépendances. Ces chiffres ne prédisent pas le coût de fichiers complexes.

| Lecteur | CPU ms | Médiane ms | p95 ms | Pic résident en octets |
| --- | --- | --- | --- | --- |
| numbers-parser · MIT | 405.9 | 7.717 | 8.554 | 101 433 344 |
| Corporate RAG | 722.6 | 14.363 | 15.522 | 40 271 872 |

Le lecteur natif coûte davantage de temps processeur sur ce fichier. Il borne le décodage avant de construire les cellules, traite les lignes creuses et n’ajoute aucune bibliothèque au worker. Les images arm64 locales mesurent 240 059 253 puis 240 280 787 octets avec l’interface et la documentation. Rejouer `make measure-sheets` pour les mesures dans le processus isolé sur sept formats. Un tableau croisé, filtré ou regroupé doit être réexporté. Une mise en forme conditionnelle ne constitue pas un contrôle d’accès.

[iWork](https://github.com/obriensp/iWorkFileFormat/blob/master/Docs/index.md) · [Snappy](https://github.com/google/snappy/blob/main/format_description.txt) · [Protocol Buffers](https://protobuf.dev/programming-guides/encoding/) · [numbers-parser 4.23.2](https://pypi.org/project/numbers-parser/4.23.2/)
