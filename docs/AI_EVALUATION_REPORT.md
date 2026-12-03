# AI Evaluation Report

## (a) AI Coding Assistants Used & Prompting Approach

- **Primary coding agent**: Google Antigravity IDE agent (used to scaffold and iterate on the FastAPI backend, pure conflict engine, Google Calendar/MongoDB integrations, Streamable HTTP `/mcp` endpoint, Next.js + FullCalendar + NextAuth v4 frontend, test suites, and deployment docs).
- **Prompting strategy**:
  - Broke the system into vertical milestones with explicit constraints: backend pure conflict engine + FastAPI endpoints + test suite first, followed by OAuth/API smoke scripts, live debugging, frontend UI (explicitly banning any AI chatbot inside the web UI), and finally Railway/Vercel deployment & documentation.
  - Enforced strict boundaries in prompts (do not modify `.env`/`.env.example`, no hardcoded secrets, pure functions in `conflicts.py`, deterministic UTC comparisons, exact HTTP 409 payload shape).
- **TODO (Author Notes):** Add any additional AI tools used (e.g., `claude.ai` for connector testing / prompt iterations, specific prompt refinements, or manual time spent reviewing diffs).

---

## (b) Edge Cases / Bugs Introduced by AI-Generated Code & Fixes

1. **OAuth scope mismatch in `backend/app/gcal.py` (`invalid_scope`)**:
   - *Bug:* Initial AI-generated `gcal.py` requested the broad `https://www.googleapis.com/auth/calendar` scope when refreshing credentials, whereas the OAuth refresh token minted by `scripts/get_refresh_token.py` was issued only for `https://www.googleapis.com/auth/calendar.events` and `https://www.googleapis.com/auth/calendar.readonly`, causing Google's token endpoint to reject refreshes with `invalid_scope`.
   - *Fix:* Narrowed `CALENDAR_SCOPES` in `backend/app/gcal.py` to `["https://www.googleapis.com/auth/calendar.events", "https://www.googleapis.com/auth/calendar.readonly"]` to match the refresh token's granted scopes.

2. **Missing `MONGODB_URI` causing HTTP 500 after Google Calendar insert & dropped connections (`WinError 10054`)**:
   - *Bug:* `main.py` previously skipped MongoDB index initialization when `MONGODB_URI` was empty, allowing the server to boot and execute `gcal.insert_event` on `POST /events` before crashing in `db.upsert_event_metadata` with `RuntimeError: MONGODB_URI is not configured` (leaving an orphaned event on Google Calendar). Furthermore, without a global FastAPI exception handler, Starlette's `ServerErrorMiddleware` re-raised unhandled exceptions to Uvicorn after sending a plain-text 500, causing Uvicorn to drop keep-alive sockets (`httpcore.ReadError: [WinError 10054]`).
   - *Fix:*
     - Updated `backend/app/db.py` (`get_mongo_client`, `ensure_indexes`) to fail fast with a clear message naming `MONGODB_URI` and actively `ping` MongoDB during `lifespan` startup.
     - Added a global `@application.exception_handler(Exception)` in `backend/app/main.py` that logs the traceback (without headers/query strings/secrets) and returns a clean JSON 500 without tearing down connections.
     - Added compensating rollback (`gcal.delete_event`) in `backend/app/routes_events.py` (and `routes_mcp.py`) if MongoDB persistence fails after inserting a Google Calendar event.

3. **Windows Application Control blocking `.exe` launchers and native `.node` addons**:
   - *Bug:* Running `uvicorn.exe`, `pip.exe`, or `pytest.exe` directly was blocked by Windows Application Control policy; similarly, running Vitest failed on startup because Windows Application Control blocked `node_modules/@rollup/rollup-win32-x64-msvc/rollup.win32-x64-msvc.node`.
   - *Fix:* Standardized Python commands on `python -m uvicorn`, `python -m pytest`, and `python -m pip` (using `.venv\Scripts\python.exe`), invoked npm via `npm.cmd`, and switched the frontend test runner to pure-JavaScript Jest (`jest`, `jest-environment-jsdom`, `ts-jest`) with zero native `.node` dependencies.

4. **TODO (Author Notes):** Add any additional edge cases observed during manual OAuth testing, Railway/Vercel deployment, or `claude.ai` voice testing.

---

## (c) Automated Test Results

### Backend (`backend/`: `.\.venv\Scripts\python.exe -m pytest -v`)

```text
============================= test session starts =============================
platform win32 -- Python 3.12.10, pytest-9.2.0, pluggy-1.7.0 -- C:\Users\Home\shared-calendar-assessment\backend\.venv\Scripts\python.exe
cachedir: .pytest_cache
rootdir: C:\Users\Home\shared-calendar-assessment\backend
plugins: anyio-4.16.0
collecting ... collected 17 items

tests/test_api.py::test_health_endpoint PASSED                           [  5%]
tests/test_api.py::test_auth_requires_valid_credentials PASSED           [ 11%]
tests/test_api.py::test_create_event_success_and_conflict PASSED         [ 17%]
tests/test_api.py::test_patch_and_delete_event PASSED                    [ 23%]
tests/test_api.py::test_availability_endpoint PASSED                     [ 29%]
tests/test_api.py::test_google_id_token_auth_and_get_events_merge PASSED [ 35%]
tests/test_api.py::test_global_exception_handler_returns_json_500_and_keeps_serving PASSED [ 41%]
tests/test_api.py::test_missing_mongodb_uri_fails_startup_clearly PASSED [ 47%]
tests/test_api.py::test_mcp_endpoint_with_query_key_auth PASSED          [ 52%]
tests/test_conflicts.py::test_exact_overlap_is_conflict PASSED           [ 58%]
tests/test_conflicts.py::test_partial_overlap_identifies_holder PASSED   [ 64%]
tests/test_conflicts.py::test_back_to_back_is_not_conflict_both_orders PASSED [ 70%]
tests/test_conflicts.py::test_containment_is_conflict PASSED             [ 76%]
tests/test_conflicts.py::test_timezone_ist_utc_equivalence_and_naive_raises PASSED [ 82%]
tests/test_conflicts.py::test_suggest_slots_ist_working_hours_aligned_non_overlapping PASSED [ 88%]
tests/test_conflicts.py::test_suggest_slots_nearly_full_day_returns_what_fits PASSED [ 94%]
tests/test_conflicts.py::test_editing_event_excludes_itself PASSED       [100%]

======================== 17 passed, 1 warning in 2.83s ========================
```

_(Note: 8 pure conflict engine tests in `tests/test_conflicts.py`; 9 API/auth/MCP tests in `tests/test_api.py` with `app.gcal`, `app.db`, and `id_token.verify_oauth2_token` mocked.)_

### Frontend (`frontend/`: `npm.cmd test`)

```text
> shared-calendar-frontend@0.1.0 test
> jest

PASS tests/ConflictBanner.test.tsx
PASS tests/datetime.test.ts

Test Suites: 2 passed, 2 total
Tests:       10 passed, 10 total
Snapshots:   0 total
Time:        1.673 s
Ran all test suites.
```
