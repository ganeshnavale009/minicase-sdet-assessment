# Findings

Every finding below was reproduced against the running service, not only read in code.
"Starter" means tag `baseline` (commit `c3a9190`). Status is for the submitted commit.

| ID | Finding | Impact | Status | Evidence |
|---|---|---|---|---|
| [D1](#d1) | Edit + delete in one save applies edits by list position | Untouched sibling event overwritten or edit lost, page says "Saved." | **Fixed** (`3afd8fc`) | `tests/api/test_d1_event_edit_with_delete.py`, `tests/browser/test_d1_edit_with_delete.py` |
| [D2](#d2) | Reader role can save case changes | Read-only users can change safety data | Open, strict xfail | `tests/api/test_roles.py::test_reader_cannot_edit_a_case_and_data_is_unchanged` |
| [D3](#d3) | `patient_age` is dropped when the same save changes events | Silent data loss; age confidence marked "Reviewed" anyway | Open, strict xfail | `tests/api/test_storage.py::test_age_and_new_event_saved_together_are_both_stored` |
| [D4](#d4) | `patient_age = 120` is rejected | Valid upper boundary blocked | Open, strict xfail | `tests/api/test_rules.py::test_patient_age_120_upper_boundary_is_accepted` |
| [D5](#d5) | `POST /cases` stores invalid supplied values (201) | Out-of-rule data enters cases at creation | Open, strict xfail | `tests/api/test_rules.py::test_create_with_invalid_supplied_value_returns_422_and_creates_no_case` |
| [D6](#d6) | A coded reporter value whose label is not in the codelist is stored as null | Supplied value silently lost instead of 422 | Open, not automated | Probe output below |
| [D7](#d7) | Malformed extraction field returns 500 `text/plain` | Contract break (only 201/401/403/422 allowed) | Open, strict xfail | `tests/api/test_contract.py::test_create_case_with_malformed_extraction_field_is_a_contract_error` |
| [D8](#d8) | Page shows `serious = null` as an unchecked box; editing the row saves `false` | Undetermined seriousness becomes "not serious", marked Reviewed | Open, not automated (main gap) | [RISK_MAP.md](RISK_MAP.md#most-consequential-remaining-gap) |
| [D9](#d9) | Term input allows 500 characters; catalog max is 255 | Low: server rejects with 422 | Open, not automated | `web/app.js` `maxlength="500"` |
| [D10](#d10) | "Create case" has no error handling | Failed create (403/422) shows no message | Open, not automated | Probe output below |
| [D11](#d11) | Case IDs come from `COUNT(*) + 1` | Concurrent creates could collide (500); suite runs serially | Open, not automated | `app/minicase/cases.py` `_next_case_id` |
| [E1](#e1) | Extractor reads `dd/mm/yyyy` as `mm/dd` with **High** confidence when both parts are <= 12 | Wrong onset dates look trustworthy (doc-05, doc-08) | Reported (extractor is a fixed baseline) | [EVAL.md](EVAL.md) |
| [E2](#e2) | Extractor reads "8 months" as age 8 with **High** confidence | Infant recorded as 8 years old (doc-09) | Reported | [EVAL.md](EVAL.md) |
| [E3](#e3) | Seriousness for "hospitalised"/"admitted" events is random (`true` or `null`, Low) | Run-to-run variance; reviewer must complete it | Reported | [EVAL.md](EVAL.md) |
| [E4](#e4) | Event order is shuffled every run | None for scoring (pairing by term); UI order differs per create | Reported | `extractor.py` `random.shuffle` |

---

<a id="d1"></a>
## D1. Edit + delete in one save corrupts events (fixed)

See [DEFECT-D1.md](DEFECT-D1.md) for expected and observed behaviour, impact, requirement, commands,
commit IDs and before/after output.

<a id="d2"></a>
## D2. Reader can save case changes

- **Expected:** `PATCH /cases/{id}` with the Reader token returns 403 and changes nothing.
  `openapi.yaml`: "Saves changes to a case (reviewer only)" with a 403 response; README: Reader is "Read only".
- **Observed:** 200 and the change is stored (`patient_age` 40 -> 99, confidence "Reviewed").
- **Cause:** `main.py` `patch_case` depends on `current_role` instead of `require_reviewer`.
- **Impact:** any read-only user can change safety data; the page does not block it either.

<a id="d3"></a>
## D3. Age change dropped when events change in the same save

- **Expected:** `PATCH {"patient_age": 77, "events": [<new event>]}` stores both.
  `openapi.yaml` CasePatch: "Send only the fields to change".
- **Observed:** 200, the event is added, `patient_age` stays 40 in the API and in SQLite, but
  `confidence.patient_age` becomes "Reviewed".
- **Cause:** `cases.py` `update_case`: the events branch's `UPDATE` omits `patient_age`.
- **Impact:** a reviewer who edits age and adds an event in one save loses the age edit.
  The page re-renders the old value, which is easy to miss.

<a id="d4"></a>
## D4. Age 120 rejected

- **Expected:** 120 accepted. `catalog.json`: "from 0 to 120 inclusive", `max: 120`; `openapi.yaml` `maximum: 120`.
- **Observed:** 422 `must be between 0 and 120` (121 and -1 are correctly rejected, 0 and 119 accepted).
- **Cause:** `validation.py` uses `patient_age >= rules["max"]`.

<a id="d5"></a>
## D5. POST /cases accepts invalid supplied values

- **Expected (brief):** "A supplied value must satisfy its catalog rules. An invalid supplied value
  returns 422 and creates no case." Nulls are allowed.
- **Observed:** `patient_age 121`, `receipt_date 2099-01-01` and `reporter_type 99` each return 201
  and create a case; the unknown reporter is stored as null.
- **Cause:** `create_from_extraction` never calls `validation`.
- Null values for required fields are correctly accepted (`test_create_draft_with_undetermined_required_values_is_accepted`).

<a id="d6"></a>
## D6. Coded value with an unknown label is stored as null

- **Observed:** extraction `reporter_type {"value": 1, "label": "Doctor"}` -> 201, `reporter_type: null`.
- **Cause:** `_plain` prefers `label` over `value`, then `_reporter_id` looks the label up.
- **Impact:** the ID the extractor supplied is discarded without a 422. Part of the D5 family.

<a id="d7"></a>
## D7. Malformed extraction returns 500

- **Observed:** `{"fields": {"receipt_date": "2026-01-01", ...}}` -> 500 `text/plain`
  (`AttributeError: 'str' object has no attribute 'get'`).
- **Expected:** a contract response (422 with the Errors shape) and no case.

<a id="d8"></a>
## D8. Null seriousness shown and saved as "not serious"

- **Observed (probe, browser + API):** event with `serious: null` -> checkbox unchecked (badge "Low");
  edit only the term, Save -> stored `serious: false`, confidence `{"serious": "Reviewed"}`.
- **Requirement:** `catalog.json` serious is required and means hospitalisation etc.; the brief says
  the reviewer completes missing required values. A checkbox cannot show "not yet determined".
- **Impact:** for doc-03 / doc-07 (hospitalised), a reviewer correcting a typo records the event as
  not serious. This is the most consequential gap; see the risk map.

<a id="d9"></a>
## D9. Term input length differs from the catalog

`web/app.js` renders `maxlength="500"`; catalog `max_length` is 255. The server rejects 256+ (tested).

<a id="d10"></a>
## D10. Create case without error handling

Probe: switch to Reader after Extract and select Create case. The API returns 403. The page shows
no message, the button stays enabled, and the promise rejection is unhandled.

<a id="d11"></a>
## D11. Count-based case IDs

`_next_case_id` uses `COUNT(*) + 1`. Two concurrent creates can get the same ID and the second
insert fails. There is no case delete, so serial use is safe. The suite runs serially for this reason.

<a id="e1"></a>
## E1–E4. Extraction findings

Reported, not fixed: the brief makes `extractor.py` a fixed baseline. Details, counts and every
High-confidence error are in [EVAL.md](EVAL.md).
<a id="e2"></a><a id="e3"></a><a id="e4"></a>
