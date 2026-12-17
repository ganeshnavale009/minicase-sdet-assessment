# Extraction eval

The supplied `app/minicase/extractor.py` is evaluated as a fixed baseline through the real
`POST /extract` endpoint. Inputs (`documents/`), predictions and confidences are kept as returned.
Labels are `expected/`.

- Code: `scripts/run_eval.py` (runner and gate), `testkit/scoring.py` (scoring).
- Scorer tests on synthetic fixtures: `tests/eval/test_scoring.py`, `tests/eval/test_eval_gate.py`.
- Command: `python scripts/run_eval.py --out reports/eval` (starts its own isolated service), or as
  part of `python scripts/run_checks.py`.

## Saved evidence

| File | Content |
|---|---|
| [reports/eval/summary.md](../reports/eval/summary.md) | All three runs side by side, range, gate result |
| [reports/eval/run-1/summary.md](../reports/eval/run-1/summary.md) | Run 1: counts per field, pooled, High-confidence errors |
| [reports/eval/run-2/summary.md](../reports/eval/run-2/summary.md) | Run 2 |
| [reports/eval/run-3/summary.md](../reports/eval/run-3/summary.md) | Run 3 |
| `reports/eval/run-N/per-report.json` | Every scored value: report, field, pairing, expected, actual, confidence, outcome |
| `reports/eval/run-N/raw/doc-NN.json` | The unmodified `/extract` response |
| [reports/eval/stability-30-runs.md](../reports/eval/stability-30-runs.md) | 30 extra runs used to check the CI bound |

CI produces a fresh set for every build in the `minicase-evidence-N` artifact (`reports/run/eval/`).

## Matching and counting rules

- **Typed comparison.** Values must match in type and value: `false`, `0` and missing are never equal
  (Python's `0 == False` is avoided). Dates are compared as ISO strings. Reporter type is compared by
  codelist ID (`value`), not label. Term text is compared exactly, punctuation included.
- **Outcomes.** correct (both present, equal), wrong (both present, different), missing (label only),
  extra (output only), both absent (both null; counted in its own column, not in the score).
- **Score** = correct / (correct + wrong + missing + extra), per field and pooled; N/A when the
  denominator is 0.
- **Event pairing.** One-to-one by normalized term, irrespective of order. Normalization: Unicode NFC,
  trim, collapse whitespace, casefold. Punctuation is kept, so "Rash (maculopapular) on arms & legs"
  does not match "Rash maculopapular on arms and legs".
- **Duplicates.** When several events share a normalized term, pairs are chosen greedily by how many
  of `serious` / `onset_date` agree, ties broken by original position. Leftovers are unmatched.
  The supplied labels contain no duplicate terms; the rule is unit-tested on a synthetic case.
- **Unmatched events.** Scored against an all-null partner. Each non-null value of an unmatched label
  event is missing (term, serious, onset_date), each non-null value of an unmatched output event is
  extra, and null values on either side count as both absent.
- **High-confidence list.** Every wrong or extra non-null prediction whose confidence is "High".

## Results (3 runs, 10 reports each, 86 scored values per run)

| Field | run-1 | run-2 | run-3 | Range |
|---|---:|---:|---:|---|
| receipt_date | 1.0000 | 1.0000 | 1.0000 | 1.0000 |
| reporter_type | 1.0000 | 1.0000 | 1.0000 | 1.0000 |
| patient_age | 0.8889 | 0.8889 | 0.8889 | 0.8889 (1 both-absent pair excluded: doc-04) |
| events.term | 1.0000 | 1.0000 | 1.0000 | 1.0000 |
| events.serious | 0.8947 | 0.9474 | 1.0000 | 0.8947 – 1.0000 |
| events.onset_date | 0.8947 | 0.8947 | 0.8947 | 0.8947 |
| **pooled** | **0.9419** | **0.9535** | **0.9651** | **0.9419 – 0.9651** |

Pooled correct / wrong / missing / extra / both absent: run-1 81/3/2/0/1, run-2 82/3/1/0/1, run-3 83/3/0/0/1.
Numbers are copied from `reports/eval/summary.md`. CI runs will show their own values within the same bound.

### Wrong or extra non-null predictions marked High (identical in all three runs)

| Report | Field | Event | Expected | Actual |
|---|---|---|---|---|
| doc-05.txt | events.onset_date | Hepatic enzyme increased | `2026-02-03` | `2026-03-02` |
| doc-08.txt | events.onset_date | Muscle pain | `2026-06-05` | `2026-05-06` |
| doc-09.txt | patient_age | – | `0` | `8` |

Cause: `03/02/2026` and `05/06/2026` parse as month/day first and get High (E1). "8 months" is read as
8 years (E2). The variable values are `serious` for doc-03 "Shortness of breath" and doc-07 "Fall with
hip fracture": `true` (correct) or `null` (missing, Low confidence) at random (E3).

## What varies, and the CI gate

Across a separate 30-run check, only two values ever changed outcome: the two random `serious`
values above, each correct or missing. Pooled correct over those 30 runs was 81 (7 runs), 82 (16)
and 83 (7). wrong + extra was 3 in every run. That matches the code: `random.choice([True, None])`
and `random.shuffle` are the only random parts.

Exact assertions on the whole extractor output would be flaky (order, the two random values). The CI gate therefore uses:

1. **Deterministic scorer and gate tests** (`tests/eval/`). These cover pairing, duplicates, typed
   comparison, N/A, pooled totals, the High list, the gate rules, and exit code 2 when the evaluator breaks.
2. **An exact allowlist on every one of the 3 live runs.** Every value that is not correct (and not
   both-absent) must be one of 5 known deviations: the 3 deterministic High errors below, or a
   *missing* `serious` for doc-03 "Shortness of breath" or doc-07 "Fall with hip fracture". Any
   other wrong, missing or extra value fails the gate, whatever the totals.
   `test_gate_fails_when_a_correct_value_turns_missing_even_with_good_totals` covers the case where
   the totals alone would hide a regression.
3. **Count bounds derived from the known randomness**, as a second check that is easy to read:
   pooled correct >= 81 of 86 (score >= 0.9419, the worst case when both random values are missing),
   wrong + extra <= 3, and High-confidence wrong or extra values <= 3.

   The allowlist cannot fail because of the supplied extractor's randomness: the only random values
   are listed, and only with the outcome they can actually take. A change that makes any other value
   worse fails every time.

## Proposed release threshold and trade-off

Proposal: **release only when no High-confidence value is wrong or extra (0 allowed), and the pooled
score is at least 0.94 in every one of 3 runs.**

- The supplied extractor fails this (3 High-confidence errors). That is intended. A High badge tells
  the reviewer they can skip checking, so a confident wrong date or an infant recorded as 8 years old
  is the failure that matters for safety review, more than a Low or missing value the reviewer is
  prompted to fill in.
- Trade-off: a zero-tolerance High rule blocks releases that are better on average (higher pooled
  score) but introduce one confident error. It needs a labelled set larger than 10 reports before it
  is a fair signal: with 86 values per run, one value moves the pooled score by about 1.2 points.
  Pooled score alone would let confident errors through while it stays high. That is why the two
  are combined, and why the CI gate (regression bound) is kept separate from the release threshold (product bar).
