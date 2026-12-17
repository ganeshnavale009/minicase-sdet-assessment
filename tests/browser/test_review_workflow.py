"""Reviewer workflow in a real browser against the running service.

Every check after a save reloads the page, reopens the case, asserts what is displayed, and reads
the same case independently through the API. A "Saved." message alone is never treated as proof.
Events are identified by their stored record_id.
"""

import pytest
from playwright.sync_api import expect

from testkit.api import event, events_by_id, unique

from .pages import ReviewPage

pytestmark = pytest.mark.browser


def _view(e: dict) -> dict:
    """The parts of an API event the page displays (serious shown as a checkbox)."""
    return {"term": e["term"], "serious": bool(e["serious"]), "onset_date": e["onset_date"]}


def test_BW1_create_case_from_supplied_report_through_page(page, api, documents_dir):
    ui = ReviewPage(page).open()
    case_id = ui.create_case_from_report((documents_dir / "doc-01.txt").read_text(encoding="utf-8"))

    ui.reload().open_case(case_id)
    expect(ui.field("receipt_date")).to_have_value("2026-03-14")
    expect(ui.field("reporter_type")).to_have_value("1")
    expect(ui.field("patient_age")).to_have_value("54")

    stored = api.get_case(case_id)
    assert (stored["receipt_date"], stored["reporter_type"], stored["patient_age"]) == ("2026-03-14", 1, 54)
    expected = {("Severe headache", False, "2026-03-10"), ("Blurred vision", False, "2026-03-11")}
    assert {(e["term"], e["serious"], e["onset_date"]) for e in stored["events"]} == expected
    assert ui.displayed_events() == {rid: _view(e) for rid, e in events_by_id(stored).items()}


def test_BW2_edit_scalar_field_survives_reload_and_api_read(page, api):
    seeded = api.seed(patient_age=40, events=[event(unique("Headache")), event(unique("Nausea"), True)])
    ui = ReviewPage(page).open()
    ui.open_case(seeded["case_id"])

    ui.field("patient_age").fill("63")
    ui.save()

    ui.reload().open_case(seeded["case_id"])
    expect(ui.field("patient_age")).to_have_value("63")
    expect(ui.field("receipt_date")).to_have_value(seeded["receipt_date"])      # untouched value

    stored = api.get_case(seeded["case_id"])
    assert stored["patient_age"] == 63
    assert stored["receipt_date"] == seeded["receipt_date"]
    assert stored["reporter_type"] == seeded["reporter_type"]
    assert [{k: e[k] for k in ("record_id", "term", "serious", "onset_date")} for e in stored["events"]] == \
           [{k: e[k] for k in ("record_id", "term", "serious", "onset_date")} for e in seeded["events"]]


def test_BW3_add_event_survives_reload_and_sibling_is_untouched(page, api):
    sibling = event(unique("Rash"), True, "2026-02-18")
    seeded = api.seed(events=[sibling])
    sibling_id = seeded["events"][0]["record_id"]
    new_term = unique("Tinnitus")

    ui = ReviewPage(page).open()
    ui.open_case(seeded["case_id"])
    ui.add_event(new_term, serious=True, onset="2026-02-24")
    ui.save()

    ui.reload().open_case(seeded["case_id"])
    stored = events_by_id(api.get_case(seeded["case_id"]))
    new_ids = set(stored) - {sibling_id}
    assert len(new_ids) == 1, f"expected one new record_id, got {sorted(stored)}"
    new_id = new_ids.pop()

    assert (stored[new_id]["term"], stored[new_id]["serious"], stored[new_id]["onset_date"]) == (new_term, True, "2026-02-24")
    assert stored[sibling_id]["term"] == sibling["term"] and stored[sibling_id]["serious"] is True
    assert ui.displayed_events() == {rid: _view(e) for rid, e in stored.items()}


def test_BW4_delete_event_survives_reload_and_sibling_is_untouched(page, api):
    seeded = api.seed(events=[event(unique("Cough")), event(unique("Fever"), True, "2026-02-22")])
    gone, kept = (e["record_id"] for e in seeded["events"])

    ui = ReviewPage(page).open()
    ui.open_case(seeded["case_id"])
    ui.delete_event(gone)
    ui.save()

    ui.reload().open_case(seeded["case_id"])
    expect(ui.event_row(gone)).to_have_count(0)
    expect(ui.event_rows()).to_have_count(1)

    stored = events_by_id(api.get_case(seeded["case_id"]))
    assert set(stored) == {kept}
    assert _view(stored[kept]) == _view(seeded["events"][1])
    assert ui.displayed_events() == {kept: _view(seeded["events"][1])}
