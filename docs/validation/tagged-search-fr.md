# Retrouver la preuve dans un PDF étiqueté

## Protocole

Sur un Mac Apple M5 Pro, comparer la requête SQL de `8746bd4` avec celle de cette révision sur les mêmes données et le même profil. PostgreSQL 17 et pgvector tournent dans un conteneur local. Les deux questions FR et EN de [test_tag_search.py](../../tests/test_tag_search.py) portent sur un PDF de deux pages. Seule l’étiquette relie le terme de la question au document. La première page contient le nom de l’entreprise et la deuxième le délai. Une équipe sœur a un document concurrent. Vérifier la page parmi les cinq premiers résultats, le texte envoyé, la citation et le refus après révocation. La génération est déterministe dans les deux profils.

## Résultats

| Profil | Page 2 parmi les cinq premiers, avant → après | Citations correctes, avant → après | Médiane, avant → après | p95, avant → après | Recherches/s, avant → après |
| --- | --- | --- | --- | --- | --- |
| Déterministe | 0/2 → 2/2 | 0/2 → 2/2 | 11,70 → 11,86 ms | 12,37 → 12,45 ms | 86,01 → 84,86 |
| MiniLM multilingue, ONNX quantifié, CPU | 2/2 → 2/2 | 2/2 → 2/2 | 13,75 → 13,59 ms | 17,39 → 15,46 ms | 70,38 → 72,34 |

Chaque mesure temporelle porte sur 40 recherches séquentielles à chaud par variante. Le chronométrage inclut l’identification, l’autorisation, l’encodage et la recherche avec filtre sur le seul document, hors HTTP et génération. Le maximum résident du processus Python sur l’ensemble de la comparaison atteint 1 083,69 Mio. Ces petits échantillons ne permettent pas de conclure à un gain de vitesse. Ils ne mesurent pas la charge du VPS.

## Non-régression et limites

Sur les six questions des [huit documents de référence](../../tests/test_knowledge.py), le Recall@5 hybride reste à 6/6 avec les vecteurs de test. MiniLM reste à 5/6 sans étiquette. La requête « urgent » seule ne ramène pas les deux procédures P1. En leur ajoutant cette étiquette, le score atteint 6/6 avant et après. Une courte première page peut contenir une vraie réponse. Le classement conserve les correspondances directes. Ne jamais utiliser l’étiquette comme preuve.

Exécuter `make check` sur l’instance jetable. Pour le parcours, consulter `/aide?lang=fr#tag-query` et les opérations `/docs/api?lang=fr#search` et `/docs/api?lang=fr#get_citation`. Le test de récupération ne constitue pas un essai du fournisseur de génération réel.
