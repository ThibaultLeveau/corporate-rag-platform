# Verify two Draw.io pages

## Synthetic references

The [Draw.io format](https://www.drawio.com/docs/reference/file-format/) maps each tab to a page and permits ID reuse. The generator produces two files with the same content. Generate twice, compare SHA-256 digests and run the checks after `make install`.

| File | Bytes | SHA-256 |
| --- | ---: | --- |
| `support.drawio` | 4,208 | `6bdce58f8031181efa1097c2a16e8ceda8f7ca8599d5b51ff3b58cff5d5b6271` |
| `compact.drawio` | 1,999 | `7e0e4f3c685395eb0ef1105831ee70cb831db2a1e22d228b3ea4a6db9d178b77` |

The optional comparison verifies fixture and library digests before reading. It uses mxGraph 4.2.2 (Apache 2.0, discontinued npm package) only for this isolated reference. No customer files or added application dependencies. Schema XSD 1.0 validates the XML variant. The comparison inflates the other variant in Node, checks the attributes of both trees and draws each page in offline Chromium. Inspect `.local/checks/reference1.png` and `reference2.png`.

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

## Fidelity and cost

Both pages measure 900 × 296 pixels. Cell `response` occupies a rectangle starting at (398, 110), width 464, height 110. The independent check finds both times and skips the invisible layer and shape. The covered text is still present in the drawing model, making a model-only reading insufficient. [Visual label checks](svg-en.md) keep the 8 expected labels, including both P1 edges, and exclude all five decoys per page. The preview normalizes HTML font and weight.

Measurements on an M5 Pro Mac, 64 GiB. One run of the independent comparison using `/usr/bin/time -l` on macOS takes 0.30 s, 0.28 s user and 0.09 s system, reported peak resident size 125,878,272 bytes. The comparison only checks the drawing. Service measurements cover 20 complete reads per file in a Linux arm64 subprocess with one CPU and 768 MiB including pixel verification. The workloads differ. No new worker library, local uncompressed image from 258,586,898 to 258,613,645 bytes.

| Source | Median | p95 | Cumulative CPU | Peak |
| --- | --- | --- | --- | --- |
| XML | 624.48 ms | 786.70 ms | 8,739.91 ms | 142,820 KiB |
| Compressed | 608.65 ms | 635.16 ms | 8,499.60 ms | 143,092 KiB |

## Evidence and denials

Run `make check`. For both questions in `tests/test_svg.py`, the source was absent from the first five results (HTTP 422 on upload). It now ranks first in lexical and hybrid search in both languages. Verify page 2, passage 8, the France label and 15 minutes. Page 1 gives 45 minutes. The shared corpus stays at 5/6 and 6/6. Check refusal after revocation and attachments with and without originals. Renaming the compressed file as XML used to yield four encoded passages. Verify rejection and withdrawal of earlier readings in `tests/test_drawio.py` and `tests/test_svg_history.py`.
