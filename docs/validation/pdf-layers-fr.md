# Contrôle des couches de texte PDF

## Fichiers et mesure

Le [scénario OCR](../../tests/ocr_checks.py) crée deux PDF synthétiques avec un titre natif, une page tournée à 90°, une page blanche et une dernière page comportant un titre, une image et un texte invisible erroné. Les transcriptions attendues des pages 2 et 4 sont « P1 sous 15 minutes » ou « P1 within 15 minutes », puis « Atlas Support 24 h ». L’image contient 24 h. Le texte invisible donne 99 h. Le titre de la dernière page fait partie du texte attendu.

Dans `make check`, observer les quatre lignes `Annotated` du worker Linux. Elles indiquent la langue du document, le numéro de page, la distance de Levenshtein, le nombre de caractères attendus, la concordance des nombres, la durée en millisecondes, la méthode et la concordance hors espaces. Le taux d’erreur de caractères divise la somme des distances par la longueur totale attendue, espaces inclus. Les titres, espaces et chiffres restent dans la comparaison.

## Résultats avant et après

Sur un Mac Apple M5 Pro, Docker arm64, 4 processeurs virtuels et 8 308 359 168 octets alloués, le même test compare le lecteur par page de la révision 0029 au lecteur de la révision 0030. Tesseract local, CPU, français et anglais ensemble. Un passage par page et par variante. Le temps comprend le démarrage du parseur isolé, le rendu et l’OCR. Le p95 utilise le rang supérieur.

| Mesure sur les quatre lectures | Avant | Après |
| --- | ---: | ---: |
| Erreurs sur 74 caractères | 24 | 2 |
| Taux d’erreur | 32,43 % | 2,70 % |
| Lectures avec tous les nombres exacts | 2/4 | 4/4 |
| Durée médiane | 927 ms | 757 ms |
| p95 | 955 ms | 876 ms |
| Pages par seconde | 1,08 | 1,32 |

Un cas de non-régression place des chiffres blancs, invisibles ou recouverts à côté d’un mot visible. Le parseur vérifie les pixels de chaque glyphe. Il écarte désormais la ligne incertaine et exige une lecture visuelle. Le résultat brut conserve une erreur d’espacement sur chacune des deux dernières pages. « 24h » devient « 24 h » lors de la relecture. Le [parcours navigateur](../../web/tests/ocr.spec.ts) français et anglais vérifie cette intervention, les durées des pages inchangées après validation et l’ouverture de la zone redressée de la page 2. Le [test d’accès](../../tests/test_pdf_layers.py) contrôle le contexte envoyé au générateur de test, l’absence du nombre masqué et l’effet d’une révocation.

Un essai distinct sur les mêmes parcours avec MiniLM multilingue quantifié local et Tesseract a réussi sur ordinateur en français et mobile en anglais. Le générateur reste déterministe. Les deux citations de la page tournée sont correctes. La mémoire maximale du conteneur worker, lue dans `memory.peak` après les deux parcours incluant aussi une image et un PDF en bandes, atteint 1 026 715 648 octets.

## Limites

Deux documents ne suffisent pas à estimer les performances d’un fonds réel. Le contrôle visuel vise les glyphes masqués, les superpositions et les encodages dégradés. Il ne valide pas le sens d’un texte visible ni tous les encodages de polices. Une alerte sur une version exploitable impose la relecture. Les anciennes publications ne sont pas modifiées.
