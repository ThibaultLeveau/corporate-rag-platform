# Contrôler les valeurs visibles d’un formulaire PDF

## Cas reproductible

Le [générateur de référence](columns-fr.md) produit `tests/data/fields.pdf`, un PDF 1.7 de 53 097 octets. Deux exécutions donnent le même SHA-256 `8d3fe7cfdb047a8d75d73bebdc4c06560651fc145dcdb0a987974d7c21c5750c`. ReportLab crée les contrôles. pypdf enregistre les libellés de page. Les deux pages ont été inspectées avec pdftoppm. Comparer les trois valeurs de S-01 (45 minutes, Standard, case vide) et de S-02 (15 minutes, Pro, case cochée). Chaque page contient aussi un champ caché, une infobulle et un choix non sélectionné portant le marqueur EXCLUDED.

```sh
uv run --locked --script docs/validation/fixtures/make_columns.py
for sample in fields tables columns
do
  PYTHONPATH=. .venv/bin/python docs/validation/fixtures/bench_columns.py "tests/data/$sample.pdf"
done
```

Exécuter `make check`. Dans `tests/test_pdf_fields.py`, poser « Quel délai pour le support P1 France ? » et « France P1 support delay? ». Vérifier la page physique 2, le libellé S-02 et la zone de « Délai P1 France / P1 delay ». Avant, seuls les libellés imprimés apparaissaient. Avec valeur et page correctes, le Recall@5 passe de 0/2 à 2/2 en lexical et hybride. La preuve arrive première. Le corpus commun conserve 5/6 et 6/6. Vérifier la citation dans `web/tests/pdf-columns.spec.ts`, les pièces jointes, le refus après révocation et l’indisponibilité du PNG en aperçu seul.

## Coût mesuré

Mac Apple M5 Pro, 64 Gio et Python 3.12.16. Une lecture de chauffe puis 50 lectures de la deuxième page par processus, fichier en mémoire, OCR désactivé. Pour la référence, remplacer le point de PYTHONPATH par le chemin d’une copie du code de #167. Débit de lecture sans stockage, génération ni lancement. RSS du processus avec ses bibliothèques. Aucune nouvelle dépendance du service.

| Deuxième page | Médiane / p95 en ms | Pages/s | CPU total en ms | Pic RSS en octets |
| --- | --- | --- | --- | --- |
| Formulaire avant | 4,87 / 5,14 | 205,0 | 244,1 | 75 710 464 |
| Formulaire après | 8,95 / 10,63 | 108,2 | 461,4 | 80 347 136 |
| Tableaux avant | 9,47 / 10,38 | 105,1 | 476,7 | 84 164 608 |
| Tableaux après | 9,30 / 9,68 | 106,6 | 470,8 | 82 116 608 |
| Colonnes avant | 6,76 / 7,85 | 144,9 | 342,2 | 72 859 648 |
| Colonnes après | 6,40 / 6,77 | 155,4 | 321,9 | 72 548 352 |

Le rendu indépendant des trois contrôles explique le coût supplémentaire sur le formulaire. Les repères des deux autres fichiers restent identiques. Ces trois fichiers ne mesurent pas la capacité sur des formulaires longs ou des scans.

## Cas de refus

Comparer la [structure des formulaires](https://pypdf.readthedocs.io/en/latest/user/forms.html) et les [règles d’apparence](https://pdf-issues.pdfa.org/32000-2-2020/clause12.html). La lecture passive accepte le texte, un choix unique et des cases ou boutons radio simples avec apparence enregistrée. Elle écarte les actions, champs protégés, valeurs sans apparence fiable, indicateurs discordants, recouvrements et champs partagés entre pages de façon ambiguë. Un refus de valeur peut laisser le texte imprimé consultable. Ne pas en déduire une réponse négative. En cas de doute, contrôler l’original autorisé et fournir une copie lisible sans champ interactif. Les originaux ne sont ni aplatis ni signés par le service.
