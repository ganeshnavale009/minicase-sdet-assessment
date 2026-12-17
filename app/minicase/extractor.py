"""The MiniCase "AI" reader.

It reads a free-text safety report and returns each field with a confidence.
It behaves like a language model: two runs on the same text can differ.
"""

import random
import re
from datetime import date, datetime

from . import catalog

HIGH, LOW = "High", "Low"

RECEIPT_KEYS = r"receipt date|date of receipt|date received|received"
REPORTER_KEYS = r"reporter type|reported by|reporter|source"
AGE_KEYS = r"patient age|age"
EVENT_HEADERS = r"adverse events?|events|reactions"

REPORTER_SYNONYMS = {
    "gp": "Physician",
    "doctor": "Physician",
    "nurse": "Other Health Professional",
    "patient": "Consumer",
}

TEXT_DATE_FORMATS = ["%d %B %Y", "%B %d, %Y", "%d %b %Y", "%b %d, %Y"]


def extract(text: str) -> dict:
    lines = [line.strip() for line in text.splitlines()]
    return {
        "fields": {
            "receipt_date": _receipt_date(lines),
            "reporter_type": _reporter_type(lines, text),
            "patient_age": _patient_age(lines, text),
            "events": _events(lines),
        }
    }


def _value(found, confidence: str) -> dict:
    return {"value": found, "confidence": confidence}


def _keyed(lines: list[str], keys: str) -> str | None:
    pattern = re.compile(rf"^(?:{keys})\s*:\s*(.+)$", re.IGNORECASE)
    for line in lines:
        match = pattern.match(line)
        if match:
            return match.group(1).strip()
    return None


def parse_date(raw: str) -> tuple[date | None, str]:
    raw = raw.strip().rstrip(".")
    try:
        return date.fromisoformat(raw), HIGH
    except ValueError:
        pass
    for fmt in TEXT_DATE_FORMATS:
        try:
            return datetime.strptime(raw, fmt).date(), HIGH
        except ValueError:
            continue
    if re.fullmatch(r"\d{1,2}/\d{1,2}/\d{4}", raw):
        try:
            return datetime.strptime(raw, "%m/%d/%Y").date(), HIGH
        except ValueError:
            try:
                return datetime.strptime(raw, "%d/%m/%Y").date(), LOW
            except ValueError:
                pass
    return None, LOW


def _receipt_date(lines: list[str]) -> dict:
    raw = _keyed(lines, RECEIPT_KEYS)
    if raw is None:
        return _value(None, LOW)
    found, confidence = parse_date(raw)
    return _value(found.isoformat() if found else None, confidence)


def _reporter_type(lines: list[str], text: str) -> dict:
    raw = _keyed(lines, REPORTER_KEYS)
    if raw is None:
        match = re.search(r"\bI am an? (nurse|pharmacist|physician|doctor|gp|lawyer)\b", text, re.IGNORECASE)
        raw = match.group(1) if match else None
    if raw is None:
        return {"value": None, "label": None, "confidence": LOW}

    code_id = catalog.id_for("reporter_types", raw)
    confidence = HIGH
    if code_id is None:
        synonym = REPORTER_SYNONYMS.get(raw.lower())
        code_id = catalog.id_for("reporter_types", synonym) if synonym else None
        confidence = LOW
    label = catalog.label_for("reporter_types", code_id) if code_id else None
    return {"value": code_id, "label": label, "confidence": confidence}


def _patient_age(lines: list[str], text: str) -> dict:
    raw = _keyed(lines, AGE_KEYS)
    if raw is not None:
        match = re.match(r"(\d+)", raw)
        return _value(int(match.group(1)), HIGH) if match else _value(None, LOW)
    match = re.search(r"\b(\d+)-year-old\b", text)
    return _value(int(match.group(1)), HIGH) if match else _value(None, LOW)


def _events(lines: list[str]) -> list[dict]:
    header = re.compile(rf"^(?:{EVENT_HEADERS})\s*:?\s*$", re.IGNORECASE)
    item = re.compile(r"^(?:[-*]|\d+\.)\s+(.+)$")
    events, inside = [], False
    for line in lines:
        if header.match(line):
            inside = True
            continue
        if not inside:
            continue
        match = item.match(line)
        if match:
            events.append(_event(match.group(1)))
        elif line:
            inside = False
    # The language model does not keep the document order.
    random.shuffle(events)
    return events


def _event(raw: str) -> dict:
    parts = [p.strip() for p in re.split(r"\s+—\s+|;|\|", raw) if p.strip()]
    term, details = parts[0], parts[1:]

    serious = _value(None, LOW)
    onset = _value(None, LOW)
    for part in details:
        flag = re.match(r"serious\s*:\s*(yes|no)$", part, re.IGNORECASE)
        if flag:
            serious = _value(flag.group(1).lower() == "yes", HIGH)
            continue
        when = re.match(r"(?:onset|started|from)\s*:?\s*(.+)$", part, re.IGNORECASE)
        if when:
            found, confidence = parse_date(when.group(1))
            onset = _value(found.isoformat() if found else None, confidence)
            continue
        if serious["value"] is None and re.search(r"hospitali[sz]ed|admitted", part, re.IGNORECASE):
            # Seriousness is implicit here, and the model is not stable on it.
            serious = _value(random.choice([True, None]), LOW)

    return {"term": _value(term, HIGH), "serious": serious, "onset_date": onset}
