# MiniCase

## Submission: test suite for MiniCase

| What | Where |
|---|---|
| Risk map (4 risks, results, main gap and proposed check) | [docs/RISK_MAP.md](docs/RISK_MAP.md) |
| Defect evidence (D1: requirement, impact, commits, before/after) | [docs/DEFECT-D1.md](docs/DEFECT-D1.md), [reports/defect/](reports/defect/) |
| All findings with impact and status | [docs/FINDINGS.md](docs/FINDINGS.md) |
| Eval method, range, threshold | [docs/EVAL.md](docs/EVAL.md) |
| Eval summaries: all runs / run 1 / run 2 / run 3 | [all](reports/eval/summary.md) · [run-1](reports/eval/run-1/summary.md) · [run-2](reports/eval/run-2/summary.md) · [run-3](reports/eval/run-3/summary.md) |
| CI workflow | [.github/workflows/checks.yml](.github/workflows/checks.yml) |

### Prerequisites

- Python 3.12. Verified locally with 3.12.10 on Windows 11. The CI target is `ubuntu-latest` with 3.12
  (see "Only verified locally" below).
- About 200 MB for Playwright Chromium. Docker is not needed.

### Setup

```sh
python3.12 -m venv .venv
source .venv/bin/activate              # Windows PowerShell: .venv\Scripts\Activate.ps1
python -m pip install -r requirements-test.txt
python -m playwright install chromium  # Linux CI: --with-deps chromium
```

### One command

```sh
python scripts/run_checks.py
```

It starts an isolated MiniCase (a new SQLite file in a fresh temp directory, a free port, no
`/test-api/reset`), runs every check against it, stops it, and writes:

| Output | Content |
|---|---|
| `reports/run/SUMMARY.md` | Gate table plus eval summary |
| `reports/run/junit.xml`, `reports/run/pytest.txt` | Every test outcome |
| `reports/run/test-results/` | Playwright trace and screenshot of any failing browser test |
| `reports/run/eval/` | 3 eval runs: summaries, per-report scored values, raw `/extract` output |
| `reports/run/service.log` | Server log |

CI runs the same command on every push and pull request. It publishes `SUMMARY.md` to the job
summary and uploads `reports/run/` as the `minicase-evidence-N` artifact, whether the run passes or fails.

Expected result on the submitted commit: `78 tests: 71 passed, 7 xfailed` (strict, linked to D2–D5, D7),
eval gate PASS, exit 0.

Single parts:
`python -m pytest tests/api` (starts its own service), `python -m pytest tests/browser`,
`python -m pytest tests/eval` (no service), `python scripts/run_eval.py --out reports/run/eval`.

### Gates: what makes the build fail

| Gate | Fails (nonzero exit) when |
|---|---|
| Protected inputs (CI step) | `catalog.json`, `openapi.yaml`, `documents/`, `expected/` or `extractor.py` differ from the baseline commit |
| Service start | `/health` is not 200 within 30 s, or the server exits during start-up (exit 3) |
| pytest | Any failed assertion or error. Also any **XPASS**: known-defect tests are `xfail(strict=True)`, so fixing D2–D5/D7 without removing the marker fails the build |
| Eval: evaluator | Any `/extract` call that is not 200 or breaks the `Extraction` schema, a missing document or label, or any crash (exit 2) |
| Eval: stable gate | In any of the 3 runs, any value that is not correct and is not one of the 5 known deviations (3 deterministic errors, 2 random `serious` misses). Also: pooled correct < 81 of 86, wrong + extra > 3, or more than 3 High-confidence wrong or extra values (exit 1). See [EVAL.md](docs/EVAL.md#what-varies-and-the-ci-gate) |
| Eval: scoring logic | `tests/eval/` fails (deterministic, synthetic fixtures) |

The suite uses no sleeps, retries, shared resets or parallel workers. Waits use Playwright's
`expect` and a health poll at start-up.

Checked by hand: with the D1 fix reverted, `run_checks.py` exits 1 with exactly the 3 D1 failures.
With D2 fixed temporarily, the strict xfail XPASSes and pytest exits 1.

### What the tests cover

| Area | Files |
|---|---|
| Browser workflow | `tests/browser/test_review_workflow.py`: BW1 create from `documents/doc-01.txt` through the page; BW2 edit a scalar; BW3 add an event; BW4 delete an event. Each one reloads, reopens, asserts the page, reads the API, and checks untouched values and siblings by `record_id`. BW5 (`test_d1_edit_with_delete.py`) covers D1 in the page |
| Contract | `tests/api/test_contract.py`, plus every `assert_contract` call in the other API tests. Status, content type and schema are validated against `openapi.yaml` for: health 200; codelists 200/404; extract 200/422 (403 in roles); cases list 200/401; create 201 (403, 422 in roles and rules); case get 200/404; patch 200/404/422 (403 in roles); seed 201/403. `/test-api/reset` is never called (it would wipe the shared instance) |
| Rules / boundaries | `tests/api/test_rules.py`: term 255 accepted / 256 rejected; age 0, 119 accepted, -1, 121 rejected, 120 (D4); receipt today / tomorrow; onset exactly 10 years before receipt / one day earlier; rejected edit keeps data; POST /cases draft rule |
| Roles | `tests/api/test_roles.py`: 401 without a valid token; Reader can read; Reader denied extract, create and seed; Reader PATCH (D2) |
| Storage | `tests/api/test_storage.py`: SQLite opened read-only (`mode=ro`) and compared with a fresh API read for a scalar and an event change |
| Defect D1 | `tests/api/test_d1_event_edit_with_delete.py`: 2 regression tests and 2 tests of nearby behaviour |
| Eval | `tests/eval/`, `scripts/run_eval.py` |

Each test creates its own records (seeded through `POST /test-api/seed` or the page), with unique
terms, and asserts only on those records. One exception is the "creates no case" checks for
rejected requests. They compare the set of all case IDs before and after, so they rely on the suite
running serially, which it does (no parallel workers; see D11).

### Ambiguities and the assumption tested

| Ambiguity | Assumption | Where tested |
|---|---|---|
| Should `POST /cases` validate? openapi lists 422; the code does not validate | The brief decides: nulls are allowed, invalid supplied values return 422 and create no case | `test_rules.py` (D5) |
| `patient_age` max: code uses `>= 120` | catalog "0 to 120 inclusive" and openapi `maximum: 120` decide | D4 |
| Which roles may PATCH | openapi "reviewer only" + README "Read only" decide | D2 |
| "Not in future": whose clock | The server's local date. Tests and server share one machine, so "today" is the same date for both | `test_receipt_date_today_is_accepted_and_tomorrow_rejected` |
| Onset rule at a leap day | `2016-03-01` is the earliest accepted date for receipt `2026-03-01` | `test_onset_date_ten_years_before_receipt_*` |
| Both-absent pairs and unmatched events in the eval | Rules in [EVAL.md](docs/EVAL.md#matching-and-counting-rules) | `tests/eval/test_scoring.py` |
| Reporter type in storage is TEXT (label or digits) | Compared with the API as an integer ID | `test_storage.py` |

### Local and CI verification

Every command above was run locally on Windows 11 with Python 3.12.10.

GitHub Actions (`ubuntu-latest`, Python 3.12) passed on commit `713746f6543ba3c9c51a80be4e870e3e31a85b10`:
[run 49999859403](https://github.com/ganeshnavale009/minicase-sdet-assessment/actions/runs/49999859403).
That run reported 78 tests (71 passed, 0 failed, 0 errors, 7 strict xfailed), the eval gate passed
(pooled 0.9535, 0.9535, 0.9419), and it produced the `minicase-evidence-1` artifact. Later commits
only change this README; their runs are listed on the repository's Actions tab.

No part of the submission is verified only locally.

### Unfinished work and next check

- **Next check to add first:** null seriousness must not be saved as "not serious" by an unrelated
  edit (D8). The assertion is in [RISK_MAP.md](docs/RISK_MAP.md#most-consequential-remaining-gap).
- Not automated: D6, D9, D10, D11 (reproduced once by hand; see FINDINGS).
- Backend coverage was not measured. It is optional and earns no points.

### Time and AI use

- **Approximate active time:** about 1.5 hours, including requirement review, AI-assisted
  implementation guidance, manual defect reproduction, fix verification, and GitHub Actions validation.
- **AI use:** I used Kiro (an AI coding assistant) to read the starter, propose the plan, and write
  the tests, harness, eval scorer, CI workflow and these documents under my direction. I reviewed
  each step and the evidence it produced.
- **Independent check:** I reproduced D1 by hand in the browser, separately from the automated tests.
  I ran two copies side by side, each with a fresh database: the unmodified starter (tag `baseline`)
  and the fixed `main`. In each copy I created a case from `documents/doc-01.txt` through the page,
  deleted the "Blurred vision" event, edited the remaining event's Reported Term, then saved and
  refreshed. On the baseline I also ticked the Serious checkbox; after saving and refreshing, the
  edited event values were lost. On the fixed version I unticked the Serious checkbox; after saving
  and refreshing, the edited term and the Serious checkbox state persisted. This check covered the
  page only; I did not separately inspect the API responses by hand.

---

Read **MiniCase-SDET-Exercise.pdf** in this directory for the assignment and scoring. MiniCase is a local web app for reviewing fictional drug-safety reports. Its extractor runs locally with no model account or API key.

## Run the starter

Run commands from the directory containing this README. Use either setup below. The review page is at http://127.0.0.1:8000/ and the health check is at http://127.0.0.1:8000/health. Both methods use `data/minicase.db` in this directory by default.

**Docker Compose**

```sh
docker compose up --build
```

Stop with Ctrl+C. To remove the exercise container and network after stopping, run `docker compose down`. The SQLite file lives in the host-side `data/` directory.

**Local Python** (Python 3.12 is the verified version)

```sh
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r app/requirements.txt
python -m uvicorn minicase.main:app --app-dir app --host 127.0.0.1 --port 8000
```

On Windows, use `py -3.12 -m venv .venv` and activate with `.venv\Scripts\Activate.ps1` in PowerShell. Continue with the same pip and Uvicorn commands. To select a separate SQLite file, set `MINICASE_DB` to its absolute path before starting the local server.

## Explore the workflow

1. Open the review page as Reviewer. Paste the contents of `documents/doc-01.txt`, select **Extract**, then **Create case**.
2. Read the case ID. Edit a field, select **Save**, reload and reopen the case. Events can be added and removed in the editor.
3. Compare the result with a fresh API read. To inspect storage, open the host file read-only from the starter directory, for example `sqlite3 "file:data/minicase.db?mode=ro"`.

The API uses `Authorization: Bearer <token>` for the operations in `openapi.yaml` except `GET /health`. The public web page includes the two fictional demo tokens in its role selector.

| Role | Sandbox token | Intended access |
| --- | --- | --- |
| Reviewer | `reviewer-token-7f3a` | Read and write |
| Reader | `reader-token-2c9d` | Read only |

| Resource | Purpose |
| --- | --- |
| `openapi.yaml` | Versioned HTTP contract. Interactive generated docs are at `/docs`. |
| `catalog.json` | Field meanings, limits, required values and code IDs. |
| `documents/`, `expected/` | Ten synthetic input reports and independently supplied reference values. |
| `app/`, `web/` | FastAPI service, local extractor and browser UI. |
| `tests/`, `pyproject.toml` | The submitted test suite and its pytest settings (empty in the starter). |
| `POST /test-api/seed` | Set up an independently identifiable valid case; returns the generated case and IDs. |
| `POST /test-api/reset` | Clears the **whole** instance. Use only on a disposable instance you own, outside concurrent tests. |

The exact setup and verification commands for this submission are in [Setup](#setup) and [One command](#one-command) above.
