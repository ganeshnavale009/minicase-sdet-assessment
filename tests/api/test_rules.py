"""Catalog rules: accepted boundaries, neighbouring invalid values, and the POST /cases draft rule.

catalog.json governs field rules. The brief adds: POST /cases accepts null for values the
extractor could not determine, but a supplied value must satisfy its catalog rules; an invalid
supplied value returns 422 and creates no case.
"""

from datetime import date, timedelta

import pytest

from testkit.api import event, unique
from testkit.contract import assert_contract


# ---- events[].term: max_length 255 (exercised as an edit through PATCH) ----

def test_term_at_max_length_255_is_accepted(api):
    case = api.seed()
    term = ("T" * 247) + unique("")[1:]  # 255 characters, unique per run
    assert len(term) == 255
    resp = api.patch(case["case_id"], {"events": [event(term)]})
    saved = assert_contract(resp, "/cases/{case_id}", "patch", 200)
    assert term in [e["term"] for e in api.get_case(case["case_id"])["events"]]
    assert len(saved["events"]) == 2


def test_term_of_256_is_rejected_and_nothing_is_added(api):
    case = api.seed()
    resp = api.patch(case["case_id"], {"events": [event("T" * 256)]})
    body = assert_contract(resp, "/cases/{case_id}", "patch", 422)
    assert body["errors"][0]["field"] == "events[0].term"
    assert api.get_case(case["case_id"])["events"] == case["events"]


# ---- patient_age: min 0, max 120, "from 0 to 120 inclusive" ----

@pytest.mark.parametrize("age", [0, 119])
def test_patient_age_inside_range_is_accepted(api, age):
    case = api.seed()
    assert api.patch(case["case_id"], {"patient_age": age}).status_code == 200
    assert api.get_case(case["case_id"])["patient_age"] == age


@pytest.mark.xfail(strict=True, raises=AssertionError, reason="D4: patient_age 120 is rejected; catalog says 0 to 120 inclusive (docs/FINDINGS.md#d4)")
def test_patient_age_120_upper_boundary_is_accepted(api):
    case = api.seed()
    resp = api.patch(case["case_id"], {"patient_age": 120})
    assert_contract(resp, "/cases/{case_id}", "patch", 200)
    assert api.get_case(case["case_id"])["patient_age"] == 120


@pytest.mark.parametrize("age", [-1, 121])
def test_patient_age_outside_range_is_rejected(api, age):
    case = api.seed()
    body = assert_contract(api.patch(case["case_id"], {"patient_age": age}), "/cases/{case_id}", "patch", 422)
    assert [e["field"] for e in body["errors"]] == ["patient_age"]
    assert api.get_case(case["case_id"])["patient_age"] == 40


# ---- receipt_date: not_in_future (server and tests share one clock in this run) ----

def test_receipt_date_today_is_accepted_and_tomorrow_rejected(api):
    case = api.seed()
    today, tomorrow = date.today(), date.today() + timedelta(days=1)
    assert api.patch(case["case_id"], {"receipt_date": today.isoformat()}).status_code == 200
    body = assert_contract(api.patch(case["case_id"], {"receipt_date": tomorrow.isoformat()}),
                           "/cases/{case_id}", "patch", 422)
    assert body["errors"][0] == {"field": "receipt_date", "message": "must not be in the future"}
    assert api.get_case(case["case_id"])["receipt_date"] == today.isoformat()


# ---- events[].onset_date: not before receipt_date minus 10 years ----

def test_onset_date_ten_years_before_receipt_is_accepted_one_day_earlier_rejected(api):
    case = api.seed(receipt_date="2026-03-01")
    ok = api.patch(case["case_id"], {"events": [event(unique("Old onset"), onset_date="2016-03-01")]})
    assert ok.status_code == 200, ok.text
    bad = api.patch(case["case_id"], {"events": [event(unique("Too old"), onset_date="2016-02-29")]})
    body = assert_contract(bad, "/cases/{case_id}", "patch", 422)
    assert body["errors"][0]["field"] == "events[0].onset_date"


# ---- rejected edits leave saved data untouched ----

def test_rejected_edit_preserves_previously_saved_data(api):
    case = api.seed(events=[event(unique("Rash"))])
    saved = api.patch(case["case_id"], {"patient_age": 55, "receipt_date": "2026-02-15"})
    assert saved.status_code == 200
    before = api.get_case(case["case_id"])

    rejected = api.patch(case["case_id"], {
        "receipt_date": "2026-02-01", "patient_age": 121,
        "events": [{"record_id": before["events"][0]["record_id"], "term": "Edited", "serious": True}],
    })
    assert rejected.status_code == 422

    after = api.get_case(case["case_id"])
    assert after == before


# ---- POST /cases draft rule ----

def _extraction(receipt=None, reporter=None, age=None, events=()):
    def v(x):
        return {"value": x, "confidence": "High" if x is not None else "Low"}
    return {"fields": {
        "receipt_date": v(receipt),
        "reporter_type": {"value": reporter, "label": {1: "Physician", 2: "Pharmacist"}.get(reporter),
                          "confidence": "High" if reporter else "Low"},
        "patient_age": v(age),
        "events": [{"term": v(t), "serious": v(s), "onset_date": v(d)} for t, s, d in events],
    }}


def test_create_draft_with_undetermined_required_values_is_accepted(api):
    term = unique("Cough")
    resp = api.request("POST", "/cases", json={"extraction": _extraction(events=[(term, None, None)])})
    case = assert_contract(resp, "/cases", "post", 201)
    assert (case["receipt_date"], case["reporter_type"], case["patient_age"]) == (None, None, None)
    assert case["events"][0]["term"] == term and case["events"][0]["serious"] is None

    # The reviewer completes the missing required values through the review flow.
    done = api.patch(case["case_id"], {"receipt_date": "2026-03-01", "reporter_type": 2})
    assert done.status_code == 200, done.text
    assert (done.json()["receipt_date"], done.json()["reporter_type"]) == ("2026-03-01", 2)


@pytest.mark.xfail(strict=True, raises=AssertionError, reason="D5: POST /cases stores invalid supplied values (docs/FINDINGS.md#d5)")
@pytest.mark.parametrize("bad", [
    {"age": 121},
    {"receipt": "2099-01-01"},
    {"reporter": 99},
], ids=["age-121", "future-receipt", "unknown-reporter"])
def test_create_with_invalid_supplied_value_returns_422_and_creates_no_case(api, bad):
    before = api.case_ids()
    resp = api.request("POST", "/cases", json={"extraction": _extraction(
        receipt=bad.get("receipt", "2026-03-01"), reporter=bad.get("reporter", 1), age=bad.get("age", 40))})
    assert_contract(resp, "/cases", "post", 422)
    assert api.case_ids() == before, "a rejected request created a case"
