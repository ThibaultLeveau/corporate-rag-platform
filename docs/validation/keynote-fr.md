# Contrôler une présentation Keynote

## Cas reproductible

1. Lancer `make check`. Le jeu d’essai `tests/data/atlas.key` de 45 433 octets contient deux diapositives et une note fictive. La première diapositive est ignorée. La seconde porte un titre et neuf cellules. Vérifier les dix passages et l’absence de « MASKED », de la note à 809 € et du titre du masque. Le fichier repose sur une [table vide](https://github.com/psobot/keynote-parser/blob/56a4d3b0d38c999f4273d084acd45415665e2030/tests/data/table.key) de [keynote-parser](https://pypi.org/project/keynote-parser/) 1.14.5.0, [licence MIT](fixtures/keynote-license.txt). Pour reconstruire le jeu dans un espace de test, utiliser les commandes ci-dessous. Le script vérifie l’empreinte avant lecture, retire les miniatures et ajoute les valeurs, la diapositive ignorée et la note. Les outils de génération ne sont pas requis en production ni dans la CI.

```sh
curl -fsS --max-time 30 -o table.key https://raw.githubusercontent.com/psobot/keynote-parser/56a4d3b0d38c999f4273d084acd45415665e2030/tests/data/table.key
uv run --locked --script docs/validation/fixtures/make_keynote.py table.key
```

2. Dans `tests/test_presentations.py`, interroger le tarif Pro France 2026 dans les deux langues. Avant cette modification, KEY était refusé et aucune réponse ne pouvait citer la source. La cellule B2 de la diapositive 2, bloc 2, arrive désormais première en lexical et en hybride. Recall@5 de 2/2 dans chaque mode. Le corpus commun conserve 5/6 et 6/6. La ligne A2:C2 doit associer 149 € HT à 12 mois. Contrôler les refus après révocation et depuis une organisation distincte, y compris les routes de l’original en aperçu seul.
3. Vérifier dans `tests/test_keynote.py` le rejet des cycles et des références vers une note, un autre composant ou le masque. Les diapositives restent comptées dans l’ordre physique. Les [notes du présentateur](https://support.apple.com/guide/keynote/add-and-view-presenter-notes-tand1a4ee7c/mac) demeurent dans l’original. Si elles sont confidentielles, activer **Aperçu seul** ou les retirer avant import. Les graphiques et les anciens formats sans IWA ne sont pas pris en charge.

## Captures et mesures des quatre formats

1. Reprendre le modèle vide ci-dessus et exécuter `uv run --locked --script docs/validation/fixtures/make_keynote.py table.key capture`. Le fichier `tests/data/capture.key` de 56 678 octets place une image et un cache blanc sur la première diapositive. Le lecteur indépendant `key2raw` retrouve les deux objets dans le bon ordre et le rendu de `key2xhtml` laisse « P1 sous 15 minutes » visible. Contrôle effectué sans ouvrir Keynote sur le Mac.
2. Exécuter `make check`. Le bloc 2 de la diapositive 1 doit fournir cette ligne. Le 777 recouvert, la description 888, la deuxième diapositive sautée et les notes restent absents. La diapositive 3 contient la cellule B2 à 149 € HT, bloc 2. Vérifier les refus dans `tests/test_keynote_capture.py` et la révocation dans `web/tests/camera-scans.spec.ts`. Sur les deux questions de `tests/test_slide_capture.py`, la source passe de 0/2 à 2/2 parmi les cinq premières et arrive en tête en lexical et hybride.
3. Exécuter `make measure-presentations`. Mac M5 Pro, worker arm64 de 4 processeurs virtuels, 8 308 359 168 octets disponibles dans la machine virtuelle. Cinq lectures successives de chacun des quatre fichiers de trois diapositives avec OCR français et anglais. Mesure du fichier en mémoire au retour des passages validés par le processus isolé, sans embeddings ni génération. Le p95 utilise le rang entier supérieur.

| Format | Médiane en ms | p95 en ms | Fichiers/s |
| --- | ---: | ---: | ---: |
| PPTX | 347,5 | 364,1 | 2,90 |
| ODP | 364,4 | 388,5 | 2,79 |
| PPT | 360,1 | 403,5 | 2,75 |
| KEY | 362,0 | 389,3 | 2,78 |
| Ensemble | 354,9 | 389,3 | 2,80 |

Les 20 lectures retrouvent chacune la zone P1 exacte et la bonne cellule de prix. Les 18 caractères attendus, dont les chiffres du délai, sont identiques à chaque lecture. Temps processeur du groupe de contrôle de 7 027 ms et pic mémoire de 137 318 400 octets. Ces fichiers nets ne représentent ni les grands diaporamas ni les images dégradées.

## Comparaison

Sur Mac Apple M5 Pro, conteneurs Linux arm64, un processeur et 256 Mio par conteneur. Après une lecture de chauffe, effectuer 50 lectures sur le même fichier, vérifications incluses. Le p95 est la 48e durée triée. Le pic mémoire est celui du groupe de contrôle du conteneur. Le processeur inclut les sous-processus de conversion.

```sh
docker build -t atlas-key-reader .
docker build -t atlas-key-text - <<'DOCKER'
FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends libetonyek-tools=0.1.12-1
DOCKER
for reader in native key2text; do
  image=atlas-key-reader
  if [ "$reader" = key2text ]; then image=atlas-key-text; fi
  docker run --rm --cpus=1 --memory=256m --network=none --read-only \
    --user 10001:10001 -e PYTHONPATH=/app \
    -v "$PWD/docs/validation/fixtures/bench_keynote.py:/bench.py:ro" \
    -v "$PWD/tests/data/atlas.key:/atlas.key:ro" \
    "$image" python /bench.py "$reader" /atlas.key
done
```

| Lecteur | Médiane / p95 en ms | Processeur en ms | Pic en octets | Résultat |
| --- | ---: | ---: | ---: | --- |
| Application | 11,21 / 13,21 | 559,2 | 26 411 008 | 10 passages, repère B2, aucun témoin privé |
| key2text 0.1.12 | 11,69 / 13,86 | 587,3 | 14 544 896 | Prix correct, diapositive ignorée et note privée incluses, coordonnées perdues |

[libetonyek](https://github.com/LibreOffice/libetonyek) sous MPL 2.0 confirme la présence des contenus de contrôle dans le fichier. Sa sortie texte brute ne permet pas de décider quelle preuve publier. Le service réutilise le lecteur iWork sans nouveau paquet. La première construction isolée de l’image du worker passe de 241 410 144 à 241 418 381 octets avant la mise à jour des guides. Ces mesures sur un petit fichier ne prédisent ni le débit de production ni le coût d’une présentation volumineuse. Le fichier a été décodé par deux lecteurs indépendants. L’ouverture dans l’application Apple reste à vérifier.
