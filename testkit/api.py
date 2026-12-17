"""Thin HTTP client for the MiniCase API with the two sandbox roles from README.md."""

from __future__ import annotations

import uuid

import requests

TOKENS = {
    "reviewer": "reviewer-token-7f3a",
    "reader": "reader-token-2c9d",
}


def unique(prefix: str) -> str:
    """A value that identifies records created by one test."""
    return f"{prefix} {uuid.uuid4().hex[:8]}"


def event(term: str, serious: bool = False, onset_date: str | None = "2026-02-20") -> dict:
    return {"term": term, "serious": serious, "onset_date": onset_date}


class Api:
    def __init__(self, base_url: str):
        self.base_url = base_url.rstrip("/")
        self.session = requests.Session()

    def request(self, method: str, path: str, role: str | None = "reviewer", token: str | None = None,
                **kwargs) -> requests.Response:
        headers = dict(kwargs.pop("headers", {}))
        if token is not None:
            headers["Authorization"] = token
        elif role is not None:
            headers["Authorization"] = f"Bearer {TOKENS[role]}"
        return self.session.request(method, self.base_url + path, headers=headers, timeout=15, **kwargs)

    def seed(self, events: list[dict] | None = None, **fields) -> dict:
        body = {"receipt_date": "2026-03-01", "reporter_type": 1, "patient_age": 40, **fields,
                "events": events if events is not None else [event(unique("Headache"))]}
        resp = self.request("POST", "/test-api/seed", json=body)
        assert resp.status_code == 201, f"seed failed: {resp.status_code} {resp.text}"
        return resp.json()

    def get_case(self, case_id: str, role: str = "reviewer") -> dict:
        resp = self.request("GET", f"/cases/{case_id}", role=role)
        assert resp.status_code == 200, f"GET /cases/{case_id}: {resp.status_code} {resp.text}"
        return resp.json()

    def patch(self, case_id: str, body: dict, role: str = "reviewer") -> requests.Response:
        return self.request("PATCH", f"/cases/{case_id}", role=role, json=body)

    def case_ids(self) -> set[str]:
        """IDs of all cases. Used to show a rejected request created no case; the suite runs
        serially (no parallel workers), so no other test creates a case in between."""
        resp = self.request("GET", "/cases")
        assert resp.status_code == 200, resp.text
        return {c["case_id"] for c in resp.json()}

    def extract(self, text: str) -> requests.Response:
        return self.request("POST", "/extract", json={"text": text})


def events_by_id(case: dict) -> dict[int, dict]:
    return {e["record_id"]: e for e in case["events"]}
