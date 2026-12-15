# Retrouver la cellule au bout d’une ligne large

## Protocole

Sur un Mac Apple M5 Pro, PostgreSQL 17 et pgvector en conteneur, exécuter `make check` après installation. Le [scénario](../../tests/test_bilingual_cells.py) publie un CSV de 42 colonnes par question. La colonne A identifie un incident P1 et un incident P10. Quarante autres colonnes répètent le terme Incident. La réponse attendue figure en AP2 avec le libellé et la valeur d’origine. Les identifiants des passages varient entre les bases et peuvent départager des résultats de même score.

Pour isoler la comparaison, garder les mêmes tests dans deux copies de travail, avant et après le changement de `service/retrieval.py`. Sur chaque pile jetable du script de test avec les migrations appliquées et sans autre travail en cours dans cette base, exécuter `python -m pytest -q -s tests/test_bilingual_cells.py`. Refaire la mesure sur une pile vierge après `bash scripts/local-model.sh`, avec `MODEL_DIR="$PWD/.local/minilm"` et `EMBEDDING_MODEL=paraphrase-multilingual-MiniLM-L12-v2` exportés. Les vecteurs de la seconde passe utilisent le modèle quantifié local sur CPU. Aucun appel de génération. Le contrôle échoue sur le lecteur précédent.

## Rangs avant et après

Un tiret indique une absence parmi les huit résultats. Les quatre séries conservent les mêmes originaux. Les deux colonnes lexicales varient à égalité selon les identifiants attribués. La composante lexicale n’utilise aucun vecteur.

| En-tête | Question | Test lexical | Test hybride | MiniLM lexical | MiniLM hybride |
| --- | --- | ---: | ---: | ---: | ---: |
| Delay | Quel délai pour un incident P1 ? | — → 1 | — → 1 | — → 1 | — → 1 |
| Délai | What is the P1 incident delay? | — → 1 | — → 1 | — → 1 | — → 1 |
| Taux | Incident P1 rate? | — → 1 | — → 1 | — → 1 | — → 1 |
| Taux de remise | Incident P1 discount rate? | — → 1 | — → 1 | — → 1 | — → 1 |
| Rate | Quel taux pour l’incident P1 ? | — → 1 | — → 1 | — → 1 | — → 1 |
| Délai | Quel délai pour un incident P1 ? | 1 → 1 | 1 → 1 | 2 → 1 | 1 → 1 |
| Price | What is the price for incident P1? | 1 → 1 | 1 → 1 | 1 → 1 | 1 → 1 |
| Recall@5 | 7 | 2/7 → 7/7 | 2/7 → 7/7 | 2/7 → 7/7 | 2/7 → 7/7 |

## Lecture et limites

Une égalité entre le libellé et la valeur peut aussi placer A2 avant B2 sur deux colonnes. Les cas CSV et TSV vérifient la citation de B2, la ligne, le rang enregistré, le remplacement de 15 par 35 minutes et le refus de l’ancienne source. Une équipe voisine et un autre dossier proposent les mêmes termes. Le test exige qu’aucun de leurs passages ne revienne dans la sélection.

Les équivalences s’appliquent aux en-têtes explicitement couverts, avec au moins un terme de ligne et les autres critères sur la même cellule. Un taux sans précision ne suffit pas pour classer un taux de remise par cette règle. L’année figurant uniquement dans la valeur ne suffit pas non plus. Les autres critères de recherche continuent de proposer des passages proches. Vérifier la feuille, la date et l’unité avant d’utiliser un chiffre. Cette petite série cible les ambiguïtés de ligne. Pour le corpus V1, voir la [comparaison indépendante](reference-search-fr.md).
