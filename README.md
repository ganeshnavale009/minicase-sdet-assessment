# MiniCase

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
| `tests/`, `pyproject.toml` | Empty test directory and suggested test dependencies. |
| `POST /test-api/seed` | Set up an independently identifiable valid case; returns the generated case and IDs. |
| `POST /test-api/reset` | Clears the **whole** instance. Use only on a disposable instance you own, outside concurrent tests. |

For Python-based browser testing, one starting point is `python -m pip install pytest pytest-playwright requests pyyaml`, followed by `python -m playwright install chromium`. Add the exact setup and verification commands for your submission here. The starter intentionally contains no candidate tests or workflow.
