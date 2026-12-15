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

## Vocabulaire MiniLM partagé

Le découpage, le calcul des vecteurs et les compteurs lisent désormais le même vocabulaire dans chaque processus. Le [test de démarrage](../../tests/test_shared_tokenizer.py) lance simultanément trois découpages et trois encodages. Il comptait quatre lectures avant la correction et en compte une après. Il contrôle le remplissage et son masque, les jetons spéciaux, la fin du texte et le refus d’une entrée envoyée sans découpage au-delà de 128 jetons.

Pour comparer les vecteurs, conserver le script de cette révision et l’exécuter successivement dans les deux copies du code, avec les mêmes poids locaux vérifiés. Les cinq textes sont synthétiques. Le test ne contacte ni base ni fournisseur.

```sh
bash scripts/local-model.sh
export MODEL_DIR="$PWD/.local/minilm"
.venv/bin/python - < tests/measure_vocabulary.py
```

Sur le même Mac, les dix fenêtres donnent des vecteurs de 384 dimensions. Empreintes SHA-256 identiques avant et après pour les fenêtres (`5618135b5b01f762e8b7d38515c36e29b755ef3925ec24e962c744e838a1aa9b`) et les vecteurs (`6b848e57c5ace38082d35d1cd8edec92c3abc182e33000e6430fd28503467609`). Le pic de cet essai isolé passe de 1 044,1 à 772,5 Mio. Comparer les empreintes sur la même architecture et la même version du moteur de calcul.

Nouvelle exécution du protocole complet à huit publications, sur le même matériel et avec les mêmes budgets. L’ordre des paires à égalité varie. Les Recall@5 par question sont inchangés. Quatre citations exactes, quatre abstentions et neuf refus dans chaque série.

| Révision et profil | Lexical médiane / p95 (ms) | Requêtes/s | Hybride médiane / p95 (ms) | Requêtes/s | Pic (Mio) |
| --- | ---: | ---: | ---: | ---: | ---: |
| V1 test | 4,906 / 7,638 | 186,01 | 4,638 / 5,692 | 208,92 | 228,4 |
| V2 test | 5,147 / 7,033 | 186,06 | 5,665 / 8,328 | 162,41 | 216,2 |
| V1 MiniLM | 6,844 / 10,435 | 137,11 | 6,931 / 9,501 | 139,23 | 836,8 |
| V2 MiniLM | 4,604 / 8,322 | 200,79 | 6,795 / 7,176 | 146,54 | 828,1 |

Avec le modèle réel, le pic rejoint celui de la V1. La médiane hybride reste proche de la V1 sur cette série. La série déterministe, qui n’utilise pas le vocabulaire local, garde un surcoût de classement. Ne pas extrapoler cet écart à des appels distants. La modification ne touche ni le profil de l’index ni les points de reprise.

## Coût du classement et vérification des rangs

Sur le même Mac, répéter trois fois les deux commandes du début. Pour chaque série ci-dessous, chaque colonne donne la médiane de ses trois mesures indépendantes, 60 requêtes hybrides à chaud par mesure. « Avant » utilise la V2 avec les en-têtes bilingues et la migration 0090. A et B utilisent les mêmes optimisations. La charge concurrente varie et le coût de la V1 sert de témoin. Le pic porte sur le processus Python du corpus à huit documents.

| Série | Profil | V1 hybride médiane / p95 (ms) | V2 hybride médiane / p95 (ms) | Requêtes/s V1 → V2 | Pics V1 → V2 (Mio) |
| --- | --- | ---: | ---: | ---: | ---: |
| Avant | test | 4,762 / 5,645 | 5,775 / 7,939 | 201,73 → 163,70 | 228,2 → 211,3 |
| Avant | MiniLM | 6,253 / 7,773 | 7,113 / 10,052 | 153,11 → 133,40 | 837,0 → 829,1 |
| Après A | test | 5,472 / 8,609 | 5,276 / 9,997 | 167,24 → 162,76 | 228,4 → 212,7 |
| Après A | MiniLM | 6,949 / 9,981 | 6,586 / 7,948 | 131,91 → 148,67 | 837,5 → 830,2 |
| Après B | test | 4,816 / 5,343 | 4,364 / 4,951 | 196,64 → 227,07 | 228,4 → 212,6 |
| Après B | MiniLM | 7,139 / 7,891 | 6,285 / 7,910 | 135,47 → 155,72 | 837,4 → 830,2 |

Le Recall@5 reste identique pour les deux versions dans les trois séries, y compris les rangs 6 et 7 pour « urgent » avec MiniLM sans étiquette. Les quatre citations, quatre abstentions et neuf refus restent corrects. Les deux séries après optimisation réduisent la médiane hybride V2 par rapport à la V1 de la même série. Le p95 de test augmente dans A et diminue dans B. Avec MiniLM dans B, 0,019 ms sépare les p95. Ces mesures ne garantissent pas un délai maximal.

Dans une mesure instrumentée sur le corpus historique, la construction répétée du texte SQL coûtait 115,45 µs en moyenne sur 500 appels. La consultation du texte déjà construit coûtait 0,02 µs. Les 132 classements, chauffe comprise, ont pris 1,655 puis 1,489 ms en médiane pour l’exécution SQL. La vérification des profils et du modèle actif passe de deux lectures à une. Seule la structure SQL est partagée. Les identifiants, les autorisations et les vecteurs de la question restent propres à la requête.

Le [contrôle du dossier](../../tests/test_search_plan.py) mesure aussi dix formulations sur 262 passages, soit 120 sections, 126 cellules et 16 passages d’un guide. Une copie du guide reste hors dossier. La mesure commence après identification et lecture des appartenances. Une passe compare les résultats, égalités comprises, à ceux du classement complet sur les mêmes données. Suivent cinq passages sur les dix questions.

Dans un essai ciblé de 50 recherches hybrides MiniLM, convertir chaque fenêtre du vecteur de question une seule fois dans PostgreSQL fait passer la médiane de 11,869 à 4,653 ms et le p95 de 13,609 à 6,310 ms. Le débit séquentiel passe de 87,20 à 205,41 recherches/s. Dans la série B avec toutes les optimisations, ce dossier donne 3,003 / 4,165 ms avec les doubles et 5,087 / 6,894 ms avec MiniLM en hybride.

Sur les [71 extensions](format-evidence-fr.md), chaque exécution de `make measure-formats` garde 142 sources sur 142 au rang 1 dans les deux modes, 71 originaux vérifiés et 146 refus. Pour les 426 recherches hybrides à chaud, l’exécution témoin avant optimisation donne 6,780 / 9,558 ms avec les doubles et 8,717 / 12,307 ms avec MiniLM. La première mesure après optimisation monte à 7,292 / 11,873 et 8,947 / 14,990 ms. La suivante donne 5,626 / 6,828 et 7,578 / 8,728 ms. L’écart entre séries, également visible sur la durée d’extraction, impose de répéter les mesures sur le matériel cible.

## Références techniques sans chiffre

Le [test des références](../../tests/test_symbol_references.py) publie trois textes de 15 minutes face à 40 sections de 99 minutes. Pour chaque référence, il pose la référence seule, une question française et une question anglaise en minuscules. Sur les mêmes fichiers et le même Mac, le classement lexical puis hybride a donné les rangs ci-dessous avec les deux profils. Une absence signifie que la source manque dans les huit résultats.

| Référence | Schéma 0090, trois rangs | Schéma 0091, trois rangs |
| --- | --- | --- |
| INC-0427 | 1, 1, 1 | 1, 1, 1 |
| PDK_3.4 | 1, 1, 1 | 1, 1, 1 |
| VDD_IO | absent, absent, absent | 1, 1, 1 |
| Recall@5 | 6/9 | 9/9 |

Le cas d’accès compare le texte réellement transmis. Seules les 15 minutes de l’équipe choisie sont envoyées. Les 35 minutes de VDD IO, les 45 minutes de VDD_IO_AUX et les deux publications interdites restent absentes. Une question portant aussi sur un symbole absent ne déclenche aucun appel de génération. Le contrôle numérique rejette la quantité associée à une autre ligne. Un renommage ou un remplacement en cours de génération bloque la restitution. Les groupes de lettres ASCII séparés par des soulignés comptent à partir de quatre caractères au total.

Sur les huit textes V1, trois nouvelles exécutions par profil confirment les rangs utiles, les quatre citations, les quatre abstentions et les neuf refus. En hybride, les médianes et p95 des 60 recherches sont de 4,648 / 5,493 ms en V1 et 4,771 / 6,622 ms en V2 avec les doubles. Avec MiniLM elles sont de 6,149 / 8,934 ms en V1 et 5,887 / 7,871 ms en V2. Dans le dossier de 262 passages, les 50 recherches hybrides MiniLM donnent 4,985 / 6,948 ms, soit 192,69 recherches/s. Les tests de migration comparent les colonnes recalculées et le vecteur d’une publication existante à l’aller et au retour. Le coût d’une réécriture sur une grande base dépend de son volume.
