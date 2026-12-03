"""Streamable HTTP MCP endpoint (/mcp) for claude.ai custom connector access."""

from __future__ import annotations

import json
import uuid
from datetime import date, datetime, time, timedelta
from typing import Any

from fastapi import APIRouter, Depends, Header, Request, Response, status
from fastapi.responses import JSONResponse

from app import db, gcal
from app.auth import get_current_user
from app.config import Settings, get_settings
from app.conflicts import suggest_slots
from app.models import EventCreate, EventUpdate
from app.routes_events import _merge_event_with_metadata, check_conflicts_payload

router = APIRouter()

MCP_PROTOCOL_VERSION = "2025-03-26"

MCP_TOOLS: list[dict[str, Any]] = [
    {
        "name": "list_events",
        "description": "List events from the shared Google Calendar in a timezone-aware ISO 8601 range.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "start": {
                    "type": "string",
                    "description": "ISO 8601 start datetime with offset (defaults to start of today in WORK_TZ).",
                },
                "end": {
                    "type": "string",
                    "description": "ISO 8601 end datetime with offset (defaults to 7 days after start).",
                },
            },
        },
    },
    {
        "name": "create_event",
        "description": (
            "Book an event on the shared Google Calendar. Checks conflicts against live events "
            "and returns suggested 15-minute aligned slots if a conflict exists."
        ),
        "inputSchema": {
            "type": "object",
            "required": ["title", "start", "end"],
            "properties": {
                "title": {"type": "string", "description": "Event title."},
                "start": {"type": "string", "description": "ISO 8601 start datetime with offset."},
                "end": {"type": "string", "description": "ISO 8601 end datetime with offset."},
                "timezone": {
                    "type": "string",
                    "description": "IANA timezone name (defaults to Asia/Kolkata).",
                },
                "description": {"type": "string", "description": "Optional event description."},
            },
        },
    },
    {
        "name": "update_event",
        "description": "Update an existing event by ID, checking conflicts excluding the event itself.",
        "inputSchema": {
            "type": "object",
            "required": ["event_id"],
            "properties": {
                "event_id": {"type": "string", "description": "Google Calendar event ID."},
                "title": {"type": "string"},
                "start": {"type": "string", "description": "ISO 8601 start datetime with offset."},
                "end": {"type": "string", "description": "ISO 8601 end datetime with offset."},
                "timezone": {"type": "string"},
                "description": {"type": "string"},
            },
        },
    },
    {
        "name": "delete_event",
        "description": "Delete an event by ID from Google Calendar and mark it deleted in MongoDB.",
        "inputSchema": {
            "type": "object",
            "required": ["event_id"],
            "properties": {
                "event_id": {"type": "string", "description": "Google Calendar event ID."},
            },
        },
    },
    {
        "name": "check_availability",
        "description": "Return up to 3 free 15-minute aligned slots within working hours for a date.",
        "inputSchema": {
            "type": "object",
            "required": ["date"],
            "properties": {
                "date": {"type": "string", "description": "Local date YYYY-MM-DD."},
                "duration_minutes": {
                    "type": "integer",
                    "description": "Desired slot duration in minutes (default 30).",
                    "default": 30,
                },
            },
        },
    },
]


def _jsonrpc_result(req_id: Any, result: Any) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": req_id, "result": result}


def _jsonrpc_error(req_id: Any, code: int, message: str) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": req_id, "error": {"code": code, "message": message}}


def _tool_text(payload: Any, is_error: bool = False) -> dict[str, Any]:
    return {
        "content": [{"type": "text", "text": json.dumps(payload, default=str)}],
        "isError": is_error,
    }


def _parse_aware_iso(raw: str) -> datetime:
    normalized = raw[:-1] + "+00:00" if raw.endswith("Z") else raw
    dt = datetime.fromisoformat(normalized)
    if dt.tzinfo is None or dt.utcoffset() is None:
        raise ValueError("Datetime must include a timezone offset")
    return dt


def _execute_tool(
    name: str,
    args: dict[str, Any],
    current_user: str,
    settings: Settings,
) -> dict[str, Any]:
    if name == "list_events":
        start = (
            _parse_aware_iso(args["start"])
            if args.get("start")
            else datetime.combine(
                datetime.now(settings.work_zoneinfo).date(),
                time(0, 0),
                tzinfo=settings.work_zoneinfo,
            )
        )
        end = _parse_aware_iso(args["end"]) if args.get("end") else start + timedelta(days=7)
        events = gcal.list_events(start, end)
        meta_map = db.get_event_metadata_map([ev["id"] for ev in events])
        merged = [
            _merge_event_with_metadata(ev, meta_map.get(ev["id"])).model_dump(mode="json")
            for ev in events
        ]
        return _tool_text({"events": merged, "authenticated_as": current_user})

    if name == "create_event":
        payload = EventCreate(
            title=args["title"],
            start=args["start"],
            end=args["end"],
            timezone=args.get("timezone") or settings.work_tz,
            description=args.get("description") or "",
        )
        conflict = check_conflicts_payload(
            req_start=payload.start,
            req_end=payload.end,
            req_title=payload.title,
            current_user=current_user,
            settings=settings,
            action="create",
        )
        if conflict is not None:
            return _tool_text(conflict.model_dump(mode="json"), is_error=True)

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
            try:
                gcal.delete_event(created["id"])
            except Exception:
                pass
            raise
        out = _merge_event_with_metadata(created, meta).model_dump(mode="json")
        return _tool_text({"created": True, "event": out})

    if name == "update_event":
        event_id = str(args["event_id"])
        existing = gcal.get_event(event_id)
        payload = EventUpdate(
            title=args.get("title"),
            start=args.get("start"),
            end=args.get("end"),
            timezone=args.get("timezone"),
            description=args.get("description"),
        )
        new_start = payload.start if payload.start is not None else existing["start"]
        new_end = payload.end if payload.end is not None else existing["end"]
        new_title = payload.title if payload.title is not None else existing["title"]
        new_tz = payload.timezone or existing.get("timezone") or settings.work_tz
        if new_end <= new_start:
            return _tool_text({"error": "end must be strictly after start"}, is_error=True)

        conflict = check_conflicts_payload(
            req_start=new_start,
            req_end=new_end,
            req_title=new_title,
            current_user=current_user,
            settings=settings,
            action="update",
            exclude_id=event_id,
        )
        if conflict is not None:
            return _tool_text(conflict.model_dump(mode="json"), is_error=True)

        updated = gcal.patch_event(
            event_id,
            title=payload.title,
            start=payload.start,
            end=payload.end,
            timezone_str=payload.timezone,
            description=payload.description,
        )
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
        return _tool_text(
            {"updated": True, "event": _merge_event_with_metadata(updated, meta).model_dump(mode="json")}
        )

    if name == "delete_event":
        event_id = str(args["event_id"])
        gcal.delete_event(event_id)
        db.mark_event_deleted(event_id, deleted_by=current_user)
        return _tool_text({"deleted": True, "id": event_id})

    if name == "check_availability":
        target_date = date.fromisoformat(str(args["date"]))
        duration_minutes = int(args.get("duration_minutes", 30))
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
        return _tool_text(
            {
                "date": target_date.isoformat(),
                "timezone": settings.work_tz,
                "duration_minutes": duration_minutes,
                "slots": [
                    {"start": s["start"].isoformat(), "end": s["end"].isoformat()}
                    for s in result["slots"]
                ],
                "fewer_than_two": result["fewer_than_two"],
            }
        )

    raise KeyError(f"Unknown tool: {name}")


@router.get("/mcp")
def mcp_get(
    accept: str | None = Header(default=None),
    current_user: str = Depends(get_current_user),
) -> Response:
    """Respond to Streamable HTTP GET probes on /mcp."""
    _ = current_user
    if accept and "text/event-stream" in accept:
        return Response(
            status_code=status.HTTP_405_METHOD_NOT_ALLOWED,
            headers={"Allow": "POST, DELETE"},
        )
    return JSONResponse({"name": "shared-calendar-mcp", "status": "ok"})


@router.delete("/mcp")
def mcp_delete(current_user: str = Depends(get_current_user)) -> dict[str, Any]:
    """Handle Streamable HTTP session termination."""
    _ = current_user
    return {"closed": True}


@router.post("/mcp")
async def mcp_post(
    request: Request,
    mcp_session_id: str | None = Header(default=None),
    current_user: str = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
) -> Response:
    """Handle JSON-RPC 2.0 MCP requests over Streamable HTTP."""
    try:
        body = await request.json()
    except Exception:
        return JSONResponse(
            status_code=status.HTTP_400_BAD_REQUEST,
            content=_jsonrpc_error(None, -32700, "Parse error"),
        )

    if not isinstance(body, dict):
        return JSONResponse(
            status_code=status.HTTP_400_BAD_REQUEST,
            content=_jsonrpc_error(None, -32600, "Invalid Request"),
        )

    method = body.get("method")
    req_id = body.get("id")
    params = body.get("params") if isinstance(body.get("params"), dict) else {}

    # JSON-RPC notifications have no id and expect 202 Accepted.
    if req_id is None:
        return Response(status_code=status.HTTP_202_ACCEPTED)

    session_id = mcp_session_id or uuid.uuid4().hex
    headers = {"Mcp-Session-Id": session_id}

    if method == "initialize":
        requested_version = params.get("protocolVersion")
        version = (
            requested_version
            if requested_version in {"2024-11-05", "2025-03-26"}
            else MCP_PROTOCOL_VERSION
        )
        return JSONResponse(
            content=_jsonrpc_result(
                req_id,
                {
                    "protocolVersion": version,
                    "capabilities": {"tools": {"listChanged": False}},
                    "serverInfo": {"name": "shared-calendar-mcp", "version": "1.0.0"},
                },
            ),
            headers=headers,
        )

    if method == "ping":
        return JSONResponse(content=_jsonrpc_result(req_id, {}), headers=headers)

    if method == "tools/list":
        return JSONResponse(
            content=_jsonrpc_result(req_id, {"tools": MCP_TOOLS}),
            headers=headers,
        )

    if method == "tools/call":
        tool_name = params.get("name")
        arguments = params.get("arguments") if isinstance(params.get("arguments"), dict) else {}
        if not tool_name:
            return JSONResponse(
                content=_jsonrpc_error(req_id, -32602, "Missing tool name"),
                headers=headers,
            )
        try:
            result = _execute_tool(str(tool_name), arguments, current_user, settings)
            return JSONResponse(content=_jsonrpc_result(req_id, result), headers=headers)
        except KeyError as exc:
            return JSONResponse(
                content=_jsonrpc_error(req_id, -32601, str(exc)),
                headers=headers,
            )
        except gcal.EventNotFoundError as exc:
            return JSONResponse(
                content=_jsonrpc_result(req_id, _tool_text({"error": str(exc)}, is_error=True)),
                headers=headers,
            )
        except Exception as exc:
            return JSONResponse(
                content=_jsonrpc_result(
                    req_id,
                    _tool_text({"error": str(exc)}, is_error=True),
                ),
                headers=headers,
            )

    return JSONResponse(
        content=_jsonrpc_error(req_id, -32601, f"Method not found: {method}"),
        headers=headers,
    )
