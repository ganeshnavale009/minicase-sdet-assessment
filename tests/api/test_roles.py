"""Role behaviour. README: Reviewer can read and write; Reader is read only.
openapi.yaml marks /extract, POST /cases, PATCH /cases/{id} and /test-api/* as reviewer only (403).

/test-api/reset is deliberately not called with any role: if its guard ever regressed, the call
would wipe the shared instance mid-run.
"""

import pytest

from testkit.api import TOKENS, event, unique
from testkit.contract import assert_contract


@pytest.mark.parametrize("token", [None, "Bearer wrong-token", TOKENS["reviewer"]],
                         ids=["missing", "unknown", "no-bearer-prefix"])
def test_requests_without_a_valid_bearer_token_are_401(api, token):
    resp = api.request("GET", "/cases", role=None, token=token)
    body = assert_contract(resp, "/cases", "get", 401)
    assert body["errors"][0]["message"] == "Missing or invalid token"


@pytest.mark.parametrize("path,spec_path", [
    ("/cases", "/cases"),
    ("/codelists/reporter_types", "/codelists/{name}"),
])
def test_reader_can_read_lists(api, path, spec_path):
    assert_contract(api.request("GET", path, role="reader"), spec_path, "get", 200)


def test_reader_can_read_a_case(api):
    case = api.seed()
    got = assert_contract(api.request("GET", f"/cases/{case['case_id']}", role="reader"),
                          "/cases/{case_id}", "get", 200)
    assert got == case


def test_reader_cannot_extract_create_or_seed(api, documents_dir):
    before = api.case_ids()
    text = (documents_dir / "doc-01.txt").read_text(encoding="utf-8")
    extraction = api.extract(text).json()

    assert_contract(api.request("POST", "/extract", role="reader", json={"text": text}), "/extract", "post", 403)
    assert_contract(api.request("POST", "/cases", role="reader", json={"extraction": extraction}),
                    "/cases", "post", 403)
    assert_contract(api.request("POST", "/test-api/seed", role="reader",
                                json={"receipt_date": "2026-03-01", "reporter_type": 1}),
                    "/test-api/seed", "post", 403)
    assert api.case_ids() == before, "a rejected request created a case"


def test_reviewer_can_edit_a_case(api):
    case = api.seed()
    saved = assert_contract(api.patch(case["case_id"], {"patient_age": 42}), "/cases/{case_id}", "patch", 200)
    assert saved["patient_age"] == 42


@pytest.mark.xfail(strict=True, raises=AssertionError, reason="D2: Reader can PATCH cases; contract says reviewer only (docs/FINDINGS.md#d2)")
def test_reader_cannot_edit_a_case_and_data_is_unchanged(api):
    case = api.seed(events=[event(unique("Nausea"))])
    resp = api.patch(case["case_id"], {"patient_age": 99}, role="reader")
    after = api.get_case(case["case_id"])
    assert_contract(resp, "/cases/{case_id}", "patch", 403)
    assert after == case
