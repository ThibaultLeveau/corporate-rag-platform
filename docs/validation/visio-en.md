# Check visible shapes in Visio

## Fixture and independent readers

The [VSDX package](https://learn.microsoft.com/en-us/office/client-developer/visio/introduction-to-the-visio-file-formatvsdx) links physical pages to their XML parts. In `tests/data/support.vsdx` (4,002 bytes), Belgium precedes France despite the names `page2.xml` and `page1.xml`. On each 10 × 3.5 inch page, shape 5 centered at 7 and 1.52 inches measures 5.25 × 1.18 inches. It covers the text 999. The reader checks [HideText](https://learn.microsoft.com/en-us/office/client-developer/visio/hidetext-cell-miscellaneous-section) for 777 and [layer visibility](https://learn.microsoft.com/en-us/office/client-developer/visio/visible-cell-layers-section) for 666. The comment 888 stays out of the labels.

After `make install`, prepare Poppler (`pdftoppm`) and run the commands below. The generator uses only the standard library. Check that two builds are identical. The optional independent readers run in isolation on synthetic data only. Debian package versions may change. The application images include neither [libvisio](https://github.com/LibreOffice/libvisio) nor [LibreOffice](https://www.libreoffice.org/licenses/) (MPL 2.0).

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

## Results and cost

Inspect `raw.txt` and `page-*.png` under `.local/checks/visio`. On one Linux arm64 core, `vsd2raw` (libvisio 0.1.7) preserves both pages but includes covered text and the hidden layer. Its XHTML output still shows that layer. PDF conversion with LibreOffice Draw 26.8.3.1 reproduces both pages and hides the text correctly in the images. Raw text extraction from this PDF still includes 999. LibreOfficeDev 26.8 alpha on the Mac could not open the file. Opening it in Visio remains unverified.

One `vsd2raw` read uses less than 10 ms of CPU and reaches 7,040 KiB resident. A cold PDF conversion uses 160 ms of CPU and reaches 128,544 KiB. These independent tools serve different purposes. Isolated evaluation images grow from 63,683,852 to 79,674,722 bytes with libvisio and GNU time, then to 198,001,654 bytes with Draw and fonts. The service reuses [visual label checks](svg-en.md) with no new dependency. The local worker image grows from 258,748,225 to 258,855,965 bytes.

On an M5 Pro Mac with 64 GiB, the Linux arm64 worker ran 20 isolated reads from memory with one core and 768 MiB, excluding embeddings and generation. Median 641.34 ms, p95 at rank 19 of 677.14 ms, cumulative child CPU 8,930.96 ms, peak resident memory 143,056 KiB. The rendered page measures 960 × 336 pixels. The center of the France line is at 70% of the width and 57% of the height. Check all six labels including both response times and the absence of the four decoys on each page.

## Citation and denials

Run `make check`. For both questions in `tests/test_svg.py`, VSDX was rejected with 422 with no source in the top five. Shape 5 on page 2 (passage 6, France, 15 minutes) should rank first in lexical and hybrid search in both languages. Passage 3 (Belgium, 45 minutes) belongs to the first page. The shared corpus retains 5/6 and 6/6. Also verify access to attachments, denial after revocation and preview-only restrictions. `tests/test_visio.py` covers masters, groups, inherited styles, external links and unsupported geometry. Check keyboard zoom in `web/tests/diagrams.spec.ts`.
