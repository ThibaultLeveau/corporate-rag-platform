# Check visible PDF form values

## Reproducible case

The [reference generator](columns-en.md) produces `tests/data/fields.pdf`, a 53,097-byte PDF 1.7. Two builds give the same SHA-256 `8d3fe7cfdb047a8d75d73bebdc4c06560651fc145dcdb0a987974d7c21c5750c`. ReportLab creates the controls. pypdf writes the page labels. Both pages were inspected with pdftoppm. Compare the three values on S-01 (45 minutes, Standard, unchecked) and S-02 (15 minutes, Pro, checked). Each page also contains a hidden field, a tooltip and an unselected option with the EXCLUDED marker.

```sh
uv run --locked --script docs/validation/fixtures/make_columns.py
for sample in fields tables columns
do
  PYTHONPATH=. .venv/bin/python docs/validation/fixtures/bench_columns.py "tests/data/$sample.pdf"
done
```

Run `make check`. In `tests/test_pdf_fields.py`, ask “Quel délai pour le support P1 France ?” and “France P1 support delay?” Check physical page 2, label S-02 and the region containing “Délai P1 France / P1 delay”. Previously, only printed captions appeared. Recall@5 requiring both the value and correct page increases from 0/2 to 2/2 in lexical and hybrid search. The target ranks first. The shared corpus stays at 5/6 and 6/6. Verify the citation in `web/tests/pdf-columns.spec.ts`, attachments, denial after revocation and unavailable PNG in preview-only mode.

## Measured cost

Apple M5 Pro Mac, 64 GiB and Python 3.12.16. One warm-up followed by 50 reads of the second page per process with the file in memory and OCR off. For the baseline, replace the dot in PYTHONPATH with a checkout of #167. Reading throughput excludes storage, generation and startup. Process RSS includes libraries. No new service dependencies.

| Second page | Median / p95 in ms | Pages/s | Total CPU in ms | Peak RSS in bytes |
| --- | --- | --- | --- | --- |
| Form before | 4.87 / 5.14 | 205.0 | 244.1 | 75,710,464 |
| Form after | 8.95 / 10.63 | 108.2 | 461.4 | 80,347,136 |
| Tables before | 9.47 / 10.38 | 105.1 | 476.7 | 84,164,608 |
| Tables after | 9.30 / 9.68 | 106.6 | 470.8 | 82,116,608 |
| Columns before | 6.76 / 7.85 | 144.9 | 342.2 | 72,859,648 |
| Columns after | 6.40 / 6.77 | 155.4 | 321.9 | 72,548,352 |

Rendering the three controls independently adds work on the form. Both other files retain the same references. These three files do not measure capacity for long forms or scans.

## Denials

Compare [form structure](https://pypdf.readthedocs.io/en/latest/user/forms.html) and [appearance rules](https://pdf-issues.pdfa.org/32000-2-2020/clause12.html). Passive reading accepts text, single choices and simple checkboxes or radio buttons with saved appearances. It excludes actions, protected fields, values without reliable appearances, mismatched states, overlaps and widgets ambiguously shared between pages. When a value is excluded the printed caption can remain readable. Do not infer a negative answer. When in doubt, verify the authorized original and provide a readable copy without interactive controls. The service never flattens or signs originals.
