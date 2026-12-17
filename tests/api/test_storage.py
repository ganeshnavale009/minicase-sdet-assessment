"""Stored values: the actual SQLite file, opened read-only, compared with a fresh API read.

Writes go through the API only. The storage representation is documented in db.py:
reporter_type is TEXT (codelist ID as digits, or the label for extracted cases), serious is 0/1,
confidence is JSON text.
"""

import json
import sqlite3

import pytest

from testkit.api import event, events_by_id, unique
from testkit.storage import stored_case, stored_events


def test_saved_scalar_change_is_stored_and_matches_fresh_api_read(api, db_ro):
    case = api.seed(events=[event(unique("Fatigue"))])
    resp = api.patch(case["case_id"], {"receipt_date": "2026-02-27", "reporter_type": 3})
    assert resp.status_code == 200, resp.text

    fresh = api.get_case(case["case_id"])
    row = stored_case(db_ro, case["case_id"])

    assert fresh["receipt_date"] == row["receipt_date"] == "2026-02-27"
    assert fresh["reporter_type"] == int(row["reporter_type"]) == 3
    assert fresh["patient_age"] == row["patient_age"] == 40          # untouched value survives
    assert json.loads(row["confidence"]) == fresh["confidence"] == {
        "receipt_date": "Reviewed", "reporter_type": "Reviewed"}


def test_saved_event_edit_is_stored_by_record_id(api, db_ro):
    case = api.seed(events=[event(unique("Cough")), event(unique("Itch"))])
    first, second = (e["record_id"] for e in case["events"])
    resp = api.patch(case["case_id"], {"events": [
        {"record_id": second, "term": "Itch edited", "serious": True, "onset_date": "2026-02-25"}]})
    assert resp.status_code == 200, resp.text

    fresh = events_by_id(api.get_case(case["case_id"]))
    rows = stored_events(db_ro, case["case_id"])
    assert rows.keys() == fresh.keys() == {first, second}
    assert (rows[second]["term"], rows[second]["serious"], rows[second]["onset_date"]) == ("Itch edited", 1, "2026-02-25")
    assert (fresh[second]["term"], fresh[second]["serious"], fresh[second]["onset_date"]) == ("Itch edited", True, "2026-02-25")
    assert rows[first]["term"] == fresh[first]["term"] == case["events"][0]["term"]


def test_storage_handle_is_read_only(db_ro):
    with pytest.raises(sqlite3.OperationalError, match="readonly"):
        db_ro.execute("UPDATE cases SET patient_age = 0 WHERE 0")


@pytest.mark.xfail(strict=True, raises=AssertionError, reason="D3: patient_age is dropped when the same save changes events (docs/FINDINGS.md#d3)")
def test_age_and_new_event_saved_together_are_both_stored(api, db_ro):
    case = api.seed(events=[event(unique("Dizziness"))])
    term = unique("Tremor")
    resp = api.patch(case["case_id"], {"patient_age": 77, "events": [event(term)]})
    assert resp.status_code == 200, resp.text
    assert stored_case(db_ro, case["case_id"])["patient_age"] == 77
    assert api.get_case(case["case_id"])["patient_age"] == 77
