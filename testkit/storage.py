"""Read-only access to the service's actual SQLite file."""

from __future__ import annotations

import sqlite3
from pathlib import Path


def connect_read_only(db_path: Path) -> sqlite3.Connection:
    uri = Path(db_path).resolve().as_uri() + "?mode=ro"
    conn = sqlite3.connect(uri, uri=True)
    conn.row_factory = sqlite3.Row
    return conn


def stored_case(conn: sqlite3.Connection, case_id: str) -> dict:
    row = conn.execute("SELECT * FROM cases WHERE case_id = ?", (case_id,)).fetchone()
    assert row is not None, f"{case_id} is not in the database"
    return dict(row)


def stored_events(conn: sqlite3.Connection, case_id: str) -> dict[int, dict]:
    rows = conn.execute("SELECT * FROM events WHERE case_id = ? ORDER BY record_id", (case_id,)).fetchall()
    return {r["record_id"]: dict(r) for r in rows}
