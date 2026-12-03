---
name: calendar-assistant
description: Schedule, inspect, update, and remove events on the shared Google Calendar via the MCP backend tools while resolving cross-user conflicts cleanly in IST.
---

# Shared Calendar Assistant Workflow

Follow this workflow whenever a user asks to check availability, view events, book a meeting, reschedule, or cancel an event on the shared calendar.

## Registered MCP Tools

Use **only** the exact tools exposed by the backend MCP server (`backend/app/routes_mcp.py`):

- `list_events(start?, end?)`: List events from the shared Google Calendar in an ISO 8601 range with timezone offsets.
- `create_event(title, start, end, timezone?, description?)`: Book a new event. Automatically checks live Google Calendar conflicts and returns suggested slots on conflict.
- `update_event(event_id, title?, start?, end?, timezone?, description?)`: Edit an existing event, checking conflicts while excluding `event_id` itself.
- `delete_event(event_id)`: Delete an event by its Google Calendar `event_id`.
- `check_availability(date, duration_minutes?)`: Return up to 3 free 15-minute aligned slots within working hours (`09:00–18:00` `Asia/Kolkata`) for `date` (`YYYY-MM-DD`).

## Core Rules

1. **Resolve and confirm date/time before or with the action**:
   - Convert relative expressions (`"today"`, `"tomorrow"`, `"next Tuesday"`, `"2 PM"`) into explicit ISO 8601 timestamps with timezone offsets—defaulting to **IST (`Asia/Kolkata`, `+05:30`)** unless the user specifies another timezone.
   - Always state the resolved local date, start/end time, and timezone (`Asia/Kolkata` / IST) in your reply so there is no ambiguity.

2. **Call the matching MCP tools**:
   - Use `list_events` or `check_availability` to inspect schedules before proposing times.
   - Use `create_event`, `update_event`, or `delete_event` for mutations.

3. **Handle conflicts transparently (never double-book)**:
   - If `create_event` or `update_event` returns `conflict: true`:
     - Explicitly name the **conflict holder** (`creator`), the conflicting **event title**, and the **conflicting time range converted to IST (`Asia/Kolkata`)**.
     - Present the returned 15-minute aligned `suggestions` in IST as clear options (or call `check_availability` if more options on another day are needed).
     - **Do not book automatically**—ask the user to pick an alternative, then book the chosen slot on the **next turn** using `create_event` (or `update_event`).
   - Note: Back-to-back bookings (e.g., `14:00–15:00` and `15:00–16:00`) do not conflict.

4. **Disambiguate edits and deletes**:
   - Before calling `update_event` or `delete_event`, call `list_events` to obtain the exact `event_id` and verify details.
   - If multiple events match the user's description or the request is ambiguous (e.g., `"cancel my afternoon meeting"` when two afternoon events exist), list the candidate events (title, time range in IST, and creator) and **ask the user to clarify** before calling `update_event` or `delete_event`.
