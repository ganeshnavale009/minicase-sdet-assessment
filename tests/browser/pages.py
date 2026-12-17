"""Page helpers for the MiniCase review page. Waits use Playwright's auto-waiting expect(), never sleeps."""

from __future__ import annotations

import re

from playwright.sync_api import Page, expect


class ReviewPage:
    def __init__(self, page: Page):
        self.page = page

    def open(self) -> "ReviewPage":
        self.page.goto("/")
        expect(self.page.locator("#reporter_type option")).not_to_have_count(0)  # codelist loaded
        return self

    def reload(self) -> "ReviewPage":
        self.page.reload()
        expect(self.page.locator("#reporter_type option")).not_to_have_count(0)
        return self

    # ---- create from a report ----
    def create_case_from_report(self, text: str) -> str:
        self.page.fill("#report-text", text)
        self.page.click("#extract-btn")
        expect(self.page.locator("#create-btn")).to_be_enabled()
        self.page.click("#create-btn")
        result = self.page.get_by_test_id("extract-result")
        expect(result).to_have_text(re.compile(r"^Created MC-\d{4}\.$"))
        case_id = result.inner_text().removeprefix("Created ").rstrip(".")
        expect(self.page.get_by_test_id("case-id")).to_have_text(case_id)
        return case_id

    # ---- open and edit ----
    def open_case(self, case_id: str) -> None:
        self.page.locator(f'#case-list tbody tr[data-case-id="{case_id}"]').click()
        expect(self.page.get_by_test_id("case-id")).to_have_text(case_id)

    def field(self, name: str):
        return self.page.locator(f"#{name}")

    def event_rows(self):
        return self.page.locator("#events tbody tr")

    def event_row(self, record_id: int):
        return self.page.locator(f'#events tbody tr[data-record-id="{record_id}"]')

    @staticmethod
    def term(row):
        return row.get_by_label("Reported Term")

    @staticmethod
    def serious(row):
        return row.get_by_label("Serious")

    @staticmethod
    def onset(row):
        return row.get_by_label("Onset Date")

    def add_event(self, term: str, serious: bool, onset: str | None) -> None:
        self.page.click("#add-event")
        row = self.page.locator('#events tbody tr[data-record-id=""]').last
        self.term(row).fill(term)
        self.serious(row).set_checked(serious)
        if onset:
            self.onset(row).fill(onset)

    def delete_event(self, record_id: int) -> None:
        self.event_row(record_id).get_by_role("button", name="Delete").click()
        expect(self.event_row(record_id)).to_have_count(0)

    def save(self) -> None:
        self.page.click("#save-btn")
        expect(self.page.locator("#message")).to_have_text("Saved.")

    def displayed_events(self) -> dict[int, dict]:
        """Rows currently on the page keyed by their stored record_id."""
        out = {}
        for i in range(self.event_rows().count()):
            row = self.event_rows().nth(i)
            rid = row.get_attribute("data-record-id")
            out[int(rid)] = {
                "term": self.term(row).input_value(),
                "serious": self.serious(row).is_checked(),
                "onset_date": self.onset(row).input_value() or None,
            }
        return out
