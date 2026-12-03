"""Pydantic request and response schemas for the shared calendar API."""

from __future__ import annotations

from datetime import datetime
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, Field, field_validator, model_validator


def _require_aware_datetime(value: datetime) -> datetime:
    """Ensure a datetime includes a timezone offset."""
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("Datetime must include a timezone offset (ISO 8601)")
    return value


def _validate_iana_timezone(value: str) -> str:
    """Validate that a string is a recognized IANA timezone name."""
    try:
        ZoneInfo(value)
    except (ZoneInfoNotFoundError, ValueError) as exc:
        raise ValueError(f"Invalid IANA timezone: {value}") from exc
    return value


class EventCreate(BaseModel):
    """Payload to create a new shared calendar event."""

    title: str = Field(..., min_length=1, max_length=500)
    start: datetime
    end: datetime
    timezone: str = Field(..., min_length=1)
    description: str | None = ""

    @field_validator("start", "end")
    @classmethod
    def check_aware(cls, value: datetime) -> datetime:
        return _require_aware_datetime(value)

    @field_validator("timezone")
    @classmethod
    def check_timezone(cls, value: str) -> str:
        return _validate_iana_timezone(value)

    @model_validator(mode="after")
    def check_order(self) -> EventCreate:
        if self.end <= self.start:
            raise ValueError("end must be strictly after start")
        return self


class EventUpdate(BaseModel):
    """Payload to partially update an existing shared calendar event."""

    title: str | None = Field(default=None, min_length=1, max_length=500)
    start: datetime | None = None
    end: datetime | None = None
    timezone: str | None = None
    description: str | None = None

    @field_validator("start", "end")
    @classmethod
    def check_aware(cls, value: datetime | None) -> datetime | None:
        if value is not None:
            return _require_aware_datetime(value)
        return value

    @field_validator("timezone")
    @classmethod
    def check_timezone(cls, value: str | None) -> str | None:
        if value is not None:
            return _validate_iana_timezone(value)
        return value

    @model_validator(mode="after")
    def check_order_if_both_set(self) -> EventUpdate:
        if self.start is not None and self.end is not None and self.end <= self.start:
            raise ValueError("end must be strictly after start")
        return self


class EventOut(BaseModel):
    """Normalized calendar event returned by the API."""

    id: str
    title: str
    start: datetime
    end: datetime
    timezone: str | None = None
    description: str = ""
    creator: str = ""
    created_at: datetime | None = None


class ConflictItem(BaseModel):
    """Summary of an existing event that conflicts with a requested time range."""

    id: str | None = None
    title: str
    creator: str
    start: datetime
    end: datetime


class SlotItem(BaseModel):
    """A suggested free time slot."""

    start: datetime
    end: datetime


class ConflictResponse(BaseModel):
    """HTTP 409 payload returned when an event creation or update conflicts."""

    conflict: bool = True
    conflicts: list[ConflictItem]
    suggestions: list[SlotItem]


class AvailabilityResponse(BaseModel):
    """Response payload for GET /availability."""

    date: str
    timezone: str
    duration_minutes: int
    slots: list[SlotItem]
    fewer_than_two: bool
