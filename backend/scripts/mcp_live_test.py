"""Live Streamable HTTP MCP handshake and conflict verification against localhost:8000."""

from __future__ import annotations

import json
import os
import sys
from datetime import datetime, time, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import httpx
from dotenv import load_dotenv

BACKEND_DIR = Path(__file__).resolve().parent.parent
IST = ZoneInfo("Asia/Kolkata")
EXPECTED_TOOLS = {
    "list_events",
    "create_event",
    "update_event",
    "delete_event",
    "check_availability",
}


def _record(results: list[bool], step: str, ok: bool, detail: str) -> None:
    status = "PASS" if ok else "FAIL"
    print(f"[{status}] {step}: {detail}")
    results.append(ok)


def main() -> None:
    load_dotenv(BACKEND_DIR / ".env")
    base_url = os.getenv("API_BASE_URL", "http://localhost:8000").rstrip("/")
    token_a = os.getenv("MCP_TOKEN_USER_A", "").strip()
    token_b = os.getenv("MCP_TOKEN_USER_B", "").strip()
    allowed = [e.strip().lower() for e in os.getenv("ALLOWED_EMAILS", "").split(",") if e.strip()]

    if not token_a or not token_b:
        print("FAIL: MCP_TOKEN_USER_A and MCP_TOKEN_USER_B must be set in backend/.env")
        sys.exit(1)

    user_a_email = allowed[0] if len(allowed) >= 1 else ""
    tomorrow = (datetime.now(IST) + timedelta(days=1)).date()
    t14 = datetime.combine(tomorrow, time(14, 0), tzinfo=IST)
    t14_30 = datetime.combine(tomorrow, time(14, 30), tzinfo=IST)
    t15 = datetime.combine(tomorrow, time(15, 0), tzinfo=IST)
    t15_30 = datetime.combine(tomorrow, time(15, 30), tzinfo=IST)

    results: list[bool] = []
    created_event_ids: list[str] = []

    with httpx.Client(base_url=base_url, timeout=30.0) as client:
        # 1. Missing and wrong ?key= must return 401
        r_missing = client.post(
            "/mcp",
            json={"jsonrpc": "2.0", "id": 1, "method": "initialize"},
        )
        r_wrong = client.post(
            "/mcp",
            params={"key": "definitely-wrong-token"},
            json={"jsonrpc": "2.0", "id": 1, "method": "initialize"},
        )
        _record(
            results,
            "auth-401",
            r_missing.status_code == 401 and r_wrong.status_code == 401,
            f"missing_key={r_missing.status_code}, wrong_key={r_wrong.status_code}",
        )

        # 2. MCP initialize + notifications/initialized handshake
        r_init = client.post(
            "/mcp",
            params={"key": token_a},
            json={
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {
                    "protocolVersion": "2025-03-26",
                    "capabilities": {},
                    "clientInfo": {"name": "mcp-live-test", "version": "1.0"},
                },
            },
        )
        session_id = r_init.headers.get("Mcp-Session-Id", "")
        init_ok = (
            r_init.status_code == 200
            and bool(session_id)
            and r_init.json().get("result", {}).get("serverInfo", {}).get("name")
            == "shared-calendar-mcp"
        )
        r_notif = client.post(
            "/mcp",
            params={"key": token_a},
            headers={"Mcp-Session-Id": session_id},
            json={"jsonrpc": "2.0", "method": "notifications/initialized"},
        )
        _record(
            results,
            "initialize",
            init_ok and r_notif.status_code == 202,
            f"status={r_init.status_code}, session_id={bool(session_id)}, initialized_notif={r_notif.status_code}",
        )

        # 3. tools/list
        r_tools = client.post(
            "/mcp",
            params={"key": token_a},
            headers={"Mcp-Session-Id": session_id},
            json={"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
        )
        tools_data = r_tools.json().get("result", {}).get("tools", []) if r_tools.status_code == 200 else []
        tool_names = {t.get("name") for t in tools_data}
        _record(
            results,
            "tools/list",
            r_tools.status_code == 200 and EXPECTED_TOOLS <= tool_names,
            f"status={r_tools.status_code}, tools={sorted(tool_names)}",
        )

        try:
            # 4. User A calls create_event
            r_create_a = client.post(
                "/mcp",
                params={"key": token_a},
                headers={"Mcp-Session-Id": session_id},
                json={
                    "jsonrpc": "2.0",
                    "id": 3,
                    "method": "tools/call",
                    "params": {
                        "name": "create_event",
                        "arguments": {
                            "title": "MCP Live Test A",
                            "start": t14.isoformat(),
                            "end": t15.isoformat(),
                            "timezone": "Asia/Kolkata",
                            "description": "Created by scripts/mcp_live_test.py",
                        },
                    },
                },
            )
            res_a = r_create_a.json().get("result", {})
            payload_a = json.loads(res_a.get("content", [{}])[0].get("text", "{}"))
            event_a_id = payload_a.get("event", {}).get("id")
            if event_a_id:
                created_event_ids.append(event_a_id)
            _record(
                results,
                "create_event-user-a",
                r_create_a.status_code == 200 and not res_a.get("isError") and bool(event_a_id),
                f"created={payload_a.get('created')}, id={event_a_id}",
            )

            # 5. User B calls overlapping create_event -> conflict naming User A + >=2 suggestions
            r_init_b = client.post(
                "/mcp",
                params={"key": token_b},
                json={
                    "jsonrpc": "2.0",
                    "id": 10,
                    "method": "initialize",
                    "params": {"protocolVersion": "2025-03-26"},
                },
            )
            session_b = r_init_b.headers.get("Mcp-Session-Id", "")
            r_create_b = client.post(
                "/mcp",
                params={"key": token_b},
                headers={"Mcp-Session-Id": session_b},
                json={
                    "jsonrpc": "2.0",
                    "id": 11,
                    "method": "tools/call",
                    "params": {
                        "name": "create_event",
                        "arguments": {
                            "title": "MCP Live Test B Conflict",
                            "start": t14_30.isoformat(),
                            "end": t15_30.isoformat(),
                            "timezone": "Asia/Kolkata",
                        },
                    },
                },
            )
            res_b = r_create_b.json().get("result", {})
            payload_b = json.loads(res_b.get("content", [{}])[0].get("text", "{}"))
            conflicts = payload_b.get("conflicts", [])
            suggestions = payload_b.get("suggestions", [])
            names_holder = any(
                (user_a_email and c.get("creator", "").lower() == user_a_email)
                or c.get("id") == event_a_id
                for c in conflicts
            )
            if not res_b.get("isError") and payload_b.get("event", {}).get("id"):
                created_event_ids.append(payload_b["event"]["id"])
            _record(
                results,
                "create_event-user-b-conflict",
                r_create_b.status_code == 200
                and res_b.get("isError") is True
                and payload_b.get("conflict") is True
                and names_holder
                and len(suggestions) >= 2,
                f"conflict={payload_b.get('conflict')}, names_holder={names_holder}, suggestions={len(suggestions)}",
            )
        finally:
            # 6. Delete test event(s) via delete_event tool
            del_ok = bool(created_event_ids)
            deleted_ids: list[str] = []
            for eid in created_event_ids:
                r_del = client.post(
                    "/mcp",
                    params={"key": token_a},
                    headers={"Mcp-Session-Id": session_id},
                    json={
                        "jsonrpc": "2.0",
                        "id": 99,
                        "method": "tools/call",
                        "params": {"name": "delete_event", "arguments": {"event_id": eid}},
                    },
                )
                del_payload = json.loads(
                    r_del.json().get("result", {}).get("content", [{}])[0].get("text", "{}")
                )
                if r_del.status_code != 200 or not del_payload.get("deleted"):
                    del_ok = False
                else:
                    deleted_ids.append(eid)
            _record(
                results,
                "cleanup-delete_event",
                del_ok,
                f"deleted_ids={deleted_ids}",
            )

    if not all(results):
        sys.exit(1)


if __name__ == "__main__":
    main()
