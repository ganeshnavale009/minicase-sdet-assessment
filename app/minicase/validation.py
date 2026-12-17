"""Checks the catalog rules. Every function returns a list of field errors."""

from datetime import date

from . import catalog


def _err(field: str, message: str) -> dict:
    return {"field": field, "message": message}


def check_case(receipt_date: date | None, reporter_type: int | None, patient_age: int | None) -> list[dict]:
    errors = []
    if receipt_date is None:
        errors.append(_err("receipt_date", "is required"))
    elif catalog.field_rules("receipt_date").get("not_in_future") and receipt_date > date.today():
        errors.append(_err("receipt_date", "must not be in the future"))

    if reporter_type is None:
        errors.append(_err("reporter_type", "is required"))
    elif reporter_type not in catalog.codelist_ids("reporter_types"):
        errors.append(_err("reporter_type", f"unknown codelist ID {reporter_type}"))

    if patient_age is not None:
        rules = catalog.field_rules("patient_age")
        if patient_age < rules["min"] or patient_age >= rules["max"]:
            errors.append(_err("patient_age", f"must be between {rules['min']} and {rules['max']}"))
    return errors


def check_event(index: int, term: str | None, serious: bool | None, onset_date: date | None,
                receipt_date: date | None) -> list[dict]:
    prefix = f"events[{index}]"
    errors = []
    max_length = catalog.event_rules("term")["max_length"]
    if not term or not term.strip():
        errors.append(_err(f"{prefix}.term", "is required"))
    elif len(term) > max_length:
        errors.append(_err(f"{prefix}.term", f"must be at most {max_length} characters"))

    if serious is None:
        errors.append(_err(f"{prefix}.serious", "is required"))

    years = catalog.event_rules("onset_date").get("not_before_receipt_date_minus_years")
    if onset_date is not None and receipt_date is not None and years:
        earliest = _minus_years(receipt_date, years)
        if onset_date < earliest:
            errors.append(_err(f"{prefix}.onset_date", f"must not be before {earliest.isoformat()}"))
    return errors


def _minus_years(day: date, years: int) -> date:
    try:
        return day.replace(year=day.year - years)
    except ValueError:
        return day.replace(year=day.year - years, day=28)
