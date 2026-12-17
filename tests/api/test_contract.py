"""Contract checks against openapi.yaml: status, content type and response schema.

Each test sends one successful or one rejected request and validates the whole response.
"""

import json

import pytest

from testkit.api import event, unique
from testkit.contract import assert_contract


def test_extract_success_matches_contract(api, documents_dir):
    resp = api.extract((documents_dir / "doc-01.txt").read_text(encoding="utf-8"))
    body = assert_contract(resp, "/extract", "post", 200)
    assert body["fields"]["receipt_date"]["value"] == "2026-03-14"


def test_extract_blank_text_rejected_with_errors_shape(api):
    resp = api.extract("   \n ")
    body = assert_contract(resp, "/extract", "post", 422)
    assert body["errors"][0]["field"] == "text"


def test_create_case_success_matches_contract(api, documents_dir):
    extraction = api.extract((documents_dir / "doc-06.txt").read_text(encoding="utf-8")).json()
    resp = api.request("POST", "/cases", json={"extraction": extraction})
    case = assert_contract(resp, "/cases", "post", 201)
    assert case["reporter_type"] == 4 and case["patient_age"] == 38
    assert [e["term"] for e in case["events"]] == ["Severe allergic reaction (anaphylaxis)"]


def test_get_case_success_and_unknown_case_404(api):
    case = api.seed()
    assert_contract(api.request("GET", f"/cases/{case['case_id']}"), "/cases/{case_id}", "get", 200)
    body = assert_contract(api.request("GET", "/cases/MC-9999"), "/cases/{case_id}", "get", 404)
    assert "MC-9999" in body["errors"][0]["message"]


def test_seed_success_matches_contract(api):
    term = unique("Seeded")
    resp = api.request("POST", "/test-api/seed", json={"receipt_date": "2026-03-01", "reporter_type": 5,
                                                       "events": [event(term)]})
    case = assert_contract(resp, "/test-api/seed", "post", 201)
    assert case["reporter_type"] == 5 and [e["term"] for e in case["events"]] == [term]


def test_patch_unknown_case_is_404(api):
    body = assert_contract(api.patch("MC-9999", {"patient_age": 30}), "/cases/{case_id}", "patch", 404)
    assert "MC-9999" in body["errors"][0]["message"]


def test_list_cases_success_matches_contract(api):
    case = api.seed()
    rows = assert_contract(api.request("GET", "/cases"), "/cases", "get", 200)
    mine = [r for r in rows if r["case_id"] == case["case_id"]]
    assert mine == [{"case_id": case["case_id"], "receipt_date": "2026-03-01", "reporter_type": 1, "event_count": 1}]


def test_patch_success_matches_contract(api):
    case = api.seed()
    resp = api.patch(case["case_id"], {"patient_age": 41})
    saved = assert_contract(resp, "/cases/{case_id}", "patch", 200)
    assert saved["patient_age"] == 41
    assert saved["confidence"]["patient_age"] == "Reviewed"


def test_patch_rule_violation_rejected_with_field_errors(api):
    case = api.seed()
    resp = api.patch(case["case_id"], {"events": [event("x" * 256)]})
    body = assert_contract(resp, "/cases/{case_id}", "patch", 422)
    assert body["errors"] == [{"field": "events[0].term", "message": "must be at most 255 characters"}]


def test_patch_malformed_date_rejected_with_errors_shape(api):
    case = api.seed()
    resp = api.patch(case["case_id"], {"receipt_date": "14/03/2026"})
    body = assert_contract(resp, "/cases/{case_id}", "patch", 422)
    assert body["errors"][0]["field"] == "receipt_date"


def test_codelist_success_and_unknown_codelist_404(api):
    rows = assert_contract(api.request("GET", "/codelists/reporter_types"), "/codelists/{name}", "get", 200)
    assert {r["id"]: r["label"] for r in rows} == {
        1: "Physician", 2: "Pharmacist", 3: "Other Health Professional", 4: "Lawyer", 5: "Consumer"}
    assert_contract(api.request("GET", "/codelists/nope"), "/codelists/{name}", "get", 404)


def test_health_is_public(api):
    body = assert_contract(api.request("GET", "/health", role=None), "/health", "get", 200)
    assert body == {"status": "ok"}


@pytest.mark.xfail(strict=True, raises=AssertionError, reason="D7: malformed extraction field returns 500 text/plain (docs/FINDINGS.md#d7)")
def test_create_case_with_malformed_extraction_field_is_a_contract_error(api):
    before = api.case_ids()
    extraction = {"fields": {"receipt_date": "2026-01-01", "reporter_type": None, "patient_age": None, "events": []}}
    resp = api.request("POST", "/cases", json={"extraction": extraction})
    assert_contract(resp, "/cases", "post", 422)
    assert api.case_ids() == before, "a rejected request created a case"
