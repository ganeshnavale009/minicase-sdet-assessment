"""Request bodies."""

from datetime import date

from pydantic import BaseModel, Field


class EventIn(BaseModel):
    record_id: int | None = None
    term: str | None = None
    serious: bool | None = None
    onset_date: date | None = None


class SeedCase(BaseModel):
    receipt_date: date | None = None
    reporter_type: int | None = None
    patient_age: int | None = None
    events: list[EventIn] = Field(default_factory=list)


class CasePatch(BaseModel):
    receipt_date: date | None = None
    reporter_type: int | None = None
    patient_age: int | None = None
    events: list[EventIn] | None = None
    deleted_record_ids: list[int] = Field(default_factory=list)


class ExtractRequest(BaseModel):
    text: str


class CreateCaseRequest(BaseModel):
    extraction: dict
