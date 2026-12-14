# Reading TAR and Gzip

## Method

From the repository root on an isolated machine, compare both readers on the same synthetic input. The script creates 100 text files of 64,000 bytes each under Équipe in PAX format. TAR.GZ and TGZ use identical bytes. Standalone GZ combines the 6,400,000 bytes in one text file. The reference reader uses tarfile or gzip exclusively on this trusted input. The isolated reader also enforces bounds, paths, stream endings and entry types. Each call transfers data through an anonymous temporary file. All names and SHA-256 values are checked outside the timer.

```sh
set -eu
image=corporate-rag-archive-bench:local
docker build --tag "$image" .
for kind in tar tar.gz tgz gz; do
  for reader in baseline binary; do
    docker run --rm -i --network none --memory 384m "$image" python - "$kind" "$reader" <docs/validation/fixtures/bench_tar.py
  done
done
```

## Measurements

On a Mac running a Linux arm64 container with a 384 MiB limit and no network, each row covers 20 subprocesses. Wall times measured by the parent include startup, reading, writing and waiting for process completion with a timeout. The p95 is the 19th sorted time. Throughput uses every run. Child peak resident memory can include memory inherited from the benchmark. Other isolated tests ran concurrently on the Mac. Figures exclude network, database and indexing.

| Format | Reader | Input bytes | Median (ms) | p95 (ms) | MiB/s | Peak (KiB) |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| TAR | Standard | 6563840 | 49.0 | 66.1 | 124.5 | 34964 |
| TAR | Isolated | 6563840 | 115.9 | 118.3 | 53.6 | 35016 |
| TAR.GZ | Standard | 3668746 | 65.9 | 114.7 | 86.2 | 41832 |
| TAR.GZ | Isolated | 3668746 | 116.1 | 119.2 | 51.4 | 41708 |
| TGZ | Standard | 3668746 | 65.6 | 67.7 | 92.9 | 41932 |
| TGZ | Isolated | 3668746 | 115.6 | 120.9 | 51.4 | 41928 |
| GZ | Standard | 3644945 | 65.7 | 69.8 | 92.2 | 39888 |
| GZ | Isolated | 3644945 | 115.8 | 117.2 | 52.7 | 39896 |

## Decision

Both readers return 6,020 of 6,020 entries each. Isolation and checks add measurable overhead. The unbounded reference reader is confined to the benchmark. The service uses tarfile and zlib already supplied with Python 3.12. No new library or system layer. Standalone GZ derives its name from the upload name without .gz. The server rejects links, sparse files, truncation, concatenated streams and ambiguous paths. Document signature failures are isolated. A container or Gzip CRC failure invalidates the entire stream. Plain TAR provides no checksum for file contents. Verify the transfer digest and inspect per-entry diagnostics.

The tests in `tests/test_tar_gzip.py` exercise denials, resumption, content before and after publication, download and revocation. `web/tests/archives.spec.ts` checks the drop and source in French and English at both screen sizes.
