"""SQLite storage."""

import os
import sqlite3
from pathlib import Path

DEFAULT_DB = Path(__file__).resolve().parents[2] / "data" / "minicase.db"

SCHEMA = """
CREATE TABLE IF NOT EXISTS cases (
    case_id       TEXT PRIMARY KEY,
    receipt_date  TEXT,
    reporter_type TEXT,
    patient_age   INTEGER,
    confidence    TEXT NOT NULL DEFAULT '{}',
    created_at    TEXT NOT NULL,
    updated_at    TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS events (
    record_id  INTEGER PRIMARY KEY AUTOINCREMENT,
    case_id    TEXT NOT NULL REFERENCES cases(case_id) ON DELETE CASCADE,
    term       TEXT,
    serious    INTEGER,
    onset_date TEXT,
    confidence TEXT NOT NULL DEFAULT '{}'
);
"""


def db_path() -> Path:
    return Path(os.environ.get("MINICASE_DB", DEFAULT_DB))


def connect() -> sqlite3.Connection:
    path = db_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db() -> None:
    with connect() as conn:
        conn.executescript(SCHEMA)


def reset_db() -> None:
    with connect() as conn:
        conn.executescript("DELETE FROM events; DELETE FROM cases; DELETE FROM sqlite_sequence;")
