# Contrôler une présentation Keynote

## Cas reproductible

1. Lancer `make check`. Le jeu d’essai `tests/data/atlas.key` de 45 433 octets contient deux diapositives et une note fictive. La première diapositive est ignorée. La seconde porte un titre et neuf cellules. Vérifier les dix passages et l’absence de « MASKED », de la note à 809 € et du titre du masque. Le fichier repose sur une [table vide](https://github.com/psobot/keynote-parser/blob/56a4d3b0d38c999f4273d084acd45415665e2030/tests/data/table.key) de [keynote-parser](https://pypi.org/project/keynote-parser/) 1.14.5.0, [licence MIT](fixtures/keynote-license.txt). Pour reconstruire le jeu dans un espace de test, utiliser les commandes ci-dessous. Le script vérifie l’empreinte avant lecture, retire les miniatures et ajoute les valeurs, la diapositive ignorée et la note. Les outils de génération ne sont pas requis en production ni dans la CI.

```sh
curl -fsS --max-time 30 -o table.key https://raw.githubusercontent.com/psobot/keynote-parser/56a4d3b0d38c999f4273d084acd45415665e2030/tests/data/table.key
uv run --locked --script docs/validation/fixtures/make_keynote.py table.key
```

2. Dans `tests/test_presentations.py`, interroger le tarif Pro France 2026 dans les deux langues. Avant cette modification, KEY était refusé et aucune réponse ne pouvait citer la source. La cellule B2 de la diapositive 2, bloc 2, arrive désormais première en lexical et en hybride. Recall@5 de 2/2 dans chaque mode. Le corpus commun conserve 5/6 et 6/6. La ligne A2:C2 doit associer 149 € HT à 12 mois. Contrôler les refus après révocation et depuis une organisation distincte, y compris les routes de l’original en aperçu seul.
3. Vérifier dans `tests/test_keynote.py` le rejet des cycles et des références vers une note, un autre composant ou le masque. Les diapositives restent comptées dans l’ordre physique. Les [notes du présentateur](https://support.apple.com/guide/keynote/add-and-view-presenter-notes-tand1a4ee7c/mac) demeurent dans l’original. Si elles sont confidentielles, activer **Aperçu seul** ou les retirer avant import. Une image, un graphique ou un ancien format sans IWA ne constituent pas une preuve prise en charge.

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
