"""Live end-to-end API verification against a running FastAPI server."""

from __future__ import annotations

import os
import sys
from datetime import datetime, time, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import httpx
from dotenv import load_dotenv

BACKEND_DIR = Path(__file__).resolve().parent.parent
IST = ZoneInfo("Asia/Kolkata")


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
    day_start = datetime.combine(tomorrow, time(0, 0), tzinfo=IST)
    day_end = day_start + timedelta(days=1)

    t14 = datetime.combine(tomorrow, time(14, 0), tzinfo=IST)
    t14_30 = datetime.combine(tomorrow, time(14, 30), tzinfo=IST)
    t15 = datetime.combine(tomorrow, time(15, 0), tzinfo=IST)
    t15_30 = datetime.combine(tomorrow, time(15, 30), tzinfo=IST)
    t16 = datetime.combine(tomorrow, time(16, 0), tzinfo=IST)

    headers_a = {"Authorization": f"Bearer {token_a}"}
    headers_b = {"Authorization": f"Bearer {token_b}"}

    results: list[bool] = []
    event_a_id: str | None = None
    event_b_id: str | None = None

    with httpx.Client(base_url=base_url, timeout=30.0) as client:
        try:
            # a. User A books tomorrow 14:00-15:00 IST -> expect 201
            resp_a = client.post(
                "/events",
                headers=headers_a,
                json={
                    "title": "A: Design sync",
                    "start": t14.isoformat(),
                    "end": t15.isoformat(),
                    "timezone": "Asia/Kolkata",
                    "description": "Live API test event A",
                },
            )
            ok_a = resp_a.status_code == 201
            if ok_a:
                event_a_id = resp_a.json().get("id")
            _record(
                results,
                "a",
                ok_a,
                f"POST /events by User A returned {resp_a.status_code} (id={event_a_id})",
            )

            # b. User B books tomorrow 14:30-15:30 IST -> expect 409 naming User A + >=2 suggestions
            resp_b_conflict = client.post(
                "/events",
                headers=headers_b,
                json={
                    "title": "B: Overlapping sync",
                    "start": t14_30.isoformat(),
                    "end": t15_30.isoformat(),
                    "timezone": "Asia/Kolkata",
                    "description": "Expected conflict",
                },
            )
            conflict_body = resp_b_conflict.json() if resp_b_conflict.headers.get("content-type", "").startswith("application/json") else {}
            conflicts = conflict_body.get("conflicts", [])
            suggestions = conflict_body.get("suggestions", [])
            names_user_a = any(
                (user_a_email and c.get("creator", "").lower() == user_a_email)
                or c.get("id") == event_a_id
                for c in conflicts
            )
            ok_b = (
                resp_b_conflict.status_code == 409
                and conflict_body.get("conflict") is True
                and names_user_a
                and len(suggestions) >= 2
            )
            _record(
                results,
                "b",
                ok_b,
                f"POST /events overlap returned {resp_b_conflict.status_code}, "
                f"conflicts={len(conflicts)} (names_user_a={names_user_a}), suggestions={len(suggestions)}",
            )

            # c. User B books tomorrow 15:00-16:00 IST (back-to-back) -> expect 201
            resp_b_ok = client.post(
                "/events",
                headers=headers_b,
                json={
                    "title": "B: Back-to-back sync",
                    "start": t15.isoformat(),
                    "end": t16.isoformat(),
                    "timezone": "Asia/Kolkata",
                    "description": "Live API test event B",
                },
            )
            ok_c = resp_b_ok.status_code == 201
            if ok_c:
                event_b_id = resp_b_ok.json().get("id")
            _record(
                results,
                "c",
                ok_c,
                f"POST /events back-to-back by User B returned {resp_b_ok.status_code} (id={event_b_id})",
            )

            # d. GET /events for tomorrow shows both
            resp_list = client.get(
                "/events",
                headers=headers_a,
                params={"start": day_start.isoformat(), "end": day_end.isoformat()},
            )
            listed_ids = {ev.get("id") for ev in resp_list.json()} if resp_list.status_code == 200 else set()
            ok_d = (
                resp_list.status_code == 200
                and bool(event_a_id and event_a_id in listed_ids)
                and bool(event_b_id and event_b_id in listed_ids)
            )
            _record(
                results,
                "d",
                ok_d,
                f"GET /events returned {resp_list.status_code}, found_a={event_a_id in listed_ids}, found_b={event_b_id in listed_ids}",
            )
        finally:
            # e. Delete both events and confirm
            del_ok = True
            deleted_msgs: list[str] = []
            for label, eid, hdrs in [("A", event_a_id, headers_a), ("B", event_b_id, headers_b)]:
                if not eid:
                    del_ok = False
                    deleted_msgs.append(f"{label}:missing")
                    continue
                r_del = client.delete(f"/events/{eid}", headers=hdrs)
                if r_del.status_code != 200:
                    del_ok = False
                deleted_msgs.append(f"{label}:{r_del.status_code}")

            resp_after = client.get(
                "/events",
                headers=headers_a,
                params={"start": day_start.isoformat(), "end": day_end.isoformat()},
            )
            after_ids = {ev.get("id") for ev in resp_after.json()} if resp_after.status_code == 200 else set()
            still_present = [eid for eid in (event_a_id, event_b_id) if eid and eid in after_ids]
            ok_e = del_ok and resp_after.status_code == 200 and not still_present
            _record(
                results,
                "e",
                ok_e,
                f"DELETE ({', '.join(deleted_msgs)}), remaining={still_present}",
            )

    if not all(results):
        sys.exit(1)


if __name__ == "__main__":
    main()
