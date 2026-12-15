# Du fichier à la preuve dans 71 formats

Les deux séries du 14 décembre 2026 retrouvent le passage attendu au premier rang hybride pour 142 questions sur 142. Sur chaque pile, 71 fichiers sur 71 contiennent la preuve au bon endroit, sans publication vide. Les 71 citations s’ouvrent avec le passage de la bonne version et les 71 originaux sont identiques octet pour octet. Les 146 accès directs interdits renvoient 404. La [comparaison avec la V1](reference-search-fr.md) utilise un corpus différent.

## Reproduire

Après `make install`, exécuter `make measure-formats` puis `REFERENCE_PROFILE=minilm make measure-formats`. Réserver les ports locaux 55484 et 18521 à ces piles Docker jetables avec cgroup v2. Le second profil installe les poids épinglés pour une inférence locale. La CI et `make check` contrôlent les résultats avec les vecteurs de test. Chaque sortie `evidence` donne l’extension, le travail en millisecondes, la mémoire en octets, puis les rangs lexicaux et hybrides, français puis anglais. Zéro indique une absence. Une preuve hors des cinq premiers résultats dans l’une des recherches fait échouer le contrôle.

- Le [corpus](../../tests/format_cases.py) fixe une preuve par extension et sa position avant toute recherche. Le [scénario](../../tests/measure_formats.py) compare les suffixes aux capacités publiées par l’API et au type de document du serveur. L’import HTTP utilise quatre organisations fictives, une équipe API et des fichiers sans mot-clé dans le titre. Tesseract lit le français et l’anglais avec un seuil de 60. Chaque lot dispose de 180 secondes de suivi après l’envoi.
- Chaque organisation contient six autres publications concurrentes identiques d’une organisation à l’autre et un leurre publié par l’équipe Réseau. Sans sélection de fichiers, les recherches lexicale et hybride vérifient que chaque passage renvoyé appartient aux documents lisibles. Un autre compte tente d’ouvrir chaque citation et chaque original. Le premier compte tente de lire les quatre leurres.
- Le classement mesuré limite la sélection au document cible et aux six concurrents pour éviter les copies de la même procédure dans plusieurs formats. Deux questions par fichier donnent 142 occasions de retrouver la preuve dans les cinq premiers résultats de chaque mode. L’API de recherche est également contrôlée en français pour chaque fichier. Aucune réponse générée n’entre dans cette mesure.

## Fichiers et limites

| Extensions | Repère et limites de l’échantillon |
| --- | --- |
| `.pdf` | Page 2, région haute et texte natif. [Scans et chiffres](pdf-scans-fr.md) et [calques](pdf-layers-fr.md) mesurés séparément. |
| `.docx` `.doc` `.odt` `.rtf` `.pages` | Bloc 6, chemin Atlas France puis Escalade. Les [notes et tableaux](word-fr.md) ont leurs contrôles distincts. |
| `.xlsx` `.xlsb` `.numbers` `.xls` `.ods` `.csv` `.tsv` | D12 et 149 € HT sur les deux premiers, 149 € dans la table France sur Numbers. B2 à 15 % sur XLS, AA5 sur ODS, B2 à 15 minutes sur les deux textes délimités. [En-têtes bilingues](bilingual-cells-fr.md). |
| `.pptx` `.ppt` `.odp` `.key` | B2 à 149 € HT sur la diapositive 3, ou 2 sur [Keynote](keynote-fr.md). Le repère décrit la table, sans lecture des animations. |
| `.png` `.jpg` `.jpeg` `.webp` `.tif` `.tiff` `.bmp` `.gif` `.heic` `.heif` | Page 1, position, confiance et texte à 15 minutes. Chaque [image](images-fr.md) de cette série est nette et à l’endroit. |
| `.svg` `.drawio` `.vsdx` | Forme fr-escalation en page 1, response et 5 en page 2. Lecture des libellés, sans inférence sur les [liaisons](visio-fr.md). |
| `.txt` `.md` `.html` `.htm` `.xhtml` `.adoc` `.asciidoc` `.rst` `.tex` `.latex` `.epub` | Même bloc et même chemin que les traitements de texte. [Extraits structurés](handbooks-fr.md) sans compilation ni exécution. |
| `.json` `.jsonl` `.yaml` `.yml` `.ini` `.toml` `.xml` `.dita` `.ditamap` `.log` | [Pointeur et ligne](data-values-fr.md) sur les six premiers, chemin de l’élément pour XML et DITA, lignes 5 à 7 pour le journal. Aucune résolution externe. |
| `.py` `.js` `.ts` `.tsx` `.jsx` `.sql` `.java` `.sh` `.css` `.go` `.rs` `.c` `.cpp` `.h` `.cs` `.php` `.rb` | Langage, plage de lignes et identifiant INC-0427. [Sources](source-code-fr.md) lues comme texte, sans exécution. |
| `.eml` `.msg` `.mbox` | Ligne 1 de Délais.txt en deuxième pièce du premier message, ou du second pour [MBOX](mailbox-fr.md). Aucun accès à une messagerie. |

Les six extensions d’import [ZIP](archive-zip-fr.md), [TAR, TAR.GZ, TGZ et GZ](archive-tar-fr.md) et [7Z](archive-7z-fr.md) produisent des entrées à examiner avant publication. Les [articles](../../examples/article.py) disposent de leurs propres révisions. DOCM, XLSM et PPTM font l’objet d’un refus explicite. Ces trois catégories sont hors des 71 documents.

## Écart observé puis corrigé

Avant la [correction des en-têtes](bilingual-cells-fr.md), la question « Incident P1 rate? » sur XLS retrouvait Atlas!B2 au rang 6 en lexical et en hybride avec les vecteurs de test. Avec MiniLM, les rangs étaient 7 et 4. Le contrôle échouait donc sur les deux piles. Le Recall@5 atteignait 141/142 en lexical sur les deux piles, 141/142 en hybride de test et 142/142 en hybride MiniLM. Après correction, les quatre recherches retrouvent cette cellule au premier rang. Les autres preuves restent dans les cinq premiers résultats.

Lors des essais exploratoires, la question anglaise mentionnait une remise absente de l’en-tête « Taux ». Nous avons utilisé la même question sans cette précision pour les deux versions de la comparaison. Le contrôle des tables larges garde un exemple distinct avec « Taux de remise ». Sur CSV et TSV, le libellé de ligne pouvait aussi devancer la cellule attendue à égalité de score.

## Lire les temps

Mac Apple M5 Pro, 64 Gio, Docker Linux ARM64 sous Colima avec 4 processeurs virtuels et 7,74 Gio, Python 3.12, PostgreSQL 17.12 avec pgvector, Tesseract 5.5.0. Mesures locales avec d’autres contrôles en cours. Un seul fichier par extension et des contenus courts limitent la portée des résultats. Le p95 est la valeur au rang ⌈0,95 × effectif⌉ dans la série triée, soit le maximum pour les petits groupes. Les débits divisent le nombre d’opérations par la somme des durées.

Le travail correspond à la somme des étapes chronométrées par le diagnostic, hors transfert et attente en file. Le pic lecteur est le maximum de mémoire résidente relevé par fichier dans le traitement isolé. Pour le transfert complet, voir [le lot de 100 fichiers](binary-imports-fr.md). La recherche chronomètre trois appels hybrides supplémentaires par question après le premier, soit 426 mesures, avec session, droits, calcul des vecteurs et classement depuis le Mac, sans transport HTTP. Les trois rangs doivent rester stables.

### Vecteurs de test

| Famille | Fichiers | Lexical ≤5 | Hybride ≤5 | Hybride premier | Travail médiane / p95 (ms) | Fichiers/s | Pic lecteur (Mio) | Recherche médiane / p95 (ms) | Requêtes/s |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Code | 17 | 34 | 34 | 34 | 223,0 / 231,0 | 4,47 | 44,2 | 6,509 / 7,862 | 150,55 |
| Données et XML | 10 | 20 | 20 | 20 | 232,0 / 465,0 | 3,61 | 45,3 | 6,431 / 7,350 | 154,18 |
| Schémas | 3 | 6 | 6 | 6 | 382,0 / 412,0 | 2,58 | 52,1 | 6,432 / 8,034 | 153,22 |
| Images | 10 | 20 | 20 | 20 | 342,0 / 368,0 | 2,92 | 52,6 | 6,320 / 7,479 | 154,77 |
| Courriels | 3 | 6 | 6 | 6 | 273,0 / 283,0 | 3,66 | 49,6 | 7,006 / 8,241 | 143,61 |
| PDF | 1 | 2 | 2 | 2 | 569,0 / 569,0 | 1,76 | 73,4 | 6,753 / 7,261 | 147,04 |
| Tableurs | 7 | 14 | 14 | 14 | 243,0 / 272,0 | 4,05 | 43,2 | 6,198 / 8,642 | 152,47 |
| Présentations | 4 | 8 | 8 | 8 | 661,0 / 731,0 | 1,60 | 42,8 | 6,837 / 7,456 | 147,04 |
| Texte et édition | 11 | 22 | 22 | 22 | 256,0 / 279,0 | 4,02 | 46,2 | 6,819 / 11,831 | 135,50 |
| Traitement de texte | 5 | 10 | 10 | 10 | 242,0 / 268,0 | 4,05 | 43,2 | 6,680 / 7,851 | 147,18 |
| Ensemble | 71 | 142 | 142 | 142 | 243,0 / 569,0 | 3,42 | 73,4 | 6,563 / 8,241 | 148,56 |

### MiniLM multilingue quantifié sur CPU

| Famille | Fichiers | Lexical ≤5 | Hybride ≤5 | Hybride premier | Travail médiane / p95 (ms) | Fichiers/s | Pic lecteur (Mio) | Recherche médiane / p95 (ms) | Requêtes/s |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Code | 17 | 34 | 34 | 34 | 231,0 / 256,0 | 4,29 | 44,2 | 8,527 / 11,345 | 111,94 |
| Données et XML | 10 | 20 | 20 | 20 | 234,0 / 477,0 | 3,56 | 45,3 | 8,247 / 10,947 | 112,96 |
| Schémas | 3 | 6 | 6 | 6 | 377,0 / 399,0 | 2,61 | 52,1 | 8,311 / 13,404 | 109,86 |
| Images | 10 | 20 | 20 | 20 | 352,0 / 373,0 | 2,86 | 52,4 | 8,006 / 9,228 | 120,72 |
| Courriels | 3 | 6 | 6 | 6 | 314,0 / 342,0 | 3,21 | 49,6 | 8,828 / 11,746 | 107,70 |
| PDF | 1 | 2 | 2 | 2 | 559,0 / 559,0 | 1,79 | 73,4 | 7,890 / 9,836 | 120,45 |
| Tableurs | 7 | 14 | 14 | 14 | 265,0 / 284,0 | 3,95 | 43,2 | 8,367 / 9,869 | 117,62 |
| Présentations | 4 | 8 | 8 | 8 | 684,5 / 742,0 | 1,55 | 42,9 | 8,567 / 9,554 | 114,88 |
| Texte et édition | 11 | 22 | 22 | 22 | 273,0 / 306,0 | 3,74 | 46,2 | 9,313 / 12,964 | 100,70 |
| Traitement de texte | 5 | 10 | 10 | 10 | 258,0 / 287,0 | 3,75 | 43,2 | 8,636 / 10,074 | 115,04 |
| Ensemble | 71 | 142 | 142 | 142 | 258,0 / 559,0 | 3,30 | 73,4 | 8,511 / 11,435 | 112,03 |

Les pics des conteneurs API, worker et base sont respectivement de 171,7 / 178,0 / 172,3 Mio avec les vecteurs de test et de 734,6 / 720,3 / 150,9 Mio avec MiniLM. Les compteurs cgroup incluent la préparation et les requêtes HTTP, excluent le client et le processus de mesure sur le Mac et atteignent leur maximum à des instants potentiellement différents. Ne pas additionner ces maxima pour estimer la mémoire simultanée.
