# Vérifier une preuve dans un schéma SVG

## Reproduire le dessin et la police

Le fichier synthétique `tests/data/support.svg` contient 1 754 octets, SHA-256 `4ef5991380443b760384d10e7b0ee6b73488e0fda162abc0ec991e317aea6b2a`. La page de 960 × 420 pixels sépare la Belgique (45 minutes) et la France (15 minutes). Après `make install`, exécuter les scripts dans cet ordre sur une machine avec la bibliothèque Cairo disponible. Seul le fichier fictif connu doit être passé au comparateur de moteurs.

```sh
uv run --locked --script docs/validation/fixtures/make_inter.py
uv run --locked --script docs/validation/fixtures/bench_svg.py cairo
uv run --locked --script docs/validation/fixtures/bench_svg.py resvg
docker build -t local-diagram-test .
docker run --rm --network none --read-only --memory=768m --cpus=1 --pids-limit=100 \
  -v "$PWD/tests/data:/evidence:ro" -v "$PWD/service:/app/service:ro" -i local-diagram-test \
  python - < docs/validation/fixtures/bench_diagrams.py
```

La police Inter du client, sous licence [SIL OFL 1.1](../../service/fonts/LICENSE.txt), est décompressée sans modifier ses glyphes. FontTools 4.69.1 et Brotli 1.2.1, sous licence MIT, servent à la construction hors ligne du TTF. Vérifier deux générations identiques de `service/fonts/Inter.ttf` avec SHA-256 `df4b75635557028bb5340a6be55909af9bb9dc69cc9867f011dc642ec3e0f4d8`. Ne pas embarquer les dépendances du comparateur dans le service.

## Coût et précision

Cinquante rendus bruts en mémoire par moteur sur un Mac Apple M5 Pro, 64 Gio, Python 3.12.16. La zone correspond aux pixels différents après suppression du libellé français. Coordonnées gauche, haut, droite, bas en pixels. Le temps CPU cumulé comprend la comparaison, le pic mémoire celui du processus.

| Moteur | Zone | Médiane | p95 | CPU | Pic mémoire |
| --- | --- | --- | --- | --- | --- |
| [CairoSVG 2.9.1](https://cairosvg.org/documentation/) et Cairo 1.18.6 | 530, 324, 846, 342 | 11,32 ms | 13,41 ms | 585,62 ms | 70 221 824 octets |
| [resvg-py 0.5.0](https://pypi.org/project/resvg-py/) | 530, 323, 857, 342 | 14,71 ms | 15,88 ms | 733,90 ms | 37 617 664 octets |

CairoSVG (LGPL 3 ou ultérieure) est plus rapide ici. La bibliothèque Python resvg-py (MIT) permet de limiter le rendu à la police fournie, sans installation de Cairo ni recherche de polices hôte, et utilise moins de mémoire dans cette mesure. Le worker Linux arm64 passe de 256 273 587 à 258 583 834 octets avec cette dépendance, la police et les modifications du lot. Valeurs locales des images Docker non compressées.

Vingt lectures complètes du fichier en mémoire par le sous-processus isolé sur Linux arm64, un cœur, plafond de 768 Mio. Médiane 551,20 ms, p95 656,58 ms, CPU cumulé des enfants 7 980,52 ms, pic 143 000 Kio. Chaque libellé est isolé avec une marge de 16 pixels et des couleurs témoins sur les caractères extrêmes. On vérifie sa contribution par différence avec le dessin sans ce libellé. Chaque pixel d’encre d’alpha au moins 96 doit modifier un canal d’au moins 8 sur 255. Un texte trop faible peut être omis. Les deux moteurs donnent des contours différents. Le contrôle porte sur l’aperçu figé en Inter.

## Recherche et autorisations

Avec `make check`, contrôler page 1, passage 5, forme `fr-escalation`. Pour les deux questions de `tests/test_svg.py`, la proportion de preuves attendues parmi les cinq premiers résultats passe de 0/2 (format refusé) à 2/2, au premier rang en lexical et hybride. Le corpus commun garde 5/6 et 6/6. Vérifier l’absence des cinq leurres dans les résultats et le contexte, les refus entre équipes, la révocation en session ouverte, la restauration, les pièces jointes et l’aperçu seul. Les données synthétiques ne mesurent pas la couverture de tous les exports d’éditeurs.
