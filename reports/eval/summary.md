# Extraction eval: all runs

Runs: 3. Reports per run: 10. Endpoint: real POST /extract, supplied extractor.

| Field | run-1 | run-2 | run-3 | Min | Max |
|---|---:|---:|---:|---:|---:|
| receipt_date | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 1.0000 |
| reporter_type | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 1.0000 |
| patient_age | 0.8889 | 0.8889 | 0.8889 | 0.8889 | 0.8889 |
| events.term | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 1.0000 |
| events.serious | 0.8947 | 0.9474 | 1.0000 | 0.8947 | 1.0000 |
| events.onset_date | 0.8947 | 0.8947 | 0.8947 | 0.8947 | 0.8947 |
| **pooled** | 0.9419 | 0.9535 | 0.9651 | 0.9419 | 0.9651 |

Pooled counts per run (correct / wrong / missing / extra / both absent):

- run-1: 81 / 3 / 2 / 0 / 1
- run-2: 82 / 3 / 1 / 0 / 1
- run-3: 83 / 3 / 0 / 0 / 1

## Stable CI gate

- every run: each non-correct value is one of the 5 known deviations (3 deterministic errors, 2 random `serious` misses; see docs/EVAL.md)
- every run: pooled correct >= 81
- every run: wrong + extra <= 3
- every run: High-confidence wrong/extra values <= 3
- result: PASS

Per-run detail: `run-N/summary.md`, scored values `run-N/per-report.json`, raw extractor output `run-N/raw/doc-NN.json`.
