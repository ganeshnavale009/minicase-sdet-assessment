"""Extraction eval: every report in documents/ through the real POST /extract, N runs, scored
against expected/. Writes raw outputs, per-report scored values and summaries.

    python scripts/run_eval.py --out reports/run/eval            # starts its own isolated service
    python scripts/run_eval.py --url http://127.0.0.1:8000 ...    # uses a running service

Exit codes: 0 gate met; 1 stable gate missed; 2 evaluator broken (bad response, contract or crash).
"""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from testkit import scoring  # noqa: E402
from testkit.api import Api  # noqa: E402
from testkit.contract import component, schema_errors  # noqa: E402
from testkit.server import Service  # noqa: E402

# ---- Stable CI gate (justified in docs/EVAL.md) ----
# The supplied extractor has two random behaviours: event order (neutralised by pairing on term)
# and `serious` for the two "hospitalised/admitted" events (doc-03, doc-07), which is True or None.
# Every other value is deterministic. So the pooled score of one run can only vary by those two
# values. 86 values are scored per run; 3 are deterministic High-confidence errors, so the best
# case is 83 correct and the worst case of the known randomness is 81 (both random values missing).
#   pooled correct >= 81 of 86 scored values  (score >= 0.9419)
# The random `serious` value is True or None and the label is True, so randomness can only ever
# produce "missing", never "wrong" or "extra". That makes a second, exact bound stable:
#   wrong + extra <= 3  (the three deterministic errors), so any new wrong or extra value fails,
# and no High-confidence error beyond the three deterministic ones.
# Counts alone would let a correct value turn "missing" while a random value happens to be correct.
# So the main gate is exact: every value that is not correct (and not both-absent) must be one of
# the KNOWN_DEVIATIONS below. Anything else fails, whatever the totals are.
GATE_MIN_POOLED_CORRECT = 81
GATE_MAX_WRONG_PLUS_EXTRA = 3
GATE_MAX_HIGH_CONFIDENCE_ERRORS = 3
KNOWN_DEVIATIONS = {
    # deterministic, High confidence (findings E1, E2)
    ("doc-05.txt", "events.onset_date", "Hepatic enzyme increased", "wrong"),
    ("doc-08.txt", "events.onset_date", "Muscle pain", "wrong"),
    ("doc-09.txt", "patient_age", None, "wrong"),
    # random in the supplied extractor: True (correct) or None (missing), Low confidence (finding E3)
    ("doc-03.txt", "events.serious", "Shortness of breath", "missing"),
    ("doc-07.txt", "events.serious", "Fall with hip fracture", "missing"),
}


def deviation_key(row: dict) -> tuple:
    return (row["report"], row["field"], row.get("term"), row["outcome"])


def run_once(api: Api, docs: list[Path], labels: dict[str, dict], out: Path) -> dict:
    raw_dir = out / "raw"
    raw_dir.mkdir(parents=True, exist_ok=True)
    per_report, all_counts, all_rows = {}, [], []
    for doc in docs:
        resp = api.extract(doc.read_text(encoding="utf-8"))
        if resp.status_code != 200:
            raise RuntimeError(f"{doc.name}: POST /extract returned {resp.status_code}: {resp.text[:200]}")
        body = resp.json()
        problems = schema_errors(component("Extraction"), body)
        if problems:
            raise RuntimeError(f"{doc.name}: extraction breaks openapi.yaml: {problems}")
        (raw_dir / f"{doc.stem}.json").write_text(json.dumps(body, indent=2), encoding="utf-8")

        result = scoring.score_document(labels[doc.stem], body)
        for row in result["values"]:
            row["report"] = doc.name
        per_report[doc.name] = result
        all_counts.append(result["counts"])
        all_rows.extend(result["values"])

    counts = scoring.merge(all_counts)
    total = scoring.pooled(counts)
    summary = {
        "fields": {f: {**c, "score": scoring.score(c)} for f, c in counts.items()},
        "pooled": {**total, "score": scoring.score(total)},
        "high_confidence_errors": [
            {k: r[k] for k in ("report", "field", "where", "expected", "actual", "confidence", "outcome")}
            for r in scoring.high_confidence_errors(all_rows)],
        "deviations": [list(deviation_key(r)) for r in all_rows if r["outcome"] not in ("correct", "absent")],
    }
    (out / "per-report.json").write_text(json.dumps(per_report, indent=2), encoding="utf-8")
    (out / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    (out / "summary.md").write_text(summary_markdown(summary, out.name), encoding="utf-8")
    return summary


def summary_markdown(summary: dict, title: str) -> str:
    lines = [f"# Extraction eval {title}", "",
             "| Field | Correct | Wrong | Missing | Extra | Both absent | Score |",
             "|---|---:|---:|---:|---:|---:|---:|"]
    for name, c in list(summary["fields"].items()) + [("**pooled**", summary["pooled"])]:
        lines.append(f"| {name} | {c['correct']} | {c['wrong']} | {c['missing']} | {c['extra']} | {c['absent']} "
                     f"| {scoring.fmt(c['score'])} |")
    lines += ["", "## Wrong or extra non-null predictions marked High", "",
              "| Report | Field | Value | Expected | Actual |", "|---|---|---|---|---|"]
    for e in summary["high_confidence_errors"]:
        lines.append(f"| {e['report']} | {e['field']} | {e['where']} | `{json.dumps(e['expected'])}` "
                     f"| `{json.dumps(e['actual'])}` |")
    if not summary["high_confidence_errors"]:
        lines.append("| none | | | | |")
    return "\n".join(lines) + "\n"


def overall(summaries: list[dict], out: Path) -> tuple[str, bool]:
    pooled = [s["pooled"] for s in summaries]
    scores = [p["score"] for p in pooled]
    lines = ["# Extraction eval: all runs", "",
             f"Runs: {len(summaries)}. Reports per run: 10. Endpoint: real POST /extract, supplied extractor.", "",
             "| Field | " + " | ".join(f"run-{i + 1}" for i in range(len(summaries))) + " | Min | Max |",
             "|---|" + "---:|" * (len(summaries) + 2)]
    for name in scoring.FIELDS:
        values = [s["fields"][name]["score"] for s in summaries]
        known = [v for v in values if v is not None]
        lines.append(f"| {name} | " + " | ".join(scoring.fmt(v) for v in values)
                     + f" | {scoring.fmt(min(known) if known else None)} | {scoring.fmt(max(known) if known else None)} |")
    lines.append("| **pooled** | " + " | ".join(scoring.fmt(v) for v in scores)
                 + f" | {scoring.fmt(min(scores))} | {scoring.fmt(max(scores))} |")
    lines += ["", "Pooled counts per run (correct / wrong / missing / extra / both absent):", ""]
    for i, p in enumerate(pooled):
        lines.append(f"- run-{i + 1}: {p['correct']} / {p['wrong']} / {p['missing']} / {p['extra']} / {p['absent']}")

    failures = []
    for i, s in enumerate(summaries):
        if s["pooled"]["correct"] < GATE_MIN_POOLED_CORRECT:
            failures.append(f"run-{i + 1}: pooled correct {s['pooled']['correct']} < {GATE_MIN_POOLED_CORRECT}")
        wrong_extra = s["pooled"]["wrong"] + s["pooled"]["extra"]
        if wrong_extra > GATE_MAX_WRONG_PLUS_EXTRA:
            failures.append(f"run-{i + 1}: wrong + extra {wrong_extra} > {GATE_MAX_WRONG_PLUS_EXTRA}")
        if len(s["high_confidence_errors"]) > GATE_MAX_HIGH_CONFIDENCE_ERRORS:
            failures.append(f"run-{i + 1}: {len(s['high_confidence_errors'])} High-confidence errors "
                            f"> {GATE_MAX_HIGH_CONFIDENCE_ERRORS}")
        for dev in s["deviations"]:
            if tuple(dev) not in KNOWN_DEVIATIONS:
                failures.append(f"run-{i + 1}: unexpected {dev[3]} value: {dev[0]} {dev[1]} {dev[2] or ''}".rstrip())
    lines += ["", "## Stable CI gate", "",
              "- every run: each non-correct value is one of the 5 known deviations "
              "(3 deterministic errors, 2 random `serious` misses; see docs/EVAL.md)",
              f"- every run: pooled correct >= {GATE_MIN_POOLED_CORRECT}",
              f"- every run: wrong + extra <= {GATE_MAX_WRONG_PLUS_EXTRA}",
              f"- every run: High-confidence wrong/extra values <= {GATE_MAX_HIGH_CONFIDENCE_ERRORS}",
              f"- result: {'PASS' if not failures else 'FAIL'}"] + [f"  - {f}" for f in failures]
    lines += ["", "Per-run detail: `run-N/summary.md`, scored values `run-N/per-report.json`, "
              "raw extractor output `run-N/raw/doc-NN.json`."]
    text = "\n".join(lines) + "\n"
    (out / "summary.md").write_text(text, encoding="utf-8")
    (out / "summary.json").write_text(json.dumps({"runs": summaries, "gate_failures": failures}, indent=2),
                                      encoding="utf-8")
    return text, not failures


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", help="base URL of a running MiniCase; default starts an isolated one")
    parser.add_argument("--runs", type=int, default=3)
    parser.add_argument("--out", type=Path, default=ROOT / "reports" / "run" / "eval")
    args = parser.parse_args()

    service = None
    try:
        docs = sorted((ROOT / "documents").glob("doc-*.txt"))
        labels = {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in sorted((ROOT / "expected").glob("doc-*.json"))}
        if len(docs) != 10 or set(labels) != {d.stem for d in docs}:
            raise RuntimeError(f"expected 10 documents with labels, found {len(docs)} / {len(labels)}")
        url = args.url
        if not url:
            tmp = Path(tempfile.mkdtemp(prefix="minicase-eval-"))
            service = Service(tmp / "minicase.db", args.out / "service.log").start()
            url = service.url
        api = Api(url)
        summaries = [run_once(api, docs, labels, args.out / f"run-{i + 1}") for i in range(args.runs)]
        text, ok = overall(summaries, args.out)
        print(text)
        return 0 if ok else 1
    except Exception:  # a broken evaluator must never look like a pass
        traceback.print_exc()
        return 2
    finally:
        if service:
            service.stop()


if __name__ == "__main__":
    sys.exit(main())
