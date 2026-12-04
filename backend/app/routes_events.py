"""FastAPI routes for shared calendar events, availability, and health."""

from __future__ import annotations

from datetime import date, datetime, time, timedelta
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import JSONResponse

from app import db, gcal
from app.auth import get_current_user
from app.config import Settings, get_settings
from app.conflicts import find_conflicts, suggest_slots
from app.models import (
    AvailabilityResponse,
    ConflictItem,
    ConflictResponse,
    EventCreate,
    EventOut,
    EventUpdate,
    SlotItem,
)

router = APIRouter()


def _require_aware(dt: datetime, name: str) -> datetime:
    if dt.tzinfo is None or dt.utcoffset() is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"{name} must include a timezone offset",
        )
    return dt


def _merge_event_with_metadata(
    ev: dict[str, Any],
    meta: dict[str, Any] | None,
) -> EventOut:
    creator = ev.get("creator") or (meta or {}).get("creator", "")
    created_at = (meta or {}).get("created_at")
    return EventOut(
        id=ev["id"],
        title=ev["title"],
        start=ev["start"],
        end=ev["end"],
        timezone=ev.get("timezone") or (meta or {}).get("timezone"),
        description=ev.get("description", ""),
        creator=creator,
        created_at=created_at,
    )


def check_conflicts_payload(
    *,
    req_start: datetime,
    req_end: datetime,
    req_title: str,
    current_user: str,
    settings: Settings,
    action: str,
    exclude_id: str | None = None,
) -> ConflictResponse | None:
    """Check live Google events for conflicts, log to Mongo, and return ConflictResponse."""
    local_day = req_start.astimezone(settings.work_zoneinfo).date()
    day_start = datetime.combine(local_day, settings.work_start, tzinfo=settings.work_zoneinfo)
    day_end = datetime.combine(local_day, settings.work_end, tzinfo=settings.work_zoneinfo)
    fetch_start = min(req_start, day_start)
    fetch_end = max(req_end, day_end)

    live_events = gcal.list_events(fetch_start, fetch_end)
    conflicts = find_conflicts(req_start, req_end, live_events, exclude_id=exclude_id)
    if not conflicts:
        return None

    missing_creator_ids = [c["id"] for c in conflicts if c.get("id") and not c.get("creator")]
    if missing_creator_ids:
        meta_map = db.get_event_metadata_map(missing_creator_ids)
        for c in conflicts:
            if not c.get("creator") and c.get("id") in meta_map:
                c["creator"] = meta_map[c["id"]].get("creator", "")

    slot_result = suggest_slots(
        duration=req_end - req_start,
        day=req_start,
        existing_events=live_events,
        work_start=settings.work_start,
        work_end=settings.work_end,
        tz=settings.work_tz,
        count=3,
        exclude_id=exclude_id,
    )

    db.log_conflict(
        attempted_by=current_user,
        action=action,
        event_id=exclude_id,
        requested_title=req_title,
        requested_start=req_start,
        requested_end=req_end,
        conflicts=conflicts,
        suggestions=slot_result["slots"],
    )

    return ConflictResponse(
        conflict=True,
        conflicts=[
            ConflictItem(
                id=c.get("id"),
                title=c["title"],
                creator=c.get("creator", ""),
                start=c["start"],
                end=c["end"],
            )
            for c in conflicts
        ],
        suggestions=[
            SlotItem(start=s["start"], end=s["end"]) for s in slot_result["slots"]
        ],
    )


def _check_and_handle_conflicts(
    *,
    req_start: datetime,
    req_end: datetime,
    req_title: str,
    current_user: str,
    settings: Settings,
    action: str,
    exclude_id: str | None = None,
) -> JSONResponse | None:
    """Return a 409 JSONResponse when check_conflicts_payload finds overlapping events."""
    payload = check_conflicts_payload(
        req_start=req_start,
        req_end=req_end,
        req_title=req_title,
        current_user=current_user,
        settings=settings,
        action=action,
        exclude_id=exclude_id,
    )
    if payload is None:
        return None
    return JSONResponse(
        status_code=status.HTTP_409_CONFLICT,
        content=payload.model_dump(mode="json"),
    )


@router.get("/health")
async def health() -> dict[str, str]:
    """Liveness check endpoint."""
    return {"status": "ok"}


@router.get("/events", response_model=list[EventOut])
def list_events(
    start: Annotated[datetime | None, Query()] = None,
    end: Annotated[datetime | None, Query()] = None,
    current_user: str = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
) -> list[EventOut]:
    """List Google Calendar events merged with MongoDB metadata."""
    _ = current_user
    if start is None:
        now_local = datetime.now(settings.work_zoneinfo)
        start = datetime.combine(now_local.date(), time(0, 0), tzinfo=settings.work_zoneinfo)
    else:
        _require_aware(start, "start")

    if end is None:
        end = start + timedelta(days=7)
    else:
        _require_aware(end, "end")

    if end <= start:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="end must be strictly after start",
        )

    events = gcal.list_events(start, end)
    meta_map = db.get_event_metadata_map([ev["id"] for ev in events])
    return [_merge_event_with_metadata(ev, meta_map.get(ev["id"])) for ev in events]


@router.post("/events", response_model=EventOut, status_code=status.HTTP_201_CREATED)
def create_event(
    payload: EventCreate,
    current_user: str = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
) -> EventOut | JSONResponse:
    """Create a calendar event after verifying no conflicts exist."""
    conflict_response = _check_and_handle_conflicts(
        req_start=payload.start,
        req_end=payload.end,
        req_title=payload.title,
        current_user=current_user,
        settings=settings,
        action="create",
    )
    if conflict_response is not None:
        return conflict_response

    created = gcal.insert_event(
        title=payload.title,
        start=payload.start,
        end=payload.end,
        timezone_str=payload.timezone,
        creator=current_user,
        description=payload.description or "",
    )
    try:
        meta = db.upsert_event_metadata(
            google_event_id=created["id"],
            title=created["title"],
            creator=current_user,
            start=created["start"],
            end=created["end"],
            timezone_str=payload.timezone,
            description=created.get("description", ""),
        )
    except Exception:
        # Roll back the Google Calendar event so failed persistence does not orphan it.
        try:
            gcal.delete_event(created["id"])
        except Exception:
            pass
        raise
    return _merge_event_with_metadata(created, meta)


@router.patch("/events/{event_id}", response_model=EventOut)
def update_event(
    event_id: str,
    payload: EventUpdate,
    current_user: str = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
) -> EventOut | JSONResponse:
    """Update an existing calendar event, checking conflicts excluding itself."""
    try:
        existing = gcal.get_event(event_id)
    except gcal.EventNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc

    new_start = payload.start if payload.start is not None else existing["start"]
    new_end = payload.end if payload.end is not None else existing["end"]
    new_title = payload.title if payload.title is not None else existing["title"]
    new_tz = payload.timezone or existing.get("timezone") or settings.work_tz

    if new_end <= new_start:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="end must be strictly after start",
        )

    conflict_response = _check_and_handle_conflicts(
        req_start=new_start,
        req_end=new_end,
        req_title=new_title,
        current_user=current_user,
        settings=settings,
        action="update",
        exclude_id=event_id,
    )
    if conflict_response is not None:
        return conflict_response

    try:
        updated = gcal.patch_event(
            event_id,
            title=payload.title,
            start=payload.start,
            end=payload.end,
            timezone_str=payload.timezone,
            description=payload.description,
        )
    except gcal.EventNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc

    creator = updated.get("creator") or existing.get("creator") or current_user
    meta = db.upsert_event_metadata(
        google_event_id=updated["id"],
        title=updated["title"],
        creator=creator,
        start=updated["start"],
        end=updated["end"],
        timezone_str=new_tz,
        description=updated.get("description", ""),
    )
    return _merge_event_with_metadata(updated, meta)


@router.delete("/events/{event_id}")
def delete_event(
    event_id: str,
    current_user: str = Depends(get_current_user),
) -> dict[str, Any]:
    """Delete an event from Google Calendar and mark it deleted in MongoDB."""
    try:
        gcal.delete_event(event_id)
    except gcal.EventNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc

    db.mark_event_deleted(event_id, deleted_by=current_user)
    return {"deleted": True, "id": event_id}


@router.get("/availability", response_model=AvailabilityResponse)
def get_availability(
    target_date: Annotated[date, Query(alias="date")],
    duration_minutes: Annotated[int, Query(gt=0, le=1440)] = 30,
    current_user: str = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
) -> AvailabilityResponse:
    """Return available 15-minute aligned slots within working hours for a date."""
    _ = current_user
    day_start = datetime.combine(target_date, settings.work_start, tzinfo=settings.work_zoneinfo)
    day_end = datetime.combine(target_date, settings.work_end, tzinfo=settings.work_zoneinfo)
    live_events = gcal.list_events(day_start, day_end)

    result = suggest_slots(
        duration=duration_minutes,
        day=target_date,
        existing_events=live_events,
        work_start=settings.work_start,
        work_end=settings.work_end,
        tz=settings.work_tz,
        count=3,
    )
    return AvailabilityResponse(
        date=target_date.isoformat(),
        timezone=settings.work_tz,
        duration_minutes=duration_minutes,
        slots=[SlotItem(start=s["start"], end=s["end"]) for s in result["slots"]],
        fewer_than_two=result["fewer_than_two"],
    )
