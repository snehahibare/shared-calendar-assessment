"""Pure, I/O-free calendar conflict detection and slot suggestion engine."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from datetime import date, datetime, time, timedelta, timezone, tzinfo
from typing import Any
from zoneinfo import ZoneInfo


def _ensure_aware_utc(dt: datetime, label: str = "datetime") -> datetime:
    """Validate that dt is timezone-aware and convert it to UTC."""
    if not isinstance(dt, datetime) or dt.tzinfo is None or dt.utcoffset() is None:
        raise ValueError(f"{label} must be timezone-aware")
    return dt.astimezone(timezone.utc)


def _parse_dt(value: Any, label: str = "datetime") -> datetime:
    """Parse a datetime or ISO 8601 string and normalize to UTC."""
    if isinstance(value, datetime):
        return _ensure_aware_utc(value, label=label)
    if isinstance(value, str):
        raw = value[:-1] + "+00:00" if value.endswith("Z") else value
        parsed = datetime.fromisoformat(raw)
        return _ensure_aware_utc(parsed, label=label)
    if isinstance(value, Mapping) and "dateTime" in value:
        return _parse_dt(value["dateTime"], label=label)
    raise ValueError(f"Invalid {label}: expected timezone-aware datetime or ISO string")


def _extract_event(ev: Any) -> dict[str, Any]:
    """Extract normalized fields from a dict or Google-style event object."""
    if isinstance(ev, Mapping):
        ev_id = ev.get("id")
        title = ev.get("title") or ev.get("summary") or "(No title)"
        creator = (
            ev.get("creator")
            if isinstance(ev.get("creator"), str)
            else ev.get("extendedProperties", {}).get("private", {}).get("creator")
            or (ev.get("creator", {}) or {}).get("email")
            or (ev.get("organizer", {}) or {}).get("email")
            or ""
        )
        start_utc = _parse_dt(ev.get("start"), label="event start")
        end_utc = _parse_dt(ev.get("end"), label="event end")
    else:
        ev_id = getattr(ev, "id", None)
        title = getattr(ev, "title", None) or getattr(ev, "summary", None) or "(No title)"
        creator = getattr(ev, "creator", "") or ""
        start_utc = _parse_dt(getattr(ev, "start", None), label="event start")
        end_utc = _parse_dt(getattr(ev, "end", None), label="event end")

    return {
        "id": ev_id,
        "title": title,
        "creator": creator,
        "start": start_utc,
        "end": end_utc,
    }


def _resolve_tz(tz: str | tzinfo) -> tzinfo:
    """Resolve an IANA timezone string or tzinfo instance."""
    if isinstance(tz, str):
        return ZoneInfo(tz)
    if isinstance(tz, tzinfo):
        return tz
    raise ValueError("tz must be an IANA timezone string or tzinfo")


def _resolve_time(value: time | str) -> time:
    """Resolve a datetime.time or HH:MM string."""
    if isinstance(value, time):
        return value
    if isinstance(value, str):
        return time.fromisoformat(value)
    raise ValueError("work_start and work_end must be datetime.time or HH:MM strings")


def _align_up_15_minutes(dt: datetime) -> datetime:
    """Round dt up to the next 15-minute boundary in its current timezone."""
    base = dt.replace(second=0, microsecond=0)
    needs_bump = (
        dt.second > 0
        or dt.microsecond > 0
        or (base.minute % 15) != 0
    )
    if not needs_bump:
        return base
    remainder = base.minute % 15
    delta_minutes = 15 - remainder if remainder != 0 else 15
    return base + timedelta(minutes=delta_minutes)


def overlaps(
    a_start: datetime,
    a_end: datetime,
    b_start: datetime,
    b_end: datetime,
) -> bool:
    """Return True iff [a_start, a_end) and [b_start, b_end) overlap in UTC."""
    a_s = _ensure_aware_utc(a_start, label="a_start")
    a_e = _ensure_aware_utc(a_end, label="a_end")
    b_s = _ensure_aware_utc(b_start, label="b_start")
    b_e = _ensure_aware_utc(b_end, label="b_end")
    return a_s < b_e and a_e > b_s


def find_conflicts(
    new_start: datetime,
    new_end: datetime,
    existing_events: Iterable[Any],
    exclude_id: str | None = None,
) -> list[dict[str, Any]]:
    """Return existing events that overlap [new_start, new_end), excluding exclude_id."""
    req_start = _ensure_aware_utc(new_start, label="new_start")
    req_end = _ensure_aware_utc(new_end, label="new_end")
    if req_end <= req_start:
        raise ValueError("new_end must be strictly after new_start")

    conflicts: list[dict[str, Any]] = []
    for raw_event in existing_events:
        ev = _extract_event(raw_event)
        if exclude_id is not None and ev["id"] == exclude_id:
            continue
        if overlaps(req_start, req_end, ev["start"], ev["end"]):
            conflicts.append(ev)
    return conflicts


def suggest_slots(
    duration: timedelta | int,
    day: date | datetime,
    existing_events: Iterable[Any],
    work_start: time | str,
    work_end: time | str,
    tz: str | tzinfo,
    count: int = 3,
    exclude_id: str | None = None,
    requested_start: datetime | None = None,
) -> dict[str, Any]:
    """Suggest up to `count` 15-minute aligned free slots on a local workday.

    Slots are ordered nearest to `requested_start` (or `day` when passed as an
    aware datetime, else `work_start`) first and do not overlap existing events
    or one another. Returns `{"slots": [...], "fewer_than_two": bool}`.
    """
    dur = timedelta(minutes=duration) if isinstance(duration, int) else duration
    if not isinstance(dur, timedelta) or dur <= timedelta(0):
        raise ValueError("duration must be a positive timedelta or minute count")
    if count < 1:
        raise ValueError("count must be at least 1")

    local_tz = _resolve_tz(tz)
    ws_time = _resolve_time(work_start)
    we_time = _resolve_time(work_end)

    if isinstance(day, datetime):
        day_utc = _ensure_aware_utc(day, label="day")
        day_local = day_utc.astimezone(local_tz)
        local_date = day_local.date()
        if requested_start is None:
            requested_start = day_local
    elif isinstance(day, date):
        local_date = day
    else:
        raise ValueError("day must be a date or timezone-aware datetime")

    window_start = datetime.combine(local_date, ws_time, tzinfo=local_tz)
    window_end = datetime.combine(local_date, we_time, tzinfo=local_tz)
    if window_end <= window_start:
        raise ValueError("work_end must be after work_start")

    if requested_start is not None:
        ref_local = _ensure_aware_utc(requested_start, label="requested_start").astimezone(local_tz)
    else:
        ref_local = window_start

    busy_intervals: list[tuple[datetime, datetime]] = []
    for raw_event in existing_events:
        ev = _extract_event(raw_event)
        if exclude_id is not None and ev["id"] == exclude_id:
            continue
        busy_intervals.append((ev["start"], ev["end"]))

    candidates: list[tuple[datetime, datetime]] = []
    cursor = _align_up_15_minutes(window_start)
    step = timedelta(minutes=15)

    while cursor + dur <= window_end:
        cand_end = cursor + dur
        cand_start_utc = cursor.astimezone(timezone.utc)
        cand_end_utc = cand_end.astimezone(timezone.utc)
        if not any(
            cand_start_utc < busy_end and cand_end_utc > busy_start
            for busy_start, busy_end in busy_intervals
        ):
            candidates.append((cursor, cand_end))
        cursor += step

    candidates.sort(
        key=lambda slot: (abs((slot[0] - ref_local).total_seconds()), slot[0])
    )

    selected: list[dict[str, datetime]] = []
    for cand_start, cand_end in candidates:
        if any(
            overlaps(cand_start, cand_end, chosen["start"], chosen["end"])
            for chosen in selected
        ):
            continue
        selected.append({"start": cand_start, "end": cand_end})
        if len(selected) >= count:
            break

    return {
        "slots": selected,
        "fewer_than_two": len(selected) < 2,
    }
