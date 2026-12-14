# Vérifier le prix dans le bon tableau PDF

## Reproduire

Sur le Mac Apple M5 Pro, 64 Gio, Python 3.12.16, le générateur du [témoin des colonnes](columns-fr.md) produit aussi `tests/data/tables.pdf`. Deux constructions ont donné 43 108 octets et le même SHA-256 `913536f2314f23624c0f6ec315f67bc1eeb43f6ef62841ca17c58cb044155203`. Les deux pages rendues avec pdftoppm portent le même libellé T-04. La première donne les prix de 2025, la seconde ceux de 2026. La première grille de chaque page concerne la Belgique, la seconde la France. La case B2 vaut donc successivement 159, 119, 179 puis 149 € HT.

```sh
uv run --locked --script docs/validation/fixtures/make_columns.py
for sample in tables columns
do
  PYTHONPATH=. .venv/bin/python docs/validation/fixtures/bench_columns.py "tests/data/$sample.pdf"
done
```

Pour la référence, remplacer le point de PYTHONPATH par le chemin d’une copie du code de #166. Mesurer chaque deuxième page dans un processus neuf, après une lecture de chauffe, document en mémoire, OCR désactivé. Les 50 lectures incluent le rendu et la vérification des caractères. Le débit exclut le lancement, la base et la génération. Le pic RSS inclut Python et ses bibliothèques. Aucune nouvelle dépendance du service.

| Page et lecteur | Médiane / p95 en ms | Pages/s | CPU total en ms | Pic RSS en octets |
| --- | --- | --- | --- | --- |
| Prix avant | 6,00 / 6,30 | 164,7 | 304,8 | 73 203 712 |
| Prix après | 9,30 / 9,57 | 107,3 | 467,6 | 82 132 992 |
| Colonnes avant | 5,14 / 5,33 | 194,2 | 257,9 | 68 042 752 |
| Colonnes après | 6,45 / 6,98 | 154,0 | 325,1 | 72 384 512 |

La reconnaissance des traits ajoute un parcours des pixels dans chaque direction quand trois filets horizontaux sont présents. Les plafonds du lecteur s’appliquent avant d’associer les cellules. Les 25 passages de prix restent présents avec 18 cellules identifiées sur cette page, contre zéro. Les 7 passages et la référence INC-0427 restent identiques sur le témoin à deux colonnes.

## Contrôler la preuve

Exécuter `make check`. Dans `tests/test_pdf_tables.py`, poser les deux questions de `tests/test_presentations.py` sur Pro France 2026. Le Recall@5 avec page, grille, adresse et valeur exactes passe de 0/2 à 2/2 en lexical et en hybride. La case arrive première. Le corpus commun conserve 5/6 et 6/6. Dans `web/tests/pdf-columns.spec.ts`, ouvrir la citation puis la ligne A2:C2 au clavier. Vérifier 12 mois, sans confondre deux pages ou deux pièces du même article. Vérifier le 404 de l’image en aperçu seul et de toutes les lectures après révocation.

Une zone de texte qui traverse une séparation, un libellé manquant ou une grille incomplète empêche une attribution sûre. Conserver alors le passage ordinaire. Vérifier séparément les recouvrements, la revue privée et les limites sur les graphiques chargés. Mesures sur deux pièces synthétiques, sans extrapolation aux scans, aux tableaux imbriqués ni aux pages de dimensions arbitraires.
