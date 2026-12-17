"""Deterministic tests of the eval scoring logic, using synthetic fixtures only.

This is the stable part of the extraction CI gate: the extractor is random, the scorer must not be.
"""

import pytest

from testkit.scoring import (count, fmt, high_confidence_errors, merge, normalize_term, outcome, pair_events,
                             pooled, score, score_document)


def v(value, confidence="High"):
    return {"value": value, "confidence": confidence}


def extraction(receipt=None, reporter=None, age=None, events=(), conf="High"):
    return {"fields": {
        "receipt_date": v(receipt, conf), "reporter_type": {"value": reporter, "label": "x", "confidence": conf},
        "patient_age": v(age, conf),
        "events": [{"term": v(t, conf), "serious": v(s, conf), "onset_date": v(d, conf)} for t, s, d in events]}}


def label(receipt=None, reporter=None, age=None, events=()):
    return {"receipt_date": receipt, "reporter_type": reporter, "patient_age": age,
            "events": [{"term": t, "serious": s, "onset_date": d} for t, s, d in events]}


@pytest.mark.parametrize("expected,actual,result", [
    (1, 1, "correct"), (1, 2, "wrong"), (1, None, "missing"), (None, 1, "extra"), (None, None, "absent"),
    (0, False, "wrong"), (False, 0, "wrong"), (0, None, "missing"), (False, None, "missing"),
    (0, 0, "correct"), (False, False, "correct"), (1, True, "wrong"), ("1", 1, "wrong"),
])
def test_outcome_distinguishes_false_zero_and_missing(expected, actual, result):
    assert outcome(expected, actual) == result


def test_normalize_keeps_punctuation_but_ignores_case_and_spacing():
    assert normalize_term("  Rash (maculopapular)   on arms &  legs ") == "rash (maculopapular) on arms & legs"
    assert normalize_term("Rash maculopapular on arms and legs") != normalize_term("Rash (maculopapular) on arms & legs")
    assert normalize_term(None) is None


def test_events_pair_by_term_irrespective_of_order():
    lab = label(events=[("Nausea", False, "2026-01-01"), ("Dizziness", True, None)])
    out = extraction(events=[("dizziness", True, None), ("NAUSEA", False, "2026-01-01")])
    counts = score_document(lab, out)["counts"]
    assert counts["events.term"]["wrong"] == 2          # case is normalized for pairing, not for scoring
    assert counts["events.serious"] == {"correct": 2, "wrong": 0, "missing": 0, "extra": 0, "absent": 0}
    assert counts["events.onset_date"] == {"correct": 1, "wrong": 0, "missing": 0, "extra": 0, "absent": 1}


def test_unmatched_events_count_as_missing_and_extra_per_non_null_value():
    lab = label(events=[("Headache", False, "2026-03-10")])
    out = extraction(events=[("Head ache", True, None)])
    c = score_document(lab, out)["counts"]
    assert c["events.term"] == {"correct": 0, "wrong": 0, "missing": 1, "extra": 1, "absent": 0}
    assert c["events.serious"] == {"correct": 0, "wrong": 0, "missing": 1, "extra": 1, "absent": 0}
    assert c["events.onset_date"] == {"correct": 0, "wrong": 0, "missing": 1, "extra": 0, "absent": 1}


def test_duplicate_terms_pair_one_to_one_by_best_agreement():
    lab = label(events=[("Fever", False, "2026-03-01"), ("Fever", True, "2026-03-05")])
    out = extraction(events=[("Fever", True, "2026-03-05"), ("Fever", False, "2026-03-01"), ("Fever", False, None)])
    pairs, lonely_l, lonely_p = pair_events(lab["events"], [
        {"term": e["term"]["value"], "serious": e["serious"]["value"], "onset_date": e["onset_date"]["value"]}
        for e in out["fields"]["events"]])
    assert pairs == [(0, 1), (1, 0)] and lonely_l == [] and lonely_p == [2]
    c = score_document(lab, out)["counts"]
    assert c["events.term"] == {"correct": 2, "wrong": 0, "missing": 0, "extra": 1, "absent": 0}
    assert c["events.serious"] == {"correct": 2, "wrong": 0, "missing": 0, "extra": 1, "absent": 0}


def test_scalars_compare_reporter_id_and_typed_values():
    lab = label(receipt="2026-03-14", reporter=1, age=0)
    out = extraction(receipt="2026-03-14", reporter=1, age=None)
    c = score_document(lab, out)["counts"]
    assert c["receipt_date"]["correct"] == 1 and c["reporter_type"]["correct"] == 1
    assert c["patient_age"]["missing"] == 1


def test_score_formula_and_na_for_empty_denominator():
    assert score({"correct": 3, "wrong": 1, "missing": 1, "extra": 1, "absent": 9}) == 0.5
    assert score({"correct": 0, "wrong": 0, "missing": 0, "extra": 0, "absent": 4}) is None
    assert fmt(None) == "N/A" and fmt(0.5) == "0.5000"


def test_pooled_total_sums_all_fields():
    lab = label(receipt="2026-01-01", reporter=2, age=None, events=[("Rash", False, None)])
    out = extraction(receipt="2026-01-02", reporter=2, age=None, events=[("Rash", None, None)])
    total = pooled(merge([score_document(lab, out)["counts"]]))
    assert total == {"correct": 2, "wrong": 1, "missing": 1, "extra": 0, "absent": 2}
    assert score(total) == 0.5


def test_high_confidence_list_has_only_wrong_or_extra_non_null_high_values():
    lab = label(receipt="2026-01-01", reporter=1, age=5, events=[("Rash", False, "2026-01-01")])
    out = extraction(receipt="2026-01-02", reporter=None, age=8, events=[("Rash", False, "2026-01-01"), ("Itch", True, None)])
    out["fields"]["receipt_date"]["confidence"] = "Low"
    errors = high_confidence_errors(score_document(lab, out)["values"])
    assert sorted((e["field"], e["expected"], e["actual"]) for e in errors) == [
        ("events.serious", None, True), ("events.term", None, "Itch"), ("patient_age", 5, 8)]


def test_malformed_extraction_scores_everything_missing_without_crashing():
    lab = label(receipt="2026-01-01", reporter=1, age=None, events=[("Rash", False, None)])
    c = pooled(score_document(lab, {})["counts"])
    assert c == {"correct": 0, "wrong": 0, "missing": 4, "extra": 0, "absent": 2}
