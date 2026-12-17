# Risk map

Observed results are for the submitted commit, run with `python scripts/run_checks.py`.
"Strict xfail" means the assertion exists and runs, and fails on this build because of a linked
open defect. If the defect is fixed, the test XPASSes and the build fails until the marker is removed.

| # | Risk | Requirement | Test ID(s) | Level | Observed result |
|---|---|---|---|---|---|
| R1 | A save changes the wrong event or loses an edit (sibling corrupted) | catalog "stable record_id"; openapi CasePatch "rows not listed stay as they are" | `tests/api/test_d1_event_edit_with_delete.py::test_D1_edit_middle_event_and_delete_last_keeps_untouched_sibling`, `::test_D1_edit_last_event_and_delete_first_applies_the_edit`, `::test_D1_nearby_edit_first_event_and_delete_last_already_correct`, `::test_D1_nearby_delete_with_new_event_and_unknown_id_rejected`, `tests/browser/test_d1_edit_with_delete.py::test_BW5_D1_edit_one_event_and_delete_another_in_one_save`, `tests/browser/test_review_workflow.py::test_BW3_add_event_survives_reload_and_sibling_is_untouched`, `::test_BW4_delete_event_survives_reload_and_sibling_is_untouched` | API + SQLite, browser E2E | **Pass** after fix `3afd8fc`. Failed on starter (`23369ca`, [D1](DEFECT-D1.md)) |
| R2 | The page says "Saved." but the change is not persisted | Brief: "A green Saved message alone cannot establish persistence"; openapi CasePatch | `tests/browser/test_review_workflow.py::test_BW2_edit_scalar_field_survives_reload_and_api_read`, `::test_BW3_add_event_survives_reload_and_sibling_is_untouched`, `::test_BW4_delete_event_survives_reload_and_sibling_is_untouched` (reload + reopen + API read), `tests/api/test_storage.py::test_saved_scalar_change_is_stored_and_matches_fresh_api_read`, `::test_saved_event_edit_is_stored_by_record_id`, `::test_age_and_new_event_saved_together_are_both_stored` | Browser E2E, API + SQLite | **Partly**: single-field and single-event saves pass; age + event in one save **fails** (strict xfail, [D3](FINDINGS.md#d3)) |
| R3 | A read-only user changes safety data | README Reader "Read only"; openapi PATCH "reviewer only", 403 | `tests/api/test_roles.py::test_reader_cannot_edit_a_case_and_data_is_unchanged`, `::test_reader_cannot_extract_create_or_seed`, `::test_requests_without_a_valid_bearer_token_are_401` | API | **Fails** for PATCH (strict xfail, [D2](FINDINGS.md#d2)). Reader denied for extract, create and seed (pass) |
| R4 | Out-of-rule values are stored | Brief: invalid supplied value -> 422, no case; catalog rules | `tests/api/test_rules.py::test_create_with_invalid_supplied_value_returns_422_and_creates_no_case` (3), boundary tests (`term 255/256`, `age 0/119/-1/121/120`, `receipt today/tomorrow`, `onset -10y`), `::test_rejected_edit_preserves_previously_saved_data` | API | **Fails** on create (strict xfail, [D5](FINDINGS.md#d5)) and at age 120 ([D4](FINDINGS.md#d4)). PATCH rules and the rejected-edit check pass |

**Count:** 4 of 4 risks have an automated assertion. 1 of 4 passes fully (R1). R2, R3 and R4 each
have passing assertions plus one strict-xfail assertion that fails on this build, linked to D3, D2
and D5. Extraction quality is a further risk. It is measured, not asserted exactly: see [EVAL.md](EVAL.md).

## Most consequential remaining gap

**Undetermined seriousness is turned into "not serious" by the page ([D8](FINDINGS.md#d8)).**
No test covers it.

Plausible failure a passing suite misses: the extractor returns `serious: null` (Low) for doc-03
"Shortness of breath; patient was hospitalised". The case is created and the reviewer opens it. The
Serious checkbox renders unchecked, the same as "No". The reviewer fixes a typo in the term and
saves. The page sends `serious: false`, the API accepts it, and the stored event becomes not serious
with confidence "Reviewed". A hospitalisation is now recorded as a non-serious event that looks
reviewed. Every current test passes, because the API tests always send explicit booleans and the
browser tests seed `true`/`false`. This was reproduced with a probe: stored `serious` went from
`null` to `false`, with `confidence.serious = "Reviewed"`.

Why it is the most consequential: seriousness drives expedited regulatory reporting. A false
"not serious" that looks reviewed is worse than a visible missing value, because nobody is prompted to check it again.

**Check to add first** (browser E2E). Create a case through `POST /cases` with one event whose
`serious` is `{"value": null, "confidence": "Low"}`. Open it in the page, change only the Reported
Term, and select Save. Then assert:

```python
stored = events_by_id(api.get_case(case_id))[record_id]
assert stored["term"] == new_term
assert stored["serious"] is not False, "undetermined seriousness was saved as 'not serious'"
```

The assertion allows two correct designs: the page keeps the value null (and the API asks the reviewer
to complete it), or the save is blocked until the reviewer makes an explicit choice. It only rejects
the silent `null -> false`. On this build it would fail, so it would go in as a strict xfail linked to D8.

## Not measured

Backend statement and branch coverage was not measured. It carries no points, and the time went to the scored areas.
