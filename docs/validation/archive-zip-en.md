# Resume and check a ZIP

## Sample and method

From the repository root, build the test image on an isolated machine and run the two readers separately. The script creates a deterministic 3,707,208-byte local ZIP. Its 100 text files of 64,000 bytes represent 6,400,000 bytes in the Équipe directory. In each of 20 repetitions per reader, the script starts the service subprocess, then checks all 100 names and SHA-256 digests. Timing includes startup and temporary writes. It excludes creation and comparison, network, database and indexing.

```sh
set -eu
image=corporate-rag-archive-bench:local
docker build --tag "$image" .
for reader in legacy binary; do
  docker run --rm -i --network none --memory 384m "$image" python - "$reader" <docs/validation/fixtures/bench_archives.py
done
```

## Measurements

Linux arm64 container on the Mac with a 384 MiB memory limit and no network. The p95 is the 19th sorted value. Memory is the maximum child process resident set in KiB. Concurrent isolated checks can affect timing.

| Reader | Median | p95 | Files/s | Memory |
| --- | ---: | ---: | ---: | ---: |
| Legacy ZIP | 114.5 ms | 116.5 ms | 1,045.4 | 27,400 |
| Binary ZIP | 116.2 ms | 119.1 ms | 843.4 | 27,396 |

Each reader returns 2,000 of 2,000 names and contents. Throughput uses all timings. The binary reader keeps integrity checks and supports transfer resumption. It does not accelerate this sample. The overall cost also depends on private storage, quotas and processing for each format.

## Functional verification

Run `make check`. Before this change the binary archive manifest returned 405. In `tests/test_zip_binary.py`, resume out-of-order parts across two sessions, check simultaneous expansions and return to Équipe/Délai.txt for RELAY17. Neither generation nor embeddings run before confirmation. Verify denial after revocation and cleanup on write failure. A valid PNG larger than 8 MiB remains available despite a first entry with bad CRC. Hidden files stay excluded. A nested ZIP never becomes a batch. Browser scenarios also cover a transient failure after verification, duplicates, versions and DITA reference navigation. All samples are synthetic.
