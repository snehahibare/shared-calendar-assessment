"""API and authentication tests with mocked Google Calendar and MongoDB."""

from __future__ import annotations

from datetime import datetime, time, timezone
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient

from app.config import Settings, get_settings
from app.main import create_app

IST = ZoneInfo("Asia/Kolkata")


@pytest.fixture
def test_settings() -> Settings:
    return Settings(
        google_client_id="client-id-123",
        google_client_secret="client-secret",
        google_refresh_token="refresh-token",
        shared_calendar_id="shared-cal-id",
        mongodb_uri="",
        mongodb_db="sharedcal_test",
        allowed_emails=["alice@example.com", "bob@example.com"],
        mcp_token_user_a="mcp-secret-a",
        mcp_token_user_b="mcp-secret-b",
        frontend_origins=["http://localhost:3000"],
        work_start=time(9, 0),
        work_end=time(18, 0),
        work_tz="Asia/Kolkata",
    )


@pytest.fixture
def client(test_settings: Settings) -> TestClient:
    app = create_app()
    app.dependency_overrides[get_settings] = lambda: test_settings
    return TestClient(app)


def test_health_endpoint(client: TestClient) -> None:
    res = client.get("/health")
    assert res.status_code == 200
    assert res.json() == {"status": "ok"}


def test_auth_requires_valid_credentials(client: TestClient) -> None:
    assert client.get("/events").status_code == 401
    assert client.get("/events?key=wrong").status_code == 401
    assert client.get("/events", headers={"Authorization": "Bearer wrong"}).status_code == 401


def test_create_event_success_and_conflict(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    stored_events: list[dict] = []
    conflict_logs: list[dict] = []

    def fake_list_events(_start, _end):
        return list(stored_events)

    def fake_insert_event(*, title, start, end, timezone_str, creator, description=""):
        ev = {
            "id": f"gcal-{len(stored_events) + 1}",
            "title": title,
            "start": start,
            "end": end,
            "timezone": timezone_str,
            "description": description,
            "creator": creator,
        }
        stored_events.append(ev)
        return ev

    monkeypatch.setattr("app.gcal.list_events", fake_list_events)
    monkeypatch.setattr("app.gcal.insert_event", fake_insert_event)
    monkeypatch.setattr(
        "app.db.upsert_event_metadata",
        lambda **kwargs: {**kwargs, "created_at": datetime(2026, 12, 3, 8, 0, tzinfo=timezone.utc)},
    )
    monkeypatch.setattr("app.db.log_conflict", lambda **kwargs: conflict_logs.append(kwargs))

    # User A creates an event using ?key= MCP token
    res1 = client.post(
        "/events?key=mcp-secret-a",
        json={
            "title": "Design Sync",
            "start": "2026-12-03T14:00:00+05:30",
            "end": "2026-12-03T15:00:00+05:30",
            "timezone": "Asia/Kolkata",
            "description": "Weekly sync",
        },
    )
    assert res1.status_code == 201
    body1 = res1.json()
    assert body1["creator"] == "alice@example.com"
    assert body1["id"] == "gcal-1"

    # User B tries an overlapping event via Bearer MCP token -> 409 + conflict log
    res2 = client.post(
        "/events",
        headers={"Authorization": "Bearer mcp-secret-b"},
        json={
            "title": "Conflicting Call",
            "start": "2026-12-03T14:30:00+05:30",
            "end": "2026-12-03T15:30:00+05:30",
            "timezone": "Asia/Kolkata",
            "description": "",
        },
    )
    assert res2.status_code == 409
    body2 = res2.json()
    assert body2["conflict"] is True
    assert len(body2["conflicts"]) == 1
    assert body2["conflicts"][0]["creator"] == "alice@example.com"
    assert len(body2["suggestions"]) >= 2
    assert len(conflict_logs) == 1
    assert conflict_logs[0]["attempted_by"] == "bob@example.com"


def test_patch_and_delete_event(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    existing_event = {
        "id": "gcal-1",
        "title": "Design Sync",
        "start": datetime(2026, 12, 3, 14, 0, tzinfo=IST),
        "end": datetime(2026, 12, 3, 15, 0, tzinfo=IST),
        "timezone": "Asia/Kolkata",
        "description": "",
        "creator": "alice@example.com",
    }
    deleted_marks: list[tuple[str, str]] = []

    monkeypatch.setattr("app.gcal.get_event", lambda eid: existing_event)
    monkeypatch.setattr("app.gcal.list_events", lambda _s, _e: [existing_event])
    monkeypatch.setattr(
        "app.gcal.patch_event",
        lambda eid, **kwargs: {
            **existing_event,
            "title": kwargs.get("title") or existing_event["title"],
            "start": kwargs.get("start") or existing_event["start"],
            "end": kwargs.get("end") or existing_event["end"],
        },
    )
    monkeypatch.setattr("app.gcal.delete_event", lambda eid: None)
    monkeypatch.setattr(
        "app.db.upsert_event_metadata",
        lambda **kwargs: {**kwargs, "created_at": datetime(2026, 12, 3, 8, 0, tzinfo=timezone.utc)},
    )
    monkeypatch.setattr(
        "app.db.mark_event_deleted",
        lambda eid, deleted_by: deleted_marks.append((eid, deleted_by)),
    )

    patch_res = client.patch(
        "/events/gcal-1",
        headers={"Authorization": "Bearer mcp-secret-a"},
        json={
            "start": "2026-12-03T14:30:00+05:30",
            "end": "2026-12-03T15:30:00+05:30",
        },
    )
    assert patch_res.status_code == 200

    del_res = client.delete(
        "/events/gcal-1",
        headers={"Authorization": "Bearer mcp-secret-b"},
    )
    assert del_res.status_code == 200
    assert del_res.json() == {"deleted": True, "id": "gcal-1"}
    assert deleted_marks == [("gcal-1", "bob@example.com")]


def test_availability_endpoint(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("app.gcal.list_events", lambda _s, _e: [])
    res = client.get(
        "/availability?date=2026-12-03&duration_minutes=60",
        headers={"Authorization": "Bearer mcp-secret-a"},
    )
    assert res.status_code == 200
    data = res.json()
    assert data["date"] == "2026-12-03"
    assert data["timezone"] == "Asia/Kolkata"
    assert len(data["slots"]) == 3
    assert data["fewer_than_two"] is False


def test_google_id_token_auth_and_get_events_merge(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    created_ts = datetime(2026, 12, 3, 7, 30, tzinfo=timezone.utc)
    monkeypatch.setattr(
        "app.gcal.list_events",
        lambda _s, _e: [
            {
                "id": "gcal-10",
                "title": "Merged Event",
                "start": datetime(2026, 12, 3, 10, 0, tzinfo=IST),
                "end": datetime(2026, 12, 3, 11, 0, tzinfo=IST),
                "timezone": "Asia/Kolkata",
                "description": "",
                "creator": "",
            }
        ],
    )
    monkeypatch.setattr(
        "app.db.get_event_metadata_map",
        lambda _ids: {"gcal-10": {"creator": "alice@example.com", "created_at": created_ts}},
    )

    # Disallowed email -> 403
    monkeypatch.setattr(
        "app.auth.id_token.verify_oauth2_token",
        lambda _tok, _req, _cid: {"email": "stranger@example.com", "email_verified": True},
    )
    assert (
        client.get("/events", headers={"Authorization": "Bearer google-jwt"}).status_code == 403
    )

    # Allowed email -> 200 with merged metadata
    monkeypatch.setattr(
        "app.auth.id_token.verify_oauth2_token",
        lambda _tok, _req, _cid: {"email": "Alice@Example.com", "email_verified": True},
    )
    res = client.get(
        "/events?start=2026-12-03T00:00:00%2B05:30&end=2026-12-04T00:00:00%2B05:30",
        headers={"Authorization": "Bearer google-jwt"},
    )
    assert res.status_code == 200
    events = res.json()
    assert len(events) == 1
    assert events[0]["creator"] == "alice@example.com"
    assert events[0]["created_at"] is not None


def test_global_exception_handler_returns_json_500_and_keeps_serving(
    test_settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    app = create_app()
    app.dependency_overrides[get_settings] = lambda: test_settings
    client = TestClient(app, raise_server_exceptions=False)

    monkeypatch.setattr(
        "app.gcal.list_events",
        lambda _s, _e: (_ for _ in ()).throw(RuntimeError("unexpected boom")),
    )

    res1 = client.get("/events", headers={"Authorization": "Bearer mcp-secret-a"})
    assert res1.status_code == 500
    assert res1.json() == {"detail": "Internal server error", "error": "RuntimeError"}

    # Subsequent request still succeeds cleanly
    res2 = client.get("/health")
    assert res2.status_code == 200
    assert res2.json() == {"status": "ok"}


def test_missing_mongodb_uri_fails_startup_clearly(
    test_settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app import db

    db.get_mongo_client.cache_clear()
    monkeypatch.setattr("app.db.get_settings", lambda: test_settings)

    with pytest.raises(RuntimeError, match="MONGODB_URI"):
        db.ensure_indexes()


def test_mcp_endpoint_with_query_key_auth(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Missing/bad key -> 401
    unauth = client.post("/mcp?key=bad-key", json={"jsonrpc": "2.0", "id": 1, "method": "initialize"})
    assert unauth.status_code == 401

    # Initialize
    init_res = client.post(
        "/mcp?key=mcp-secret-a",
        json={
            "jsonrpc": "2.0",
            "id": 1,
            "method": "initialize",
            "params": {"protocolVersion": "2025-03-26"},
        },
    )
    assert init_res.status_code == 200
    assert init_res.headers.get("Mcp-Session-Id")
    assert init_res.json()["result"]["serverInfo"]["name"] == "shared-calendar-mcp"

    # tools/list
    list_res = client.post(
        "/mcp?key=mcp-secret-a",
        json={"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
    )
    assert list_res.status_code == 200
    tool_names = [t["name"] for t in list_res.json()["result"]["tools"]]
    assert {"list_events", "create_event", "update_event", "delete_event", "check_availability"} <= set(
        tool_names
    )

    # tools/call create_event conflict returns structured conflict + suggestions
    monkeypatch.setattr(
        "app.gcal.list_events",
        lambda _s, _e: [
            {
                "id": "gcal-1",
                "title": "Existing Meeting",
                "start": datetime(2026, 12, 3, 14, 0, tzinfo=IST),
                "end": datetime(2026, 12, 3, 15, 0, tzinfo=IST),
                "timezone": "Asia/Kolkata",
                "description": "",
                "creator": "alice@example.com",
            }
        ],
    )
    monkeypatch.setattr("app.db.log_conflict", lambda **_kwargs: None)

    call_res = client.post(
        "/mcp?key=mcp-secret-b",
        json={
            "jsonrpc": "2.0",
            "id": 3,
            "method": "tools/call",
            "params": {
                "name": "create_event",
                "arguments": {
                    "title": "Overlap Call",
                    "start": "2026-12-03T14:30:00+05:30",
                    "end": "2026-12-03T15:30:00+05:30",
                    "timezone": "Asia/Kolkata",
                },
            },
        },
    )
    assert call_res.status_code == 200
    result = call_res.json()["result"]
    assert result["isError"] is True
    assert '"conflict": true' in result["content"][0]["text"]
    assert "alice@example.com" in result["content"][0]["text"]
