"""Google Calendar API client with OAuth2 refresh-token credentials."""

from __future__ import annotations

from datetime import date, datetime, time, timezone
from functools import lru_cache
from threading import Lock
from typing import Any
from zoneinfo import ZoneInfo

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import Resource, build
from googleapiclient.errors import HttpError

from app.config import get_settings
CALENDAR_SCOPES = [
    "https://www.googleapis.com/auth/calendar.events",
    "https://www.googleapis.com/auth/calendar.readonly",
]
GOOGLE_TOKEN_URI = "https://oauth2.googleapis.com/token"


class EventNotFoundError(Exception):
    """Raised when a Google Calendar event ID does not exist."""


_CREDENTIALS_LOCK = Lock()


@lru_cache(maxsize=1)
def _get_credentials() -> Credentials:
    """Create and cache auto-refreshing Google OAuth2 credentials."""
    settings = get_settings()
    if not (
        settings.google_client_id
        and settings.google_client_secret
        and settings.google_refresh_token
    ):
        raise RuntimeError(
            "GOOGLE_CLIENT_ID, GOOGLE_CLIENT_SECRET, and GOOGLE_REFRESH_TOKEN must be set"
        )
    return Credentials(
        token=None,
        refresh_token=settings.google_refresh_token,
        token_uri=GOOGLE_TOKEN_URI,
        client_id=settings.google_client_id,
        client_secret=settings.google_client_secret,
        scopes=CALENDAR_SCOPES,
    )


def _build_credentials() -> Credentials:
    """Return valid Google OAuth2 credentials, refreshing when expired."""
    creds = _get_credentials()
    with _CREDENTIALS_LOCK:
        if not creds.valid and creds.refresh_token:
            creds.refresh(Request())
    return creds


def warm_credentials() -> None:
    """Eagerly validate and refresh Google OAuth2 credentials at startup."""
    _build_credentials()


def get_calendar_service() -> Resource:
    """Construct an authenticated Google Calendar v3 API service."""
    creds = _build_credentials()
    return build("calendar", "v3", credentials=creds, cache_discovery=False)


def _get_calendar_id() -> str:
    settings = get_settings()
    if not settings.shared_calendar_id:
        raise RuntimeError("SHARED_CALENDAR_ID is not configured")
    return settings.shared_calendar_id


def _parse_gcal_boundary(boundary: dict[str, Any], default_tz: str) -> tuple[datetime, str | None]:
    """Parse a Google Calendar start/end object into an aware datetime and timezone."""
    if "dateTime" in boundary:
        raw_dt = boundary["dateTime"]
        if raw_dt.endswith("Z"):
            raw_dt = raw_dt[:-1] + "+00:00"
        dt = datetime.fromisoformat(raw_dt)
        if dt.tzinfo is None or dt.utcoffset() is None:
            tz_name = boundary.get("timeZone") or default_tz
            dt = dt.replace(tzinfo=ZoneInfo(tz_name))
        return dt, boundary.get("timeZone")

    if "date" in boundary:
        d = date.fromisoformat(boundary["date"])
        tz_name = boundary.get("timeZone") or default_tz
        return datetime.combine(d, time(0, 0), tzinfo=ZoneInfo(tz_name)), tz_name

    raise ValueError(f"Unsupported Google Calendar boundary format: {boundary}")


def normalize_google_event(raw: dict[str, Any]) -> dict[str, Any]:
    """Normalize a raw Google Calendar event dict into our internal schema."""
    settings = get_settings()
    start_obj = raw.get("start", {})
    end_obj = raw.get("end", {})
    start_dt, start_tz = _parse_gcal_boundary(start_obj, settings.work_tz)
    end_dt, end_tz = _parse_gcal_boundary(end_obj, settings.work_tz)

    private_props = raw.get("extendedProperties", {}).get("private", {})
    creator = (
        private_props.get("creator")
        or raw.get("creator", {}).get("email")
        or raw.get("organizer", {}).get("email")
        or ""
    )

    return {
        "id": raw["id"],
        "title": raw.get("summary") or "(No title)",
        "start": start_dt,
        "end": end_dt,
        "timezone": start_tz or end_tz or settings.work_tz,
        "description": raw.get("description") or "",
        "creator": creator.lower() if creator else "",
    }


def list_events(time_min: datetime, time_max: datetime) -> list[dict[str, Any]]:
    """List single-expanded events on SHARED_CALENDAR_ID within [time_min, time_max]."""
    if time_min.tzinfo is None or time_max.tzinfo is None:
        raise ValueError("time_min and time_max must be timezone-aware")

    service = get_calendar_service()
    calendar_id = _get_calendar_id()
    items: list[dict[str, Any]] = []
    page_token: str | None = None

    while True:
        response = (
            service.events()
            .list(
                calendarId=calendar_id,
                timeMin=time_min.astimezone(timezone.utc).isoformat(),
                timeMax=time_max.astimezone(timezone.utc).isoformat(),
                singleEvents=True,
                orderBy="startTime",
                pageToken=page_token,
            )
            .execute()
        )
        for raw_event in response.get("items", []):
            if raw_event.get("status") == "cancelled":
                continue
            items.append(normalize_google_event(raw_event))
        page_token = response.get("nextPageToken")
        if not page_token:
            break

    return items


def get_event(event_id: str) -> dict[str, Any]:
    """Fetch a single event by ID from SHARED_CALENDAR_ID."""
    service = get_calendar_service()
    calendar_id = _get_calendar_id()
    try:
        raw = service.events().get(calendarId=calendar_id, eventId=event_id).execute()
    except HttpError as exc:
        if exc.resp.status == 404:
            raise EventNotFoundError(f"Event {event_id} not found") from exc
        raise
    if raw.get("status") == "cancelled":
        raise EventNotFoundError(f"Event {event_id} has been deleted")
    return normalize_google_event(raw)


def insert_event(
    *,
    title: str,
    start: datetime,
    end: datetime,
    timezone_str: str,
    creator: str,
    description: str = "",
) -> dict[str, Any]:
    """Insert an event into SHARED_CALENDAR_ID with creator in extendedProperties."""
    if start.tzinfo is None or end.tzinfo is None:
        raise ValueError("start and end must be timezone-aware")

    service = get_calendar_service()
    calendar_id = _get_calendar_id()
    body = {
        "summary": title,
        "description": description or "",
        "start": {
            "dateTime": start.isoformat(),
            "timeZone": timezone_str,
        },
        "end": {
            "dateTime": end.isoformat(),
            "timeZone": timezone_str,
        },
        "extendedProperties": {
            "private": {
                "creator": creator.lower(),
            }
        },
    }
    created = service.events().insert(calendarId=calendar_id, body=body).execute()
    return normalize_google_event(created)


def patch_event(
    event_id: str,
    *,
    title: str | None = None,
    start: datetime | None = None,
    end: datetime | None = None,
    timezone_str: str | None = None,
    description: str | None = None,
) -> dict[str, Any]:
    """Patch an existing event on SHARED_CALENDAR_ID."""
    service = get_calendar_service()
    calendar_id = _get_calendar_id()
    body: dict[str, Any] = {}

    if title is not None:
        body["summary"] = title
    if description is not None:
        body["description"] = description
    if start is not None:
        if start.tzinfo is None:
            raise ValueError("start must be timezone-aware")
        start_payload: dict[str, Any] = {"dateTime": start.isoformat()}
        if timezone_str is not None:
            start_payload["timeZone"] = timezone_str
        body["start"] = start_payload
    if end is not None:
        if end.tzinfo is None:
            raise ValueError("end must be timezone-aware")
        end_payload: dict[str, Any] = {"dateTime": end.isoformat()}
        if timezone_str is not None:
            end_payload["timeZone"] = timezone_str
        body["end"] = end_payload

    try:
        updated = (
            service.events()
            .patch(calendarId=calendar_id, eventId=event_id, body=body)
            .execute()
        )
    except HttpError as exc:
        if exc.resp.status == 404:
            raise EventNotFoundError(f"Event {event_id} not found") from exc
        raise
    return normalize_google_event(updated)


def delete_event(event_id: str) -> None:
    """Delete an event from SHARED_CALENDAR_ID."""
    service = get_calendar_service()
    calendar_id = _get_calendar_id()
    try:
        service.events().delete(calendarId=calendar_id, eventId=event_id).execute()
    except HttpError as exc:
        if exc.resp.status in (404, 410):
            raise EventNotFoundError(f"Event {event_id} not found") from exc
        raise

