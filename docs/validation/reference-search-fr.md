# Recherche sur les publications V1

## Refaire la comparaison

Sur un clone avec historique, après `make install`, libérer le port local 55484 et utiliser Docker. Le second appel active le téléchargement vérifié des poids locaux s’ils manquent. Aucune question n’est envoyée à un service distant.

```sh
git cat-file -e dd68192247b986197e18221edb157b23ea82455b^{commit}
make measure-reference
REFERENCE_PROFILE=minilm make measure-reference
```

Le script exporte la V1 au commit indiqué dans un répertoire temporaire, installe son verrou uv puis y copie seulement le protocole et le corpus. Chaque révision migre sa propre base PostgreSQL 17 avec pgvector et publie les huit textes de [référence](../../tests/reference_set.py) sans étiquette. Le [test](../../tests/test_reference_search.py) vérifie les huit passages, utilise les mêmes six questions et rejoue les contrôles de réponse contre chaque API. En CI, seul le code courant est exécuté avec les doubles de test, sans téléchargement du modèle.

## Sources retrouvées

Rangs lors de la comparaison des schémas 0004 et 0088 avec le contrôle des affectations concurrentes. L’ordre dans une paire suit les sources indiquées. Un tiret indique une absence parmi les huit résultats. Les égalités peuvent changer d’ordre entre deux bases car les identifiants sont nouveaux. À données identiques, les dix répétitions doivent restituer le même ordre.

| Question | Sources | Lexical V1 → V2, test | Hybride V1 → V2, test | Lexical V1 → V2, MiniLM | Hybride V1 → V2, MiniLM |
| --- | --- | --- | --- | --- | --- |
| REF-7421 | Guide | 1 → 1 | 1 → 1 | 2 → 1 | 2 → 1 |
| Incident P1 | Guide, Revision | 1,2 → 2,1 | 1,2 → 2,1 | 2,1 → 1,2 | 2,1 → 1,2 |
| contacts | Contacts | – → 1 | 1 → 1 | – → 1 | 2 → 1 |
| urgent | Guide, Revision | – → – | 1,2 → 2,1 | – → – | 6,7 → 6,7 |
| escalade | Escalation | 1 → 1 | 1 → 1 | 1 → 1 | 1 → 1 |
| sales | Sales | – → 1 | 1 → 1 | – → 1 | 1 → 1 |
| Recall@5 | Moyenne | 50 → 83,3 % | 100 → 100 % | 50 → 83,3 % | 83,3 → 83,3 % |

Le Recall@5 est la moyenne des fractions de sources attendues présentes dans les cinq premiers résultats par question. L’indexation des titres retrouve Contacts et Sales malgré le texte en français. Le double de test associe « urgent » à P1. MiniLM ne le fait pas assez fortement sur ces seuls textes. L’effet des [étiquettes locales](tagged-search-fr.md) est évalué séparément, sans modifier ce témoin.

## Réponses et droits

Les deux versions avec chaque profil donnent les deux délais contradictoires pour les questions française et anglaise, avec 4 citations sur 4 au bon passage, à la bonne version et au bon fichier octet pour octet. Neuf lectures ou recherches interentreprises sont refusées sur neuf. Les quatre contrôles d’abstention passent sans citation pour Mars, une instruction importée, une source inventée et un extrait inventé. La génération est déterministe dans chaque essai. Ils ne mesurent pas la qualité rédactionnelle d’un modèle distant.

## Temps et mémoire

Mac Apple M5 Pro arm64, Python 3.12, base locale sous Docker, MiniLM multilingue quantifié sur CPU. Après une passe de chauffe, dix tours de six questions par ligne et par mode. Le temps par demande va de l’ouverture de la session SQL à la validation des passages ordonnés. Il inclut identité, autorisations, calcul éventuel des vecteurs et classement. Il exclut HTTP, génération et ouverture des citations. La V1 calcule aussi le vecteur en mode lexical. La V2 s’en dispense. p95 au rang 57 sur 60. Débit séquentiel sur la somme des durées. Pic résident du processus Python sur l’ensemble de la série, hors PostgreSQL.

| Révision et profil | Lexical médiane / p95 (ms) | Requêtes/s | Hybride médiane / p95 (ms) | Requêtes/s | Pic (Mio) |
| --- | ---: | ---: | ---: | ---: | ---: |
| V1 test | 4,533 / 4,696 | 219,26 | 5,107 / 5,231 | 196,25 | 227,9 |
| V2 test | 4,291 / 4,931 | 228,81 | 5,226 / 7,158 | 181,09 | 210,9 |
| V1 MiniLM | 5,890 / 6,868 | 165,86 | 5,694 / 7,456 | 170,32 | 836,2 |
| V2 MiniLM | 4,644 / 6,685 | 203,59 | 7,466 / 8,678 | 133,44 | 1099,1 |

Des tests concurrents sur la même machine font varier les temps. Avant regroupement des lectures, la recherche hybride V2 demandait douze requêtes SQL. Elle en demande six pour ce corpus. La médiane de test est passée de 8,913 à 5,226 ms. L’hybride V2 évalue aussi les segments longs, les titres et les emplacements structurés. Le surcoût mémoire observé avec MiniLM et l’écart de latence restent à contrôler séparément. Ces huit textes ne permettent pas d’estimer la capacité d’une installation.
