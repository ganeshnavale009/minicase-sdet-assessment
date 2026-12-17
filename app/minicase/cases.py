"""Case storage and updates."""

import json
import sqlite3
from datetime import date, datetime, timezone

from . import catalog, validation
from .errors import ApiError, FieldErrors
from .models import CasePatch, EventIn, SeedCase

REVIEWED = "Reviewed"


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _next_case_id(conn: sqlite3.Connection) -> str:
    count = conn.execute("SELECT COUNT(*) FROM cases").fetchone()[0]
    return f"MC-{count + 1:04d}"


def _iso(day: date | None) -> str | None:
    return day.isoformat() if day else None


def _reporter_id(stored: str | None) -> int | None:
    if stored is None:
        return None
    if stored.isdigit():
        return int(stored)
    return catalog.id_for("reporter_types", stored)


# ---------- read ----------

def list_cases(conn: sqlite3.Connection) -> list[dict]:
    rows = conn.execute(
        "SELECT c.case_id, c.receipt_date, c.reporter_type, "
        "(SELECT COUNT(*) FROM events e WHERE e.case_id = c.case_id) AS event_count "
        "FROM cases c ORDER BY c.case_id"
    ).fetchall()
    return [
        {
            "case_id": r["case_id"],
            "receipt_date": r["receipt_date"],
            "reporter_type": _reporter_id(r["reporter_type"]),
            "event_count": r["event_count"],
        }
        for r in rows
    ]


def get_case(conn: sqlite3.Connection, case_id: str) -> dict:
    row = conn.execute("SELECT * FROM cases WHERE case_id = ?", (case_id,)).fetchone()
    if row is None:
        raise ApiError(404, f"Case {case_id} not found")
    events = conn.execute(
        "SELECT * FROM events WHERE case_id = ? ORDER BY record_id", (case_id,)
    ).fetchall()
    return {
        "case_id": row["case_id"],
        "receipt_date": row["receipt_date"],
        "reporter_type": _reporter_id(row["reporter_type"]),
        "patient_age": row["patient_age"],
        "confidence": json.loads(row["confidence"]),
        "events": [
            {
                "record_id": e["record_id"],
                "term": e["term"],
                "serious": None if e["serious"] is None else bool(e["serious"]),
                "onset_date": e["onset_date"],
                "confidence": json.loads(e["confidence"]),
            }
            for e in events
        ],
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


# ---------- create ----------

def _insert_case(conn, receipt_date, reporter_type, patient_age, confidence: dict) -> str:
    case_id = _next_case_id(conn)
    now = _now()
    conn.execute(
        "INSERT INTO cases (case_id, receipt_date, reporter_type, patient_age, confidence, created_at, updated_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        (case_id, receipt_date, reporter_type, patient_age, json.dumps(confidence), now, now),
    )
    return case_id


def _insert_event(conn, case_id, term, serious, onset_date, confidence: dict) -> None:
    conn.execute(
        "INSERT INTO events (case_id, term, serious, onset_date, confidence) VALUES (?, ?, ?, ?, ?)",
        (case_id, term, None if serious is None else int(serious), onset_date, json.dumps(confidence)),
    )


def seed_case(conn: sqlite3.Connection, body: SeedCase) -> str:
    errors = validation.check_case(body.receipt_date, body.reporter_type, body.patient_age)
    for i, ev in enumerate(body.events):
        errors += validation.check_event(i, ev.term, ev.serious, ev.onset_date, body.receipt_date)
    if errors:
        raise FieldErrors(errors)
    case_id = _insert_case(
        conn, _iso(body.receipt_date), str(body.reporter_type), body.patient_age, {}
    )
    for ev in body.events:
        _insert_event(conn, case_id, ev.term, ev.serious, _iso(ev.onset_date), {})
    return case_id


def _plain(field: dict | None):
    """The value of one extracted field, without its confidence."""
    if not field:
        return None
    return field.get("label", field.get("value"))


def _confidence(field: dict | None) -> str | None:
    return field.get("confidence") if field else None


def create_from_extraction(conn: sqlite3.Connection, extraction: dict) -> str:
    fields = extraction.get("fields")
    if not isinstance(fields, dict):
        raise ApiError(422, "extraction.fields is required", "extraction.fields")
    scalar_names = ("receipt_date", "reporter_type", "patient_age")
    confidence = {name: _confidence(fields.get(name)) for name in scalar_names}
    case_id = _insert_case(
        conn,
        _plain(fields.get("receipt_date")),
        _plain(fields.get("reporter_type")),
        _plain(fields.get("patient_age")),
        confidence,
    )
    for ev in fields.get("events") or []:
        _insert_event(
            conn,
            case_id,
            _plain(ev.get("term")),
            _plain(ev.get("serious")),
            _plain(ev.get("onset_date")),
            {name: _confidence(ev.get(name)) for name in ("term", "serious", "onset_date")},
        )
    return case_id


# ---------- update ----------

def update_case(conn: sqlite3.Connection, case_id: str, patch: CasePatch) -> None:
    current = get_case(conn, case_id)
    sent = patch.model_fields_set

    receipt = patch.receipt_date if "receipt_date" in sent else _to_date(current["receipt_date"])
    reporter = patch.reporter_type if "reporter_type" in sent else current["reporter_type"]
    age = patch.patient_age if "patient_age" in sent else current["patient_age"]

    errors = validation.check_case(receipt, reporter, age)
    for i, ev in enumerate(patch.events or []):
        errors += validation.check_event(i, ev.term, ev.serious, ev.onset_date, receipt)
    if errors:
        raise FieldErrors(errors)

    confidence = dict(current["confidence"])
    for name in ("receipt_date", "reporter_type", "patient_age"):
        if name in sent:
            confidence[name] = REVIEWED

    if patch.events is not None or patch.deleted_record_ids:
        _save_events(conn, case_id, current["events"], patch.events or [], patch.deleted_record_ids)
        conn.execute(
            "UPDATE cases SET receipt_date = ?, reporter_type = ?, confidence = ?, updated_at = ? "
            "WHERE case_id = ?",
            (_iso(receipt), str(reporter), json.dumps(confidence), _now(), case_id),
        )
    else:
        conn.execute(
            "UPDATE cases SET receipt_date = ?, reporter_type = ?, patient_age = ?, confidence = ?, "
            "updated_at = ? WHERE case_id = ?",
            (_iso(receipt), str(reporter), age, json.dumps(confidence), _now(), case_id),
        )


def _save_events(conn, case_id: str, existing: list[dict], events: list[EventIn], deleted: list[int]) -> None:
    known = {e["record_id"] for e in existing}
    unknown = [rid for rid in deleted + [e.record_id for e in events if e.record_id] if rid not in known]
    if unknown:
        raise FieldErrors([{"field": "events", "message": f"unknown record_id {rid}"} for rid in unknown])

    updates = [e for e in events if e.record_id is not None]
    if deleted:
        # Keep the stored rows in step with the list the client sent.
        for row, ev in zip(existing, updates):
            _update_event(conn, row["record_id"], ev)
        conn.executemany("DELETE FROM events WHERE record_id = ?", [(rid,) for rid in deleted])
    else:
        for ev in updates:
            _update_event(conn, ev.record_id, ev)

    for ev in events:
        if ev.record_id is None:
            _insert_event(conn, case_id, ev.term, ev.serious, _iso(ev.onset_date),
                          {"term": REVIEWED, "serious": REVIEWED, "onset_date": REVIEWED})


def _update_event(conn, record_id: int, ev: EventIn) -> None:
    conn.execute(
        "UPDATE events SET term = ?, serious = ?, onset_date = ?, confidence = ? WHERE record_id = ?",
        (ev.term, int(ev.serious), _iso(ev.onset_date),
         json.dumps({"term": REVIEWED, "serious": REVIEWED, "onset_date": REVIEWED}), record_id),
    )


def _to_date(value: str | None) -> date | None:
    return date.fromisoformat(value) if value else None
