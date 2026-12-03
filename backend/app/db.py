"""MongoDB persistence for event metadata and conflict logs."""

from __future__ import annotations

from datetime import datetime, timezone
from functools import lru_cache
from typing import Any

from pymongo import ASCENDING, MongoClient
from pymongo.database import Database

from app.config import get_settings


@lru_cache(maxsize=1)
def get_mongo_client() -> MongoClient:
    """Create and cache a timezone-aware PyMongo client."""
    settings = get_settings()
    if not settings.mongodb_uri:
        raise RuntimeError(
            "Missing required environment variable: MONGODB_URI. "
            "Set MONGODB_URI in backend/.env before starting the server."
        )
    return MongoClient(
        settings.mongodb_uri,
        tz_aware=True,
        serverSelectionTimeoutMS=5000,
    )


def get_db() -> Database:
    """Return the configured MongoDB database instance."""
    settings = get_settings()
    return get_mongo_client()[settings.mongodb_db]


def ensure_indexes() -> None:
    """Verify MongoDB connectivity and create required indexes."""
    client = get_mongo_client()
    try:
        client.admin.command("ping")
    except Exception as exc:
        raise RuntimeError(
            "Unable to connect to MongoDB using MONGODB_URI. "
            "Verify MONGODB_URI in backend/.env and ensure the database is reachable."
        ) from exc
    db = get_db()
    db.events.create_index([("google_event_id", ASCENDING)], unique=True)
    db.conflict_logs.create_index([("created_at", ASCENDING)])


def get_event_metadata_map(event_ids: list[str]) -> dict[str, dict[str, Any]]:
    """Fetch stored metadata documents keyed by google_event_id."""
    if not event_ids:
        return {}
    db = get_db()
    cursor = db.events.find({"google_event_id": {"$in": event_ids}})
    return {doc["google_event_id"]: doc for doc in cursor}


def upsert_event_metadata(
    *,
    google_event_id: str,
    title: str,
    creator: str,
    start: datetime,
    end: datetime,
    timezone_str: str | None,
    description: str = "",
) -> dict[str, Any]:
    """Insert or update event metadata in MongoDB and return the document."""
    db = get_db()
    now = datetime.now(timezone.utc)
    update_doc = {
        "$set": {
            "google_event_id": google_event_id,
            "title": title,
            "start": start.astimezone(timezone.utc),
            "end": end.astimezone(timezone.utc),
            "timezone": timezone_str,
            "description": description,
            "updated_at": now,
            "deleted": False,
            "deleted_at": None,
        },
        "$setOnInsert": {
            "creator": creator,
            "created_at": now,
        },
    }
    db.events.update_one({"google_event_id": google_event_id}, update_doc, upsert=True)
    doc = db.events.find_one({"google_event_id": google_event_id})
    return doc or {"google_event_id": google_event_id, "creator": creator, "created_at": now}


def mark_event_deleted(google_event_id: str, deleted_by: str) -> None:
    """Mark an event as deleted in MongoDB."""
    db = get_db()
    now = datetime.now(timezone.utc)
    db.events.update_one(
        {"google_event_id": google_event_id},
        {
            "$set": {
                "deleted": True,
                "deleted_at": now,
                "deleted_by": deleted_by,
                "updated_at": now,
            }
        },
        upsert=True,
    )


def log_conflict(
    *,
    attempted_by: str,
    action: str,
    requested_title: str | None,
    requested_start: datetime,
    requested_end: datetime,
    conflicts: list[dict[str, Any]],
    suggestions: list[dict[str, Any]],
    event_id: str | None = None,
) -> None:
    """Persist a conflict attempt record in MongoDB."""
    db = get_db()
    now = datetime.now(timezone.utc)
    db.conflict_logs.insert_one(
        {
            "attempted_by": attempted_by,
            "action": action,
            "event_id": event_id,
            "requested_title": requested_title,
            "requested_start": requested_start.astimezone(timezone.utc),
            "requested_end": requested_end.astimezone(timezone.utc),
            "conflicts": [
                {
                    "id": c.get("id"),
                    "title": c.get("title"),
                    "creator": c.get("creator"),
                    "start": c["start"].astimezone(timezone.utc)
                    if isinstance(c.get("start"), datetime)
                    else c.get("start"),
                    "end": c["end"].astimezone(timezone.utc)
                    if isinstance(c.get("end"), datetime)
                    else c.get("end"),
                }
                for c in conflicts
            ],
            "suggestions": [
                {
                    "start": s["start"].astimezone(timezone.utc)
                    if isinstance(s.get("start"), datetime)
                    else s.get("start"),
                    "end": s["end"].astimezone(timezone.utc)
                    if isinstance(s.get("end"), datetime)
                    else s.get("end"),
                }
                for s in suggestions
            ],
            "created_at": now,
        }
    )
