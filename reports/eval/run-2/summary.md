# Extraction eval run-2

| Field | Correct | Wrong | Missing | Extra | Both absent | Score |
|---|---:|---:|---:|---:|---:|---:|
| receipt_date | 10 | 0 | 0 | 0 | 0 | 1.0000 |
| reporter_type | 10 | 0 | 0 | 0 | 0 | 1.0000 |
| patient_age | 8 | 1 | 0 | 0 | 1 | 0.8889 |
| events.term | 19 | 0 | 0 | 0 | 0 | 1.0000 |
| events.serious | 18 | 0 | 1 | 0 | 0 | 0.9474 |
| events.onset_date | 17 | 2 | 0 | 0 | 0 | 0.8947 |
| **pooled** | 82 | 3 | 1 | 0 | 1 | 0.9535 |

## Wrong or extra non-null predictions marked High

| Report | Field | Value | Expected | Actual |
|---|---|---|---|---|
| doc-05.txt | events.onset_date | label[0] <-> output[1] 'Hepatic enzyme increased' | `"2026-02-03"` | `"2026-03-02"` |
| doc-08.txt | events.onset_date | label[0] <-> output[1] 'Muscle pain' | `"2026-06-05"` | `"2026-05-06"` |
| doc-09.txt | patient_age | patient_age | `0` | `8` |
