# D1. Edit + delete in one save corrupts events

## Summary

When one save both edits an event and deletes another, the starter applies the edits to stored
rows **by position in the list**, not by `record_id`. Depending on which rows are involved, the edit
is lost or a different, untouched event is overwritten. The API returns 200 and the page says "Saved."

## Requirement

- `catalog.json` `fields.events.description`: "Each row has a stable record_id."
- `openapi.yaml` `CasePatch`: "`events` lists new and changed rows; rows not listed stay as they are.
  `deleted_record_ids` removes rows."
- Brief: "Identify events by their stored IDs where available."

## Expected and observed

Case with events A, B, C (record IDs in that order).

| Save | Expected | Observed on starter |
|---|---|---|
| edit B, delete C | A unchanged, B edited, C gone | **A overwritten with B's new values**, B unchanged, C gone |
| edit C, delete A | B unchanged, C edited, A gone | C **unchanged (edit lost)**, A gone |

Each regression test stops at its first failed assertion, so `before.txt` shows "A overwritten" and
"C edit lost". The "B unchanged" part was observed in a manual API probe on the starter. The response
listed the events as `[(A-id, 'B edited', True), (B-id, 'B', False)]`.
| Page: delete row 1, edit row 2, Save | row 2 edited | "Saved." shown, row 2 **unchanged** after reload and in the API |
| edit A, delete C (nearby, already correct) | A edited, B unchanged | correct (positions happen to line up) |

## Impact

Silent corruption of adverse-event data in the reviewer's normal workflow. A reviewer who removes a
duplicate event and corrects another in the same save either loses the correction or rewrites an
event they never touched. The page reports success, and the reviewer has no reason to look again.

## Cause and fix

`app/minicase/cases.py` `_save_events`: with deletions present it ran
`for row, ev in zip(existing, updates): _update_event(conn, row["record_id"], ev)`.
The fix updates each listed event by its own `record_id` in every case. Patch: [`reports/defect/d1-fix.patch`](../reports/defect/d1-fix.patch).

## Evidence

| | Commit | app/ and web/ | tests/ | Result |
|---|---|---|---|---|
| Before | `23369cabbd2cadb44c34d67d26ea50b209692d01` | identical to `baseline` | regression tests added | 3 failed, 2 passed, exit 1 |
| After | `3afd8fcb1f2d3a44126bd716aaa80c2cf01cc45b` | fix only (`cases.py`) | identical to before | 5 passed, exit 0 |

Full output: [`reports/defect/before.txt`](../reports/defect/before.txt), [`reports/defect/after.txt`](../reports/defect/after.txt).

Command (after setup in the README):

```sh
python -m pytest tests/api/test_d1_event_edit_with_delete.py tests/browser/test_d1_edit_with_delete.py -v -p no:cacheprovider
```

Reproduce both versions:

```sh
git checkout 23369ca && python -m pytest tests/api/test_d1_event_edit_with_delete.py tests/browser/test_d1_edit_with_delete.py   # fails
git checkout 3afd8fc && python -m pytest tests/api/test_d1_event_edit_with_delete.py tests/browser/test_d1_edit_with_delete.py   # passes
git checkout main
```

Failing assertions on the starter (from `before.txt`):

```
test_D1_edit_middle_event_and_delete_last_keeps_untouched_sibling
E   AssertionError: untouched sibling event was overwritten
E     {'term': 'Nausea edited 02f49ab7'} != {'term': 'Headache 5ed34166'}
test_D1_edit_last_event_and_delete_first_applies_the_edit
E   AssertionError: edit was lost
E     {'term': 'Rash 0567bf2f'} != {'term': 'Rash edited 801f5786'}
test_BW5_D1_edit_one_event_and_delete_another_in_one_save[chromium]
E   AssertionError: page said Saved. but the edit is not stored
```

## What the fix preserves

These pass both before and after the fix:
- `test_D1_nearby_edit_first_event_and_delete_last_already_correct`
- `test_D1_nearby_delete_with_new_event_and_unknown_id_rejected`: add + delete in one save, and an
  unknown `record_id` is rejected with 422 and changes nothing.
- The rest of the suite: edits without deletions (`test_saved_event_edit_is_stored_by_record_id`),
  deletion alone (`BW4`), adding an event (`BW3`).

Also checked: with the fix reverted (`git apply -R reports/defect/d1-fix.patch`), the one command
`python scripts/run_checks.py` exits 1 with exactly these 3 failures.
