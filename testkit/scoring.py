"""Scoring of one extraction against one label file (expected/doc-NN.json).

Rules (also stated in docs/EVAL.md):
- Values are compared by type and value: False, 0 and None are three different things, and
  punctuation inside strings is kept. Reporter type is compared by codelist ID (`value`), not label.
- Each value pair is one of: correct, wrong (both present, different), missing (label only),
  extra (output only), or absent (both null). Absent pairs are counted but are not in the score.
- Score = correct / (correct + wrong + missing + extra); None (shown N/A) when that is 0.
- Events are paired one-to-one by normalized term, irrespective of order. Normalizing = Unicode
  NFC, trim, collapse internal whitespace, casefold. Punctuation is not removed.
- Duplicates: when several label and output events share a normalized term, they are paired
  greedily by the most agreeing serious/onset_date values, ties broken by original position.
- Unmatched events are scored against an all-null partner: every non-null value of an unmatched
  label event is missing, every non-null value of an unmatched output event is extra.
"""

from __future__ import annotations

import re
import unicodedata

SCALARS = ("receipt_date", "reporter_type", "patient_age")
EVENT_FIELDS = ("term", "serious", "onset_date")
FIELDS = SCALARS + tuple(f"events.{f}" for f in EVENT_FIELDS)
OUTCOMES = ("correct", "wrong", "missing", "extra", "absent")


def normalize_term(term) -> str | None:
    if not isinstance(term, str):
        return None
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", term)).strip().casefold()


def same(a, b) -> bool:
    return type(a) is type(b) and a == b


def outcome(expected, actual) -> str:
    if expected is None and actual is None:
        return "absent"
    if expected is None:
        return "extra"
    if actual is None:
        return "missing"
    return "correct" if same(expected, actual) else "wrong"


def _pred_value(field: dict | None):
    return field.get("value") if isinstance(field, dict) else None


def _pred_conf(field: dict | None):
    return field.get("confidence") if isinstance(field, dict) else None


def _pred_event(ev: dict) -> dict:
    return {f: _pred_value(ev.get(f)) for f in EVENT_FIELDS} | {
        "confidence": {f: _pred_conf(ev.get(f)) for f in EVENT_FIELDS}}


def pair_events(label_events: list[dict], pred_events: list[dict]):
    """Return (pairs, unmatched_label, unmatched_pred); pairs are (label_index, pred_index)."""
    pairs, used_l, used_p = [], set(), set()
    keys = {normalize_term(e.get("term")) for e in label_events} - {None}
    for key in sorted(keys):
        ls = [i for i, e in enumerate(label_events) if normalize_term(e.get("term")) == key]
        ps = [j for j, e in enumerate(pred_events) if normalize_term(e.get("term")) == key]
        candidates = sorted(
            ((-sum(same(label_events[i].get(f), pred_events[j].get(f)) for f in ("serious", "onset_date")), i, j)
             for i in ls for j in ps))
        for _, i, j in candidates:
            if i not in used_l and j not in used_p:
                pairs.append((i, j))
                used_l.add(i)
                used_p.add(j)
    return (sorted(pairs), [i for i in range(len(label_events)) if i not in used_l],
            [j for j in range(len(pred_events)) if j not in used_p])


def score_document(label: dict, extraction: dict) -> dict:
    """Per-value outcomes for one report, plus counts per field."""
    fields = (extraction or {}).get("fields") or {}
    rows = []

    def add(field, expected, actual, confidence, where, term=None):
        rows.append({"field": field, "term": term, "where": where, "expected": expected, "actual": actual,
                     "confidence": confidence, "outcome": outcome(expected, actual)})

    for name in SCALARS:
        add(name, label.get(name), _pred_value(fields.get(name)), _pred_conf(fields.get(name)), name)

    label_events = label.get("events") or []
    pred_events = [_pred_event(e) for e in (fields.get("events") or [])]
    pairs, lonely_l, lonely_p = pair_events(label_events, pred_events)
    for i, j in pairs:
        term = label_events[i].get("term")
        for f in EVENT_FIELDS:
            add(f"events.{f}", label_events[i].get(f), pred_events[j][f], pred_events[j]["confidence"][f],
                f"label[{i}] <-> output[{j}] {term!r}", term)
    for i in lonely_l:
        term = label_events[i].get("term")
        for f in EVENT_FIELDS:
            add(f"events.{f}", label_events[i].get(f), None, None, f"label[{i}] unmatched {term!r}", term)
    for j in lonely_p:
        term = pred_events[j]["term"]
        for f in EVENT_FIELDS:
            add(f"events.{f}", None, pred_events[j][f], pred_events[j]["confidence"][f],
                f"output[{j}] unmatched {term!r}", term)

    return {"values": rows, "counts": count(rows)}


def count(rows: list[dict]) -> dict:
    counts = {f: dict.fromkeys(OUTCOMES, 0) for f in FIELDS}
    for r in rows:
        counts[r["field"]][r["outcome"]] += 1
    return counts


def merge(counts_list: list[dict]) -> dict:
    total = {f: dict.fromkeys(OUTCOMES, 0) for f in FIELDS}
    for counts in counts_list:
        for f in FIELDS:
            for o in OUTCOMES:
                total[f][o] += counts[f][o]
    return total


def score(c: dict) -> float | None:
    denominator = c["correct"] + c["wrong"] + c["missing"] + c["extra"]
    return None if denominator == 0 else c["correct"] / denominator


def pooled(counts: dict) -> dict:
    out = dict.fromkeys(OUTCOMES, 0)
    for f in FIELDS:
        for o in OUTCOMES:
            out[o] += counts[f][o]
    return out


def high_confidence_errors(rows: list[dict]) -> list[dict]:
    """Wrong or extra non-null predictions whose confidence is High."""
    return [r for r in rows if r["outcome"] in ("wrong", "extra") and r["actual"] is not None
            and r["confidence"] == "High"]


def fmt(value: float | None) -> str:
    return "N/A" if value is None else f"{value:.4f}"
