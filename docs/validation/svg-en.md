# Verify evidence in an SVG diagram

## Reproduce the drawing and font

Synthetic file `tests/data/support.svg` is 1,754 bytes, SHA-256 `4ef5991380443b760384d10e7b0ee6b73488e0fda162abc0ec991e317aea6b2a`. The 960 × 420 page separates Belgium (45 minutes) and France (15 minutes). After `make install`, run the scripts in order on a machine with the Cairo library available. Only feed the known synthetic file to the engine comparison.

```sh
uv run --locked --script docs/validation/fixtures/make_inter.py
uv run --locked --script docs/validation/fixtures/bench_svg.py cairo
uv run --locked --script docs/validation/fixtures/bench_svg.py resvg
docker build -t local-diagram-test .
docker run --rm --network none --read-only --memory=768m --cpus=1 --pids-limit=100 \
  -v "$PWD/tests/data:/evidence:ro" -v "$PWD/service:/app/service:ro" -i local-diagram-test \
  python - < docs/validation/fixtures/bench_diagrams.py
```

The client’s Inter font, licensed under [SIL OFL 1.1](../../service/fonts/LICENSE.txt), is unpacked without changing glyphs. FontTools 4.69.1 and Brotli 1.2.1, both MIT, build the TTF offline. Check that two runs produce identical `service/fonts/Inter.ttf` files with SHA-256 `df4b75635557028bb5340a6be55909af9bb9dc69cc9867f011dc642ec3e0f4d8`. Keep comparison dependencies out of the service.

## Cost and accuracy

Fifty raw in-memory renders per engine on an Apple M5 Pro Mac, 64 GiB, Python 3.12.16. The region covers pixels changed after removing the French label. Coordinates are left, top, right, bottom in pixels. Cumulative CPU time includes the comparison. Peak memory is for the process.

| Engine | Region | Median | p95 | CPU | Peak memory |
| --- | --- | --- | --- | --- | --- |
| [CairoSVG 2.9.1](https://cairosvg.org/documentation/) and Cairo 1.18.6 | 530, 324, 846, 342 | 11.32 ms | 13.41 ms | 585.62 ms | 70,221,824 bytes |
| [resvg-py 0.5.0](https://pypi.org/project/resvg-py/) | 530, 323, 857, 342 | 14.71 ms | 15.88 ms | 733.90 ms | 37,617,664 bytes |

CairoSVG (LGPL 3 or later) was faster here. The resvg-py binding (MIT) lets the service restrict rendering to the bundled font without installing Cairo or querying host fonts and uses less memory in this measurement. The Linux arm64 worker grows from 256,273,587 to 258,583,834 bytes including this dependency, the font and other changes in this delivery. Local uncompressed Docker image sizes.

Twenty complete reads of the in-memory file by the isolated subprocess on Linux arm64, one CPU, 768 MiB limit. Median 551.20 ms, p95 656.58 ms, cumulative child CPU 7,980.52 ms, peak 143,000 KiB. Each label is isolated with a 16-pixel margin and distinct colors on the first and last characters. Compare the drawing with and without that label. Each ink pixel with alpha of at least 96 must change one channel by at least 8 out of 255. Faint text may be omitted. The engines produce different outlines. The check applies to the static Inter preview.

## Search and access

With `make check`, verify page 1, passage 5, shape `fr-escalation`. For both questions in `tests/test_svg.py`, the fraction of expected sources among the first five results goes from 0/2 (unsupported format) to 2/2 at rank one in lexical and hybrid search. The shared corpus stays at 5/6 and 6/6. Check that the five decoys stay out of results and model context, then verify sibling team denials, revocation in an open session, restoration, attachments and preview-only mode. Synthetic data does not measure coverage across all editors.
