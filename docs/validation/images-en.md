# Check an animation and a photo

## Locations and OCR

1. Run `make check`. In `tests/ocr_checks.py`, each of the ten image extensions has a still scan. Two additional HEIC and HEIF photos require rotation. A GIF and two TIFFs have three pages each. The blank second page yields no passage. The P1 response time must appear on page 3. A GIF comment and a photo description contain a decoy value that must stay out of passages.
2. Check rejections in `tests/test_scan_formats.py` and recovery in `tests/test_image_pages.py`. Compare an isolated frame with the same frame read in sequence. A truncated GIF, collection or file above the limit must never succeed on the strength of the first frame alone.
3. Replay `web/tests/camera-scans.spec.ts`. With a preview-only photo, the contributor can see the region during review. Once approved, both original and region are denied. On the GIF, the source opens the third frame showing “P1 sous 15 minutes”. Remove team access and check that this evidence disappears. CI models are deterministic and OCR uses local Tesseract.

In 0054 all three extensions were rejected. The earlier corpus had 0 errors in 240 clean characters. The extended 0055 corpus had 0 in 384. On an M5 Pro Mac with a Docker arm64 worker, 4 vCPUs, 7.74 GiB and French and English Tesseract, one serial pass over 15 files and 21 frames took 6,135 ms. Median and nearest-rank p95 were 289 and 990 ms per file, 286 and 500 ms per frame. Timing covers subprocess startup and excludes fixture generation. The container peak of 231,981,056 bytes also includes synthetic photo encoding. Three frames were blank and the response time was always correct. Clean scans do not measure performance on photos taken in the field.

## Compare readers

Use an empty test directory in a working copy with dependencies installed. Keep the second HEIF library in an independent comparison environment.

```sh
mkdir -p .local/images
FILES_DIR="$PWD/.local/images" .venv/bin/python -m tests.corpus
uv venv --python 3.12 .local/heif
uv pip install --python .local/heif/bin/python pillow==13.0.0 pi-heif==1.4.0
for method in gif gif-checked heif-checked; do
  PYTHONPATH=. .venv/bin/python docs/validation/fixtures/bench_images.py "$method" .local/images
done
.local/heif/bin/python docs/validation/fixtures/bench_images.py pi .local/images
```

| Reader | Bytes | CPU for 50 reads (ms) | Median (ms) | p95 (ms) | Peak RSS (bytes) |
| --- | ---: | ---: | ---: | ---: | ---: |
| GIF · Pillow | 11872 | 166.7 | 3.37 | 3.89 | 30801920 |
| GIF · gif-checked | 11872 | 158.5 | 3.13 | 3.43 | 48513024 |
| HEIC · pi | 8820 | 119.4 | 2.35 | 2.53 | 31391744 |
| HEIC · heif-checked | 8820 | 121.7 | 2.42 | 2.60 | 42483712 |

On an M5 Pro Mac, 64 GiB and Python 3.12.16, each process reads the same bytes from memory after one warm-up, without OCR. Peak usage includes imports. All four variants recover the correct size and orientation of the high-contrast region. GIF reads recover three frames, including a blank one. These small timing differences do not demonstrate a speed advantage. Additional checks bound the frame count and verify structure before rendering.

[Pillow 13.0.0](https://pypi.org/project/Pillow/) (MIT-CMU) already provides GIF compositing. The new HEIF dependency is [pillow-heif 1.9.0](https://pypi.org/project/pillow-heif/), BSD 3-clause code with distributed GPLv2 binaries containing libheif 1.23.7, libde265 1.1.3 and x265. Consult the [bundled library notices](https://github.com/bigcat88/pillow_heif/blob/master/LICENSES_bundled.txt) before redistributing the image. HEVC encoding is used only for synthetic data. [pi-heif 1.4.0](https://pypi.org/project/pi-heif/) (LGPLv3, decode only, libheif 1.23.0) has lower peak usage but its publisher has discontinued it. Worker image size increased from 241,418,381 to 248,622,707 bytes on this machine.
