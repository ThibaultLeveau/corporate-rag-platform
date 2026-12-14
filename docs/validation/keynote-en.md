# Verify a Keynote presentation

## Reproducible case

1. Run `make check`. The 45,433-byte fixture `tests/data/atlas.key` contains two slides and one synthetic note. The first slide is skipped. The second contains a title and nine cells. Verify ten passages and the absence of “MASKED”, the 809 € note and the master title. The file is based on an [empty table](https://github.com/psobot/keynote-parser/blob/56a4d3b0d38c999f4273d084acd45415665e2030/tests/data/table.key) from [keynote-parser](https://pypi.org/project/keynote-parser/) 1.14.5.0, [MIT license](fixtures/keynote-license.txt). To rebuild the fixture in a test workspace, use the commands below. The script checks the digest before reading, removes thumbnails and adds the prices, skipped slide and note. Neither production nor CI requires the fixture tools.

```sh
curl -fsS --max-time 30 -o table.key https://raw.githubusercontent.com/psobot/keynote-parser/56a4d3b0d38c999f4273d084acd45415665e2030/tests/data/table.key
uv run --locked --script docs/validation/fixtures/make_keynote.py table.key
```

2. In `tests/test_presentations.py`, ask for the 2026 Pro France price in both languages. Before this change KEY files were rejected and no answer could cite the source. Cell B2 on slide 2, block 2 now ranks first in lexical and hybrid retrieval. Recall@5 is 2/2 for each mode. The shared corpus stays at 5/6 and 6/6. Row A2:C2 must pair 149 € HT with 12 months. Check denials after revocation and from an unrelated organization, including original download routes under preview only.
3. In `tests/test_keynote.py`, verify rejection of cycles and references into notes, other components or the master slide. Slides retain physical order. [Presenter notes](https://support.apple.com/guide/keynote/add-and-view-presenter-notes-tand1a4ee7c/mac) remain in the original. If they are confidential, enable **Preview only** or remove them before uploading. Images, charts and legacy documents without IWA are unsupported as evidence.

## Comparison

Apple M5 Pro Mac, Linux arm64 containers, one CPU and 256 MiB per container. After one warm-up read, perform 50 reads of the same file including verification. The p95 is the 48th sorted duration. Peak memory is measured for the container’s control group. CPU includes converter subprocesses.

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

| Reader | Median / p95 in ms | CPU in ms | Peak in bytes | Result |
| --- | ---: | ---: | ---: | --- |
| Application | 11.21 / 13.21 | 559.2 | 26,411,008 | 10 passages, B2 reference, no private markers |
| key2text 0.1.12 | 11.69 / 13.86 | 587.3 | 14,544,896 | Correct price, skipped slide and private note included, coordinates lost |

[libetonyek](https://github.com/LibreOffice/libetonyek) under MPL 2.0 confirms the negative controls exist in the file. Its plain text output cannot establish which evidence to publish. The service reuses the iWork reader without a new package. The first isolated worker image grew from 241,410,144 to 241,418,381 bytes before updating guides. Results for one small file do not predict production throughput or the cost of a large deck. Two independent readers decoded the fixture. Opening it in Apple’s application remains unverified.
