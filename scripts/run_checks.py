"""One command for every required check.

    python scripts/run_checks.py

1. Starts an isolated MiniCase: a new SQLite file in a fresh temp directory and a free port.
2. Runs pytest (API, storage, roles, browser workflow, D1 regression, scorer/gate unit tests)
   against that service. Results: reports/run/junit.xml and reports/run/pytest.txt.
3. Runs the extraction eval (10 reports x 3 runs through the real POST /extract).
   Results: reports/run/eval/.
4. Writes reports/run/SUMMARY.md and exits nonzero if any gate failed.

Gates: pytest exit != 0 (failed assertion, error, or strict-xfail XPASS); eval exit 1 (stable
bound missed) or 2 (evaluator broken); the service failing to start.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from testkit.server import Service  # noqa: E402

OUT = ROOT / "reports" / "run"


def tee(cmd: list[str], log: Path, env: dict) -> int:
    with open(log, "w", encoding="utf-8") as fh:
        proc = subprocess.Popen(cmd, cwd=ROOT, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                text=True, encoding="utf-8", errors="replace")
        for line in proc.stdout:
            sys.stdout.write(line)
            fh.write(line)
        return proc.wait()


def junit_counts(path: Path) -> str:
    if not path.exists():
        return "no junit.xml produced"
    suite = ET.parse(path).getroot()
    suite = suite if suite.tag == "testsuite" else suite.find("testsuite")
    a = {k: int(suite.get(k, 0)) for k in ("tests", "failures", "errors", "skipped")}
    return (f"{a['tests']} tests: {a['tests'] - a['failures'] - a['errors'] - a['skipped']} passed, "
            f"{a['failures']} failed, {a['errors']} errors, {a['skipped']} skipped/xfailed")


def main() -> int:
    if OUT.exists():
        shutil.rmtree(OUT)
    OUT.mkdir(parents=True)
    tmp = Path(tempfile.mkdtemp(prefix="minicase-run-"))
    db = tmp / "minicase.db"

    service = Service(db, OUT / "service.log")
    try:
        service.start()
    except Exception as exc:  # noqa: BLE001
        (OUT / "SUMMARY.md").write_text(f"# MiniCase checks\n\nFAIL: service did not start: {exc}\n", encoding="utf-8")
        print(exc, file=sys.stderr)
        return 3

    env = dict(os.environ, MINICASE_URL=service.url, MINICASE_TEST_DB=str(db))
    try:
        pytest_rc = tee([sys.executable, "-m", "pytest", "-p", "no:cacheprovider", "--browser", "chromium",
                         f"--junitxml={OUT / 'junit.xml'}", "--output", str(OUT / "test-results"),
                         "--tracing", "retain-on-failure", "--screenshot", "only-on-failure"],
                        OUT / "pytest.txt", env)
        eval_rc = tee([sys.executable, str(ROOT / "scripts" / "run_eval.py"), "--url", service.url,
                       "--out", str(OUT / "eval")], OUT / "eval.txt", env)
    finally:
        service.stop()
        shutil.rmtree(tmp, ignore_errors=True)

    gates = [
        ("pytest (API, storage, roles, browser, D1 regression, scorer)", pytest_rc, junit_counts(OUT / "junit.xml")),
        ("extraction eval stable gate", eval_rc,
         {0: "bound met", 1: "stable bound missed", 2: "evaluator broken"}.get(eval_rc, f"exit {eval_rc}")),
    ]
    lines = ["# MiniCase checks", "", "| Gate | Result | Detail |", "|---|---|---|"]
    lines += [f"| {name} | {'PASS' if rc == 0 else 'FAIL'} (exit {rc}) | {detail} |" for name, rc, detail in gates]
    eval_summary = OUT / "eval" / "summary.md"
    if eval_summary.exists():
        lines += ["", eval_summary.read_text(encoding="utf-8")]
    (OUT / "SUMMARY.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines[:2 + 2 + len(gates)]))
    return 0 if all(rc == 0 for _, rc, _ in gates) else 1


if __name__ == "__main__":
    sys.exit(main())
