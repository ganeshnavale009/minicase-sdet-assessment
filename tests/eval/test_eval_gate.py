"""Deterministic tests of the eval gate and its exit codes (synthetic summaries, no extractor)."""

import importlib.util
import subprocess
import sys

from testkit.server import ROOT, free_port

spec = importlib.util.spec_from_file_location("run_eval", ROOT / "scripts" / "run_eval.py")
run_eval = importlib.util.module_from_spec(spec)
spec.loader.exec_module(run_eval)


def summary(correct, high_errors=3, wrong=3):
    fields = {f: {"correct": 0, "wrong": 0, "missing": 0, "extra": 0, "absent": 0, "score": None}
              for f in run_eval.scoring.FIELDS}
    pooled = {"correct": correct, "wrong": wrong, "missing": 86 - wrong - correct, "extra": 0, "absent": 1,
              "score": correct / 86}
    return {"fields": fields, "pooled": pooled, "high_confidence_errors": [{}] * high_errors}


def test_gate_passes_at_worst_case_of_known_randomness(tmp_path):
    _, ok = run_eval.overall([summary(83), summary(82), summary(81)], tmp_path)
    assert ok


def test_gate_fails_below_bound(tmp_path):
    text, ok = run_eval.overall([summary(83), summary(80), summary(83)], tmp_path)
    assert not ok and "run-2: pooled correct 80 < 81" in text


def test_gate_fails_on_one_new_wrong_value_even_when_pooled_bound_is_met(tmp_path):
    text, ok = run_eval.overall([summary(83), summary(82, wrong=4), summary(83)], tmp_path)
    assert not ok and "run-2: wrong + extra 4 > 3" in text


def test_gate_fails_on_a_new_high_confidence_error(tmp_path):
    text, ok = run_eval.overall([summary(83), summary(83, high_errors=4), summary(83)], tmp_path)
    assert not ok and "run-2: 4 High-confidence errors > 3" in text


def test_broken_evaluator_exits_2_when_service_is_unreachable(tmp_path):
    url = f"http://127.0.0.1:{free_port()}"  # nothing listens here
    done = subprocess.run([sys.executable, str(ROOT / "scripts" / "run_eval.py"), "--url", url, "--runs", "1",
                           "--out", str(tmp_path)], capture_output=True, text=True, timeout=60)
    assert done.returncode == 2, done.stdout + done.stderr
