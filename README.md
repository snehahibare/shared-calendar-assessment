# Shared Google Calendar System

A two-user shared Google Calendar platform combining:
1. **FastAPI Backend (`backend/`)**: Google Calendar v3 source of truth, pure UTC conflict & slot-suggestion engine, MongoDB metadata & conflict audit logs, Google ID token + MCP token authentication, and a Streamable HTTP `/mcp` server for `claude.ai`.
2. **Next.js Web UI (`frontend/`)**: App Router + TypeScript + Tailwind + FullCalendar (`timeGridWeek` / `timeGridDay`), NextAuth v4 Google Sign-In with automatic ID token refresh, creator badges, 4-second live polling, and 409 conflict resolution chips.

> **Design Note:** The frontend intentionally has **no AI chatbot, chat widget, or natural-language prompt box**. It is a clean manual scheduling UI; voice/AI scheduling lives in `claude.ai` via the backend `/mcp` connector.

## Live Deployment

- **Web UI (Vercel):** https://shared-calendar-assessment.vercel.app
- **Backend API & MCP Server (Railway):** https://shared-calendar-assessment-production-7ab24d48.up.railway.app
- **Backend Health Check:** https://shared-calendar-assessment-production-7ab24d48.up.railway.app/health

## Architecture

```mermaid
flowchart LR
    Claude["claude.ai Custom Connector"] -- "POST /mcp?key=MCP_TOKEN" --> API["FastAPI Backend (Railway)"]
    Browser["Next.js + FullCalendar UI (Vercel)"] -- "REST + Bearer Google id_token" --> API
    Browser -- "Google OAuth (openid email profile)" --> NextAuth["NextAuth v4"]
    API -- "CRUD + extendedProperties.private.creator" --> GCal["Google Calendar API (SHARED_CALENDAR_ID)"]
    API -- "Metadata + Conflict Logs" --> Mongo["MongoDB (sharedcal)"]
    API -- "Pure UTC overlap & 15-min slot engine" --> Engine["conflicts.py"]
```

## Features

- **Single Source of Truth**: Events are stored on one shared Google Calendar (`SHARED_CALENDAR_ID`) with creator ownership persisted in `extendedProperties.private.creator`.
- **Deterministic Conflict Engine**: Normalized UTC comparisons (`a_start < b_end and a_end > b_start`), back-to-back bookings allowed, and 15-minute aligned slot suggestions inside working hours (`09:00–18:00 Asia/Kolkata`).
- **Dual Authentication**:
  - Web UI: NextAuth v4 Google OAuth (`openid email profile`, offline refresh for `id_token`) restricted to `ALLOWED_EMAILS`.
  - MCP / Automation: Constant-time `MCP_TOKEN_USER_A` / `MCP_TOKEN_USER_B` (`Authorization: Bearer` or `?key=`) mapped to the first/second email in `ALLOWED_EMAILS`.
- **Live Sync UI**: Polls `GET /events` every 4 seconds (pausing when the tab is hidden), plus manual Refresh, timezone switching (`Asia/Kolkata`, `UTC`, browser timezone), and read-only enforcement for events created by the other user.

## Screenshots

- _Placeholder:_ `docs/screenshots/week-view.png` — Week view with User A (indigo) and User B (emerald) creator badges and legend.
- _Placeholder:_ `docs/screenshots/conflict-modal.png` — Event modal displaying the HTTP 409 red conflict banner and clickable 15-minute alternative slot chips.
- _Placeholder:_ `docs/screenshots/claude-connector.png` — `claude.ai` custom connector executing voice booking and resolving a cross-user conflict.

## Conflict & Slot-Suggestion Rules

- **Overlap formula**: Two intervals `[a_start, a_end)` and `[b_start, b_end)` conflict iff `a_start < b_end and a_end > b_start`.
- **Back-to-back allowed**: `14:00–15:00` and `15:00–16:00` do **not** conflict.
- **Timezone normalization**: All datetimes must include a timezone offset and are normalized to UTC internally; naive datetimes raise `ValueError`.
- **Working hours & alignment**: `suggest_slots` proposes up to 3 non-overlapping, 15-minute aligned slots within `WORK_START..WORK_END` (`09:00–18:00`) in `WORK_TZ` (`Asia/Kolkata`) on the same local day, sorted nearest to the requested start time first (with a `fewer_than_two` flag when fewer than 2 fit).
- **Self-exclusion on edits**: `PATCH /events/{id}` excludes the event being edited from conflict checks.

## Local Setup

### 1. Backend (`backend/`)

```bash
cd backend
python -m pip install -r requirements.txt
python -m uvicorn app.main:app --reload --port 8000
```

Run backend tests:

```bash
python -m pytest -v
```

### 2. Frontend (`frontend/`)

```bash
cd frontend
npm.cmd install
npm.cmd run dev
```

Run frontend tests and production build:

```bash
npm.cmd test
npm.cmd run build
```

## Environment Variables

### Backend (`backend/.env`)

| Variable | Description |
| --- | --- |
| `GOOGLE_CLIENT_ID` | Google OAuth 2.0 client ID |
| `GOOGLE_CLIENT_SECRET` | Google OAuth 2.0 client secret |
| `GOOGLE_REFRESH_TOKEN` | Offline refresh token with `calendar.events` & `calendar.readonly` scopes |
| `SHARED_CALENDAR_ID` | Target Google Calendar ID |
| `MONGODB_URI` | MongoDB connection URI |
| `MONGODB_DB` | MongoDB database name (default `sharedcal`) |
| `ALLOWED_EMAILS` | Comma-separated authorized emails (User A, User B) |
| `MCP_TOKEN_USER_A` | Secret connector token mapped to `ALLOWED_EMAILS[0]` |
| `MCP_TOKEN_USER_B` | Secret connector token mapped to `ALLOWED_EMAILS[1]` |
| `FRONTEND_ORIGINS` | Comma-separated allowed CORS origins |
| `WORK_START` | Workday start `HH:MM` (default `09:00`) |
| `WORK_END` | Workday end `HH:MM` (default `18:00`) |
| `WORK_TZ` | IANA working timezone (default `Asia/Kolkata`) |

### Frontend (`frontend/.env.local`)

| Variable | Description |
| --- | --- |
| `GOOGLE_CLIENT_ID` | Google OAuth 2.0 client ID |
| `GOOGLE_CLIENT_SECRET` | Google OAuth 2.0 client secret |
| `NEXTAUTH_URL` | Frontend base URL (`http://localhost:3000` locally) |
| `NEXTAUTH_SECRET` | Random secret for NextAuth JWT signing |
| `NEXT_PUBLIC_API_URL` | Backend base URL (`http://localhost:8000` locally) |
| `ALLOWED_EMAILS` | Comma-separated authorized emails |

## Deployment (Railway + Vercel)

See [docs/DEPLOY.md](docs/DEPLOY.md) for step-by-step Railway (always-warm Dockerized FastAPI) and Vercel (Next.js App Router) deployment instructions.

## Connecting the MCP Server to claude.ai

1. In **claude.ai**, go to **Settings → Connectors → Add custom connector**.
2. Enter the remote MCP URL for your user:
   `https://shared-calendar-assessment-production-7ab24d48.up.railway.app/mcp?key=<TOKEN>`
   (`TOKEN` = `MCP_TOKEN_USER_A` for User A, `MCP_TOKEN_USER_B` for User B).
3. Save and enable the connector to invoke `list_events`, `create_event`, `update_event`, `delete_event`, and `check_availability` from Claude.

## Reviewer Demo Access

- Sign in at https://shared-calendar-assessment.vercel.app using **Continue with Google** with one of the configured OAuth test accounts (`connectwithsne@gmail.com` or `snehibare@gmail.com`) listed in **Google Cloud Console → OAuth consent screen → Test users**.
- Passwords and secret tokens are never shared in the repository; reviewers testing with their own Google workspace can fork, add their own OAuth test user email to `ALLOWED_EMAILS`, and configure `backend/.env` and `frontend/.env.local`.
- **TODO (Author Notes):** Add any final reviewer notes or recording link here.
