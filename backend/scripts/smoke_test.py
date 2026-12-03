"""Smoke test for Google Calendar credentials and CRUD on SHARED_CALENDAR_ID."""

from __future__ import annotations

import sys
from datetime import datetime, timedelta
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app import gcal  # noqa: E402
from app.config import get_settings  # noqa: E402


def main() -> None:
    settings = get_settings()
    tz = settings.work_zoneinfo
    now = datetime.now(tz).replace(second=0, microsecond=0)
    start = now + timedelta(hours=1)
    end = start + timedelta(hours=1)
    creator = settings.allowed_emails[0] if settings.allowed_emails else "smoke-test@local"

    created = gcal.insert_event(
        title="SMOKE TEST",
        start=start,
        end=end,
        timezone_str=settings.work_tz,
        creator=creator,
        description="Temporary event created by scripts/smoke_test.py",
    )
    print(f"created OK: id={created['id']} title={created['title']!r} start={created['start'].isoformat()}")

    try:
        upcoming = gcal.list_events(now, now + timedelta(days=30))[:5]
        print(f"upcoming OK ({len(upcoming)} shown):")
        for ev in upcoming:
            print(
                f"  - {ev['id']} | {ev['title']} | {ev['start'].isoformat()} -> {ev['end'].isoformat()} "
                f"| creator={ev.get('creator', '')}"
            )
    finally:
        gcal.delete_event(created["id"])
        print(f"deleted OK: id={created['id']}")


if __name__ == "__main__":
    main()
