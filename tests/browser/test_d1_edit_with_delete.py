"""D1 through the page: delete one event row, edit another, save once (docs/FINDINGS.md#d1)."""

import pytest

from testkit.api import event, events_by_id, unique

from .pages import ReviewPage
from .test_review_workflow import _view

pytestmark = pytest.mark.browser


def test_BW5_D1_edit_one_event_and_delete_another_in_one_save(page, api):
    seeded = api.seed(events=[event(unique("Cough")), event(unique("Vomiting"))])
    gone, edited = (e["record_id"] for e in seeded["events"])
    new_term = unique("Vomiting edited")

    ui = ReviewPage(page).open()
    ui.open_case(seeded["case_id"])
    ui.delete_event(gone)
    ui.term(ui.event_row(edited)).fill(new_term)
    ui.serious(ui.event_row(edited)).check()
    ui.save()

    ui.reload().open_case(seeded["case_id"])
    stored = events_by_id(api.get_case(seeded["case_id"]))
    assert set(stored) == {edited}
    assert (stored[edited]["term"], stored[edited]["serious"]) == (new_term, True), \
        "page said Saved. but the edit is not stored"
    assert ui.displayed_events() == {edited: _view(stored[edited])}
