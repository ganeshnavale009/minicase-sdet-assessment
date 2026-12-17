"""Reads the field catalog and its codelists."""

import json
import os
from functools import lru_cache
from pathlib import Path

DEFAULT_CATALOG = Path(__file__).resolve().parents[2] / "catalog.json"


@lru_cache
def load_catalog() -> dict:
    path = Path(os.environ.get("MINICASE_CATALOG", DEFAULT_CATALOG))
    return json.loads(path.read_text(encoding="utf-8"))


def field_rules(name: str) -> dict:
    return load_catalog()["fields"][name].get("rules", {})


def event_rules(name: str) -> dict:
    return load_catalog()["fields"]["events"]["items"][name].get("rules", {})


def codelist(name: str) -> list[dict]:
    return load_catalog()["codelists"][name]


def codelist_ids(name: str) -> set[int]:
    return {entry["id"] for entry in codelist(name)}


def label_for(name: str, code_id: int) -> str | None:
    return next((e["label"] for e in codelist(name) if e["id"] == code_id), None)


def id_for(name: str, label: str) -> int | None:
    return next((e["id"] for e in codelist(name) if e["label"].lower() == label.lower()), None)
