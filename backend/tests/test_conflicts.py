"""Unit tests for the pure calendar conflict engine (app/conflicts.py)."""

from __future__ import annotations

from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

import pytest

from app.conflicts import find_conflicts, overlaps, suggest_slots

IST = ZoneInfo("Asia/Kolkata")
UTC = timezone.utc


def test_exact_overlap_is_conflict() -> None:
    existing = [
        {
            "id": "evt-1",
            "title": "Standup",
            "creator": "alice@example.com",
            "start": datetime(2026, 12, 3, 10, 0, tzinfo=IST),
            "end": datetime(2026, 12, 3, 11, 0, tzinfo=IST),
        }
    ]
    req_start = datetime(2026, 12, 3, 10, 0, tzinfo=IST)
    req_end = datetime(2026, 12, 3, 11, 0, tzinfo=IST)

    assert overlaps(req_start, req_end, existing[0]["start"], existing[0]["end"]) is True
    conflicts = find_conflicts(req_start, req_end, existing)
    assert len(conflicts) == 1
    assert conflicts[0]["id"] == "evt-1"


def test_partial_overlap_identifies_holder() -> None:
    existing = [
        {
            "id": "evt-2",
            "title": "Architecture Review",
            "creator": "holder@example.com",
            "start": datetime(2026, 12, 3, 14, 0, tzinfo=IST),
            "end": datetime(2026, 12, 3, 15, 0, tzinfo=IST),
        }
    ]
    conflicts = find_conflicts(
        datetime(2026, 12, 3, 14, 30, tzinfo=IST),
        datetime(2026, 12, 3, 15, 30, tzinfo=IST),
        existing,
    )
    assert len(conflicts) == 1
    assert conflicts[0]["creator"] == "holder@example.com"
    assert conflicts[0]["title"] == "Architecture Review"

    # Symmetric check: existing 14:30-15:30 vs requested 14:00-15:00
    reverse_conflicts = find_conflicts(
        datetime(2026, 12, 3, 14, 0, tzinfo=IST),
        datetime(2026, 12, 3, 15, 0, tzinfo=IST),
        [
            {
                "id": "evt-2b",
                "title": "Design Sync",
                "creator": "other@example.com",
                "start": datetime(2026, 12, 3, 14, 30, tzinfo=IST),
                "end": datetime(2026, 12, 3, 15, 30, tzinfo=IST),
            }
        ],
    )
    assert len(reverse_conflicts) == 1
    assert reverse_conflicts[0]["creator"] == "other@example.com"


def test_back_to_back_is_not_conflict_both_orders() -> None:
    slot_a_start = datetime(2026, 12, 3, 14, 0, tzinfo=IST)
    slot_a_end = datetime(2026, 12, 3, 15, 0, tzinfo=IST)
    slot_b_start = datetime(2026, 12, 3, 15, 0, tzinfo=IST)
    slot_b_end = datetime(2026, 12, 3, 16, 0, tzinfo=IST)

    assert overlaps(slot_a_start, slot_a_end, slot_b_start, slot_b_end) is False
    assert overlaps(slot_b_start, slot_b_end, slot_a_start, slot_a_end) is False

    existing_first = [
        {"id": "evt-a", "title": "Slot A", "creator": "a@example.com", "start": slot_a_start, "end": slot_a_end}
    ]
    assert find_conflicts(slot_b_start, slot_b_end, existing_first) == []

    existing_second = [
        {"id": "evt-b", "title": "Slot B", "creator": "b@example.com", "start": slot_b_start, "end": slot_b_end}
    ]
    assert find_conflicts(slot_a_start, slot_a_end, existing_second) == []


def test_containment_is_conflict() -> None:
    outer_existing = [
        {
            "id": "evt-outer",
            "title": "Workshop",
            "creator": "alice@example.com",
            "start": datetime(2026, 12, 3, 13, 0, tzinfo=IST),
            "end": datetime(2026, 12, 3, 16, 0, tzinfo=IST),
        }
    ]
    inner_conflicts = find_conflicts(
        datetime(2026, 12, 3, 14, 0, tzinfo=IST),
        datetime(2026, 12, 3, 15, 0, tzinfo=IST),
        outer_existing,
    )
    assert len(inner_conflicts) == 1

    inner_existing = [
        {
            "id": "evt-inner",
            "title": "Quick Call",
            "creator": "bob@example.com",
            "start": datetime(2026, 12, 3, 14, 0, tzinfo=IST),
            "end": datetime(2026, 12, 3, 15, 0, tzinfo=IST),
        }
    ]
    outer_conflicts = find_conflicts(
        datetime(2026, 12, 3, 13, 0, tzinfo=IST),
        datetime(2026, 12, 3, 16, 0, tzinfo=IST),
        inner_existing,
    )
    assert len(outer_conflicts) == 1


def test_timezone_ist_utc_equivalence_and_naive_raises() -> None:
    # 09:00-10:00 UTC == 14:30-15:30 IST (+05:30)
    utc_event = [
        {
            "id": "evt-utc",
            "title": "UTC Sync",
            "creator": "alice@example.com",
            "start": datetime(2026, 12, 3, 9, 0, tzinfo=UTC),
            "end": datetime(2026, 12, 3, 10, 0, tzinfo=UTC),
        }
    ]
    ist_same_start = datetime(2026, 12, 3, 14, 30, tzinfo=IST)
    ist_same_end = datetime(2026, 12, 3, 15, 30, tzinfo=IST)
    assert len(find_conflicts(ist_same_start, ist_same_end, utc_event)) == 1

    # 15:30-16:30 IST == 10:00-11:00 UTC -> back-to-back, no conflict
    ist_next_start = datetime(2026, 12, 3, 15, 30, tzinfo=IST)
    ist_next_end = datetime(2026, 12, 3, 16, 30, tzinfo=IST)
    assert find_conflicts(ist_next_start, ist_next_end, utc_event) == []

    # Naive datetimes must raise ValueError
    naive_start = datetime(2026, 12, 3, 14, 0)
    aware_end = datetime(2026, 12, 3, 15, 0, tzinfo=IST)
    with pytest.raises(ValueError):
        overlaps(naive_start, aware_end, ist_same_start, ist_same_end)

    with pytest.raises(ValueError):
        find_conflicts(naive_start, aware_end, utc_event)

    with pytest.raises(ValueError):
        find_conflicts(
            ist_same_start,
            ist_same_end,
            [{"id": "bad", "title": "Naive", "creator": "x", "start": naive_start, "end": aware_end}],
        )


def test_suggest_slots_ist_working_hours_aligned_non_overlapping() -> None:
    existing = [
        {
            "id": "evt-busy-1",
            "title": "Blocked",
            "creator": "alice@example.com",
            "start": datetime(2026, 12, 3, 14, 0, tzinfo=IST),
            "end": datetime(2026, 12, 3, 15, 0, tzinfo=IST),
        }
    ]
    requested = datetime(2026, 12, 3, 14, 0, tzinfo=IST)
    result = suggest_slots(
        duration=timedelta(minutes=60),
        day=requested,
        existing_events=existing,
        work_start=time(9, 0),
        work_end=time(18, 0),
        tz="Asia/Kolkata",
        count=3,
    )
    slots = result["slots"]
    assert result["fewer_than_two"] is False
    assert 2 <= len(slots) <= 3

    work_open = datetime(2026, 12, 3, 9, 0, tzinfo=IST)
    work_close = datetime(2026, 12, 3, 18, 0, tzinfo=IST)

    for idx, slot in enumerate(slots):
        s_ist = slot["start"].astimezone(IST)
        e_ist = slot["end"].astimezone(IST)
        assert s_ist >= work_open
        assert e_ist <= work_close
        assert e_ist - s_ist == timedelta(minutes=60)
        assert s_ist.minute % 15 == 0
        assert s_ist.second == 0 and s_ist.microsecond == 0
        assert find_conflicts(s_ist, e_ist, existing) == []
        for other in slots[idx + 1 :]:
            assert overlaps(s_ist, e_ist, other["start"], other["end"]) is False

    # Nearest to 14:00 IST should include 13:00-14:00 and 15:00-16:00 first
    distances = [abs((s["start"] - requested).total_seconds()) for s in slots]
    assert distances == sorted(distances)


def test_suggest_slots_nearly_full_day_returns_what_fits() -> None:
    # Leave only 13:00-14:15 IST (75 minutes) free within 09:00-18:00 IST
    existing = [
        {
            "id": "evt-am",
            "title": "Morning Block",
            "creator": "alice@example.com",
            "start": datetime(2026, 12, 3, 9, 0, tzinfo=IST),
            "end": datetime(2026, 12, 3, 13, 0, tzinfo=IST),
        },
        {
            "id": "evt-pm",
            "title": "Afternoon Block",
            "creator": "bob@example.com",
            "start": datetime(2026, 12, 3, 14, 15, tzinfo=IST),
            "end": datetime(2026, 12, 3, 18, 0, tzinfo=IST),
        },
    ]
    result = suggest_slots(
        duration=timedelta(minutes=60),
        day=date(2026, 12, 3),
        existing_events=existing,
        work_start="09:00",
        work_end="18:00",
        tz="Asia/Kolkata",
        count=3,
    )
    assert len(result["slots"]) == 1
    assert result["fewer_than_two"] is True
    slot = result["slots"][0]
    assert slot["start"].astimezone(IST) == datetime(2026, 12, 3, 13, 0, tzinfo=IST)
    assert slot["end"].astimezone(IST) == datetime(2026, 12, 3, 14, 0, tzinfo=IST)

    # Completely full day returns empty list and fewer_than_two=True
    full_day = [
        {
            "id": "evt-all",
            "title": "All Day",
            "creator": "alice@example.com",
            "start": datetime(2026, 12, 3, 9, 0, tzinfo=IST),
            "end": datetime(2026, 12, 3, 18, 0, tzinfo=IST),
        }
    ]
    empty_result = suggest_slots(
        duration=30,
        day=date(2026, 12, 3),
        existing_events=full_day,
        work_start="09:00",
        work_end="18:00",
        tz="Asia/Kolkata",
    )
    assert empty_result["slots"] == []
    assert empty_result["fewer_than_two"] is True


def test_editing_event_excludes_itself() -> None:
    existing = [
        {
            "id": "evt-self",
            "title": "My Meeting",
            "creator": "alice@example.com",
            "start": datetime(2026, 12, 3, 14, 0, tzinfo=IST),
            "end": datetime(2026, 12, 3, 15, 0, tzinfo=IST),
        },
        {
            "id": "evt-other",
            "title": "Other Meeting",
            "creator": "bob@example.com",
            "start": datetime(2026, 12, 3, 16, 0, tzinfo=IST),
            "end": datetime(2026, 12, 3, 17, 0, tzinfo=IST),
        },
    ]

    # Moving evt-self slightly to 14:30-15:30 does not conflict with itself
    assert (
        find_conflicts(
            datetime(2026, 12, 3, 14, 30, tzinfo=IST),
            datetime(2026, 12, 3, 15, 30, tzinfo=IST),
            existing,
            exclude_id="evt-self",
        )
        == []
    )

    # Moving evt-self into evt-other still reports evt-other
    conflicts = find_conflicts(
        datetime(2026, 12, 3, 15, 30, tzinfo=IST),
        datetime(2026, 12, 3, 16, 30, tzinfo=IST),
        existing,
        exclude_id="evt-self",
    )
    assert len(conflicts) == 1
    assert conflicts[0]["id"] == "evt-other"
