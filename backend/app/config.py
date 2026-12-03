"""Application configuration loaded from environment variables."""

from __future__ import annotations

import os
from dataclasses import dataclass
from datetime import time
from functools import lru_cache
from pathlib import Path
from zoneinfo import ZoneInfo

from dotenv import load_dotenv

_BACKEND_DIR = Path(__file__).resolve().parent.parent
load_dotenv(_BACKEND_DIR / ".env")


def _split_csv(value: str) -> list[str]:
    """Split a comma-separated string into stripped non-empty items."""
    return [item.strip() for item in value.split(",") if item.strip()]


def _parse_hhmm(value: str, default: str) -> time:
    """Parse an HH:MM string into a datetime.time object."""
    raw = (value or default).strip()
    parts = raw.split(":")
    if len(parts) != 2:
        raise ValueError(f"Invalid time format '{raw}', expected HH:MM")
    return time(hour=int(parts[0]), minute=int(parts[1]))


@dataclass(frozen=True)
class Settings:
    """Immutable application settings sourced from environment variables."""

    google_client_id: str
    google_client_secret: str
    google_refresh_token: str
    shared_calendar_id: str
    mongodb_uri: str
    mongodb_db: str
    allowed_emails: list[str]
    mcp_token_user_a: str
    mcp_token_user_b: str
    frontend_origins: list[str]
    work_start: time
    work_end: time
    work_tz: str

    @property
    def work_zoneinfo(self) -> ZoneInfo:
        """Return ZoneInfo for the configured working timezone."""
        return ZoneInfo(self.work_tz)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Load and cache application settings from environment variables."""
    allowed_raw = os.getenv("ALLOWED_EMAILS", "")
    allowed_emails = [email.lower() for email in _split_csv(allowed_raw)]

    origins_raw = os.getenv("FRONTEND_ORIGINS", "http://localhost:3000")
    frontend_origins = _split_csv(origins_raw)

    work_tz = os.getenv("WORK_TZ", "Asia/Kolkata").strip() or "Asia/Kolkata"
    # Validate timezone eagerly when settings load.
    ZoneInfo(work_tz)

    return Settings(
        google_client_id=os.getenv("GOOGLE_CLIENT_ID", "").strip(),
        google_client_secret=os.getenv("GOOGLE_CLIENT_SECRET", "").strip(),
        google_refresh_token=os.getenv("GOOGLE_REFRESH_TOKEN", "").strip(),
        shared_calendar_id=os.getenv("SHARED_CALENDAR_ID", "").strip(),
        mongodb_uri=os.getenv("MONGODB_URI", "").strip(),
        mongodb_db=os.getenv("MONGODB_DB", "sharedcal").strip() or "sharedcal",
        allowed_emails=allowed_emails,
        mcp_token_user_a=os.getenv("MCP_TOKEN_USER_A", "").strip(),
        mcp_token_user_b=os.getenv("MCP_TOKEN_USER_B", "").strip(),
        frontend_origins=frontend_origins,
        work_start=_parse_hhmm(os.getenv("WORK_START", "09:00"), "09:00"),
        work_end=_parse_hhmm(os.getenv("WORK_END", "18:00"), "18:00"),
        work_tz=work_tz,
    )
