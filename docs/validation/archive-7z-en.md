# Validate 7Z reading

## Reproduction

Use an empty output folder on a Mac with libarchive, uv, Python 3.12 and Docker. Only the generator needs the 7-Zip program, here 25.01 on Debian 13. It creates only synthetic files and refuses to overwrite them. Encrypted files use random salts. The benchmark requires the SHA-256 digest of the measurement sample.

```sh
set -eu
mkdir -p .local/seven
docker run --rm -i -v "$PWD/.local/seven:/out" python:3.12-slim sh -ec \
  'apt-get update -qq >/dev/null && apt-get install --no-install-recommends -y 7zip=25.01+dfsg-1~deb13u2 >/dev/null && python - /out' \
  <docs/validation/fixtures/make_7z.py
bench=docs/validation/fixtures/bench_7z.py
for reader in libarchive py7zr; do
  uv run --locked --script "$bench" .local/seven/bench.7z "$reader"
done
```

## Measurement

On this arm64 Mac, the 3,383,994-byte solid LZMA2 archive contains 100 hexadecimal texts of 64,000 bytes each under Équipe. Each reader runs in a subprocess 20 times. Both recover all 2,000 expected names and contents. Timing includes startup, reading, anonymous output and process wait. Path and SHA-256 comparisons, network upload, PostgreSQL and indexing are excluded. The p95 is the 19th sorted time. Other running tests can affect timings. CPU sums user and system time over 20 runs and memory is the peak resident size of the child processes.

| Reader | Median (ms) | p95 (ms) | MiB/s | CPU (s) | Peak (KiB) |
| --- | ---: | ---: | ---: | ---: | ---: |
| libarchive 3.7.4 | 228.4 | 235.9 | 28.5 | 3.58 | 21,136 |
| py7zr 1.1.4 | 296.9 | 312.7 | 18.8 | 5.12 | 45,200 |

## Decision and limits

[libarchive](https://www.libarchive.org/) under the BSD license is already installed with the OCR stack. The isolated reader opens only a [server-provided descriptor](https://manpages.debian.org/trixie/libarchive-dev/archive_read_open.3.en.html) and enables only the 7-Zip format. The Dockerfile specifies the Debian version. The [py7zr](https://pypi.org/project/py7zr/1.1.4/) comparison under LGPL-2.1-or-later keeps entries in memory and needs additional dependencies. It stays outside the service. The full Linux arm64 test image measures 268,513,435 bytes with the initial changes versus 268,198,174 for the TAR revision. Code and web content changes also contribute to this difference.

In `tests/test_seven_zip.py`, check name and entry encryption, links, collisions, parent paths, absolute paths, volume end, ratio and checksums. The index must fit within 8 MiB. An isolated file CRC failure leaves its independent neighbor usable. Structural damage or an unrecoverable block can require a new volume. Nested files are never written to their own paths. The `web/tests/archives.spec.ts` flow imports support.7z, skips another file with the same name and opens the correct team’s text. Also check direct access following revocation.
