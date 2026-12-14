# Vérifier deux pages Draw.io

## Références synthétiques

Le [format Draw.io](https://www.drawio.com/docs/reference/file-format/) associe une page à chaque onglet et autorise la réutilisation des identifiants. Le générateur produit deux fichiers de même contenu. Régénérer deux fois, comparer les SHA-256, puis exécuter les contrôles après `make install`.

| Fichier | Octets | SHA-256 |
| --- | ---: | --- |
| `support.drawio` | 4 208 | `6bdce58f8031181efa1097c2a16e8ceda8f7ca8599d5b51ff3b58cff5d5b6271` |
| `compact.drawio` | 1 999 | `7e0e4f3c685395eb0ef1105831ee70cb831db2a1e22d228b3ea4a6db9d178b77` |

Le comparateur facultatif vérifie les empreintes des fichiers et de la bibliothèque avant lecture. Il réserve mxGraph 4.2.2 (Apache 2.0, paquet npm abandonné) à cette référence isolée. Aucun fichier client, aucune dépendance ajoutée à l’application. Le schéma XSD 1.0 valide la variante XML. La comparaison décompresse l’autre variante avec Node, vérifie les attributs des deux arbres et dessine chaque page dans Chromium hors ligne. Inspecter `.local/checks/reference1.png` et `reference2.png`.

```sh
set -eu
.venv/bin/python docs/validation/fixtures/make_drawio.py
mkdir -p .local/checks
(
  cd .local/checks
  curl -fsS --max-time 15 https://www.drawio.com/xsd/mxfile-1.0.xsd -o mxfile-1.0.xsd
  echo '905db85d4e8ebec0e91518cdd62982e0afb3f09ebdcaf9e6b1952957a606639a  mxfile-1.0.xsd' | shasum -a 256 -c -
  npm pack mxgraph@4.2.2 --ignore-scripts --silent --fetch-retries 1 --fetch-timeout 9500
  test "$(openssl dgst -sha512 -binary mxgraph-4.2.2.tgz | openssl base64 -A)" = "FrJc5AxzXSqiQNF+8CyJk6VxuKO4UVPgw32FZuFZ3X9W+JqOAQBTokZhh0ZkEqGpEOyp3z778ssmBTvdrTAdqw=="
  tar -xzf mxgraph-4.2.2.tgz package/javascript/mxClient.min.js
)
xmllint --nonet --noout --schema .local/checks/mxfile-1.0.xsd tests/data/support.drawio
node docs/validation/fixtures/check_drawio.cjs
docker build -t local-diagram-test .
for file in support.drawio compact.drawio;do
docker run --rm --network none --read-only --memory=768m --cpus=1 --pids-limit=100 \
  -v "$PWD/tests/data:/evidence:ro" -v "$PWD/service:/app/service:ro" -i local-diagram-test \
  python - "$file" < docs/validation/fixtures/bench_diagrams.py
done
```

## Fidélité et coût

Les deux pages ont un cadre de 900 × 296 pixels. La cellule `response` occupe le rectangle de coin (398, 110), largeur 464, hauteur 110. Le contrôle indépendant retrouve les deux délais et ignore le calque et la forme invisibles. Le texte recouvert est toujours dans le modèle de dessin. La simple lecture du modèle ne suffit donc pas. Le [contrôle visuel des libellés](svg-fr.md) conserve les 8 libellés attendus, dont les deux liaisons P1, et écarte les cinq leurres de chaque page. La présentation normalise la police et la graisse du HTML.

Mesures sur Mac M5 Pro, 64 Gio. Un lancement du comparateur indépendant sous macOS avec `/usr/bin/time -l` prend 0,30 s, 0,28 s utilisateur et 0,09 s système, pic résident rapporté de 125 878 272 octets. Le comparateur vérifie le dessin uniquement. Le service mesure 20 lectures complètes par fichier en sous-processus Linux arm64 à un cœur et 768 Mio, contrôle des pixels compris. Les scénarios diffèrent. Aucune nouvelle bibliothèque dans le worker, image locale non compressée de 258 586 898 à 258 613 645 octets.

| Source | Médiane | p95 | CPU cumulé | Pic |
| --- | --- | --- | --- | --- |
| XML | 624,48 ms | 786,70 ms | 8 739,91 ms | 142 820 Kio |
| Compressée | 608,65 ms | 635,16 ms | 8 499,60 ms | 143 092 Kio |

## Preuve et refus

Lancer `make check`. Sur les deux questions de `tests/test_svg.py`, la source était absente des cinq premières (HTTP 422 à l’envoi). Elle arrive première en lexical et hybride dans les deux langues. Vérifier la page 2, le passage 8, le libellé France et les 15 minutes. La page 1 donne 45 minutes. Le corpus commun conserve 5/6 et 6/6. Vérifier le refus après révocation et les pièces attachées avec et sans original. Un renommage du fichier compressé en XML donnait quatre passages encodés. Vérifier le refus et le retrait des anciennes lectures dans `tests/test_drawio.py` et `tests/test_svg_history.py`.
