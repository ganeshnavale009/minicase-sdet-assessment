"""D1 regression: one save that edits one event and deletes another must apply each change to the
event with that record_id.

Requirement: catalog.json events "Each row has a stable record_id"; openapi.yaml CasePatch
"`events` lists new and changed rows; rows not listed stay as they are. `deleted_record_ids`
removes rows." See docs/FINDINGS.md#d1.
"""

from testkit.api import event, events_by_id, unique
from testkit.storage import stored_events

FIELDS = ("term", "serious", "onset_date")


def _three_event_case(api):
    a, b, c = event(unique("Headache")), event(unique("Nausea")), event(unique("Rash"))
    case = api.seed(events=[a, b, c])
    ids = [e["record_id"] for e in case["events"]]
    return case, ids


def test_D1_edit_middle_event_and_delete_last_keeps_untouched_sibling(api, db_ro):
    case, (first, middle, last) = _three_event_case(api)
    edit = {"record_id": middle, "term": unique("Nausea edited"), "serious": True, "onset_date": "2026-02-26"}

    resp = api.patch(case["case_id"], {"events": [edit], "deleted_record_ids": [last]})
    assert resp.status_code == 200, resp.text

    fresh = events_by_id(api.get_case(case["case_id"]))
    stored = stored_events(db_ro, case["case_id"])
    original_first = {k: case["events"][0][k] for k in FIELDS}

    assert set(fresh) == set(stored) == {first, middle}
    assert {k: fresh[first][k] for k in FIELDS} == original_first, "untouched sibling event was overwritten"
    assert {k: fresh[middle][k] for k in FIELDS} == {k: edit[k] for k in FIELDS}, "edit was not applied to its record_id"
    assert stored[middle]["term"] == edit["term"] and stored[first]["term"] == original_first["term"]


def test_D1_edit_last_event_and_delete_first_applies_the_edit(api):
    case, (first, middle, last) = _three_event_case(api)
    edit = {"record_id": last, "term": unique("Rash edited"), "serious": True, "onset_date": "2026-02-27"}

    resp = api.patch(case["case_id"], {"events": [edit], "deleted_record_ids": [first]})
    assert resp.status_code == 200, resp.text

    fresh = events_by_id(api.get_case(case["case_id"]))
    assert set(fresh) == {middle, last}
    assert {k: fresh[last][k] for k in FIELDS} == {k: edit[k] for k in FIELDS}, "edit was lost"
    assert {k: fresh[middle][k] for k in FIELDS} == {k: case["events"][1][k] for k in FIELDS}


# ---- nearby behaviour that was already correct and the fix must preserve ----

def test_D1_nearby_edit_first_event_and_delete_last_already_correct(api):
    """The positional pairing happens to line up here, so this passes before and after the fix."""
    case, (first, middle, last) = _three_event_case(api)
    edit = {"record_id": first, "term": unique("Headache edited"), "serious": True, "onset_date": "2026-02-25"}

    resp = api.patch(case["case_id"], {"events": [edit], "deleted_record_ids": [last]})
    assert resp.status_code == 200, resp.text

    fresh = events_by_id(api.get_case(case["case_id"]))
    assert set(fresh) == {first, middle}
    assert {k: fresh[first][k] for k in FIELDS} == {k: edit[k] for k in FIELDS}
    assert {k: fresh[middle][k] for k in FIELDS} == {k: case["events"][1][k] for k in FIELDS}


def test_D1_nearby_delete_with_new_event_and_unknown_id_rejected(api):
    case, (first, middle, last) = _three_event_case(api)
    term = unique("Insomnia")
    ok = api.patch(case["case_id"], {"events": [event(term)], "deleted_record_ids": [middle]})
    assert ok.status_code == 200, ok.text
    fresh = events_by_id(api.get_case(case["case_id"]))
    assert first in fresh and last in fresh and middle not in fresh
    assert [e["term"] for rid, e in fresh.items() if rid not in (first, last)] == [term]

    before = api.get_case(case["case_id"])
    bad = api.patch(case["case_id"], {"deleted_record_ids": [first, 999999]})
    assert bad.status_code == 422
    assert bad.json()["errors"] == [{"field": "events", "message": "unknown record_id 999999"}]
    assert api.get_case(case["case_id"]) == before
