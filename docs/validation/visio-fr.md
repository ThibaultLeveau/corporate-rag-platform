# Contrôler les formes visibles dans Visio

## Fichier et comparateurs

Le [paquet VSDX](https://learn.microsoft.com/en-us/office/client-developer/visio/introduction-to-the-visio-file-formatvsdx) relie les pages physiques à leurs parties XML. Dans `tests/data/support.vsdx` (4 002 octets), la Belgique précède la France malgré les noms `page2.xml` et `page1.xml`. Sur chaque page de 10 × 3,5 pouces, la forme 5 centrée à 7 et 1,52 pouces mesure 5,25 × 1,18 pouces. Elle recouvre le texte 999. Le lecteur vérifie [HideText](https://learn.microsoft.com/en-us/office/client-developer/visio/hidetext-cell-miscellaneous-section) pour 777 et la [visibilité des calques](https://learn.microsoft.com/en-us/office/client-developer/visio/visible-cell-layers-section) pour 666. Le commentaire 888 reste hors des libellés.

Après `make install`, préparer Poppler (`pdftoppm`) et lancer les commandes ci-dessous. Le générateur n’utilise que la bibliothèque standard. Contrôler deux générations identiques. Les comparateurs facultatifs restent isolés, réservés à ces données fictives. Les versions des paquets Debian peuvent évoluer. Les images du produit n’intègrent ni [libvisio](https://github.com/LibreOffice/libvisio) ni [LibreOffice](https://www.libreoffice.org/licenses/) (MPL 2.0).

```sh
set -eu
.venv/bin/python docs/validation/fixtures/make_visio.py
echo '5992ec5d2e722398cb791e31a77097ee32c90079a8ff3be960cf8ad33c353e96  tests/data/support.vsdx' | shasum -a 256 -c -
mkdir -p .local/checks/visio
docker build -t local-visio-reference - <<'DOCKER'
FROM debian:trixie-slim
RUN apt-get -o Acquire::Retries=2 -o Acquire::http::Timeout=15 update && apt-get install -y --no-install-recommends libvisio-tools libreoffice-draw-nogui fonts-liberation time
DOCKER
reference() {
  docker run --rm --network none --read-only --memory=768m --cpus=1 --pids-limit=100 --cap-drop=ALL --user 10001:10001 -e HOME=/tmp --tmpfs /tmp:size=150m,nosuid,nodev -v "$PWD/tests/data:/examples:ro" local-visio-reference "$@"
}
reference /usr/bin/time -v vsd2raw /examples/support.vsdx >.local/checks/visio/raw.txt
reference sh -c 'timeout 25 /usr/bin/time -v libreoffice -env:UserInstallation=file:///tmp/lo --headless --convert-to pdf --outdir /tmp /examples/support.vsdx >&2 && cat /tmp/support.pdf' >.local/checks/visio/support.pdf
pdftoppm -scale-to 960 -png .local/checks/visio/support.pdf .local/checks/visio/page
docker build -t local-visio-test .
docker run --rm --network none --read-only --memory=768m --cpus=1 --pids-limit=100 \
  -v "$PWD/tests/data:/evidence:ro" -v "$PWD/service:/app/service:ro" -i local-visio-test \
  python - support.vsdx < docs/validation/fixtures/bench_diagrams.py
```

## Résultats et coût

Inspecter `raw.txt` et `page-*.png` dans `.local/checks/visio`. Sur Linux arm64 à un cœur, `vsd2raw` (libvisio 0.1.7) conserve les deux pages, mais aussi le texte recouvert et le calque masqué. Son export XHTML présente encore le calque. La conversion PDF par LibreOffice Draw 26.8.3.1 reproduit les deux pages et masque correctement le texte sur les images. Une extraction brute du texte de ce PDF contient encore 999. LibreOfficeDev 26.8 alpha du Mac n’a pas ouvert le fichier. L’ouverture dans Visio reste à vérifier.

Une lecture du témoin avec `vsd2raw` consomme moins de 10 ms de processeur et atteint 7 040 Kio résidents. Une conversion à froid en PDF consomme 160 ms de processeur et atteint 128 544 Kio. Les outils de comparaison répondent à des besoins différents. Les images d’évaluation isolées passent de 63 683 852 à 79 674 722 octets avec libvisio et GNU time, puis à 198 001 654 octets avec Draw et les polices. Le service réutilise le [contrôle visuel des libellés](svg-fr.md) sans nouvelle dépendance. L’image locale du worker passe de 258 748 225 à 258 855 965 octets.

Sur Mac M5 Pro, 64 Gio, 20 lectures isolées du fichier en mémoire par le worker Linux arm64 à un cœur et 768 Mio, hors embeddings et génération. Médiane 641,34 ms, p95 au rang 19 de 677,14 ms, processeur cumulé des processus enfants 8 930,96 ms, pic résident 143 056 Kio. La page rendue mesure 960 × 336 pixels. Le centre de la ligne France est à 70 % de la largeur et 57 % de la hauteur. Contrôler les six libellés, dont les deux délais, et l’absence des quatre leurres de chaque page.

## Citation et refus

Lancer `make check`. Sur les deux questions de `tests/test_svg.py`, le VSDX était refusé en 422, sans source parmi les cinq premières. La forme 5 de la page 2 (passage 6, France, 15 minutes) doit arriver première en lexical et hybride dans les deux langues. Le passage 3 (Belgique, 45 minutes) appartient à la première page. Le corpus commun conserve 5/6 et 6/6. Vérifier également l’accès aux pièces jointes, le refus après révocation et les restrictions de l’aperçu seul. `tests/test_visio.py` couvre les gabarits, les groupes, les styles hérités, les liens externes et les géométries incompatibles. Contrôler le zoom au clavier dans `web/tests/diagrams.spec.ts`.
