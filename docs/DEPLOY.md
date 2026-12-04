# Deployment Guide (Railway + Vercel + claude.ai)

## 1. Backend on Railway (Always-Warm, HTTPS)

1. Create a new Railway project from this GitHub repository and set the service **Root Directory** to `backend`.
2. Railway uses `backend/Dockerfile` (`python:3.12-slim`) and `backend/railway.json` (which sets `healthcheckPath` to `/health`).
   - `backend/Dockerfile` exposes port `8000` and runs a single start command binding to `0.0.0.0` on `${PORT:-8000}`. Set the Railway public domain target port to `8000` (or match your `PORT` environment variable if explicitly set).
3. **Keep the service always warm**: in Railway Service **Settings → Deploy**, ensure **Serverless / App Sleeping** is **disabled** (`numReplicas = 1`).
   - On startup, FastAPI `lifespan` runs a warm check (`ensure_indexes()` + `warm_credentials()`) that pings MongoDB and refreshes the cached Google OAuth2 token once.
   - `db.py` caches a single `MongoClient` (`@lru_cache`) so connections are pooled and reused across requests.
4. Set these exact **Railway Environment Variables** (never commit values):
   - `GOOGLE_CLIENT_ID`
   - `GOOGLE_CLIENT_SECRET`
   - `GOOGLE_REFRESH_TOKEN`
   - `SHARED_CALENDAR_ID`
   - `MONGODB_URI`
   - `MONGODB_DB`
   - `ALLOWED_EMAILS`
   - `MCP_TOKEN_USER_A`
   - `MCP_TOKEN_USER_B`
   - `FRONTEND_ORIGINS` (set to your Vercel HTTPS origin, e.g. `https://<frontend-domain>.vercel.app`)
   - `WORK_START` (`09:00`)
   - `WORK_END` (`18:00`)
   - `WORK_TZ` (`Asia/Kolkata`)
5. Generate a public HTTPS domain in Railway (`https://<backend>.up.railway.app`) and verify `GET https://<backend>/health` returns `{"status":"ok"}`.

## 2. Frontend on Vercel

1. Import this GitHub repository in Vercel and set **Root Directory** to `frontend`.
2. Framework Preset is **Next.js** (App Router). No custom `vercel.json` is required.
3. Set these exact **Vercel Environment Variables**:
   - `GOOGLE_CLIENT_ID`
   - `GOOGLE_CLIENT_SECRET`
   - `NEXTAUTH_URL` (set to `https://<frontend-domain>.vercel.app`)
   - `NEXTAUTH_SECRET` (random 32+ byte string)
   - `NEXT_PUBLIC_API_URL` (set to `https://<backend-domain>`)
   - `ALLOWED_EMAILS` (comma-separated allowed emails, e.g. `connectwithsne@gmail.com,snehibare@gmail.com`)
4. Update `FRONTEND_ORIGINS` on Railway to include `https://<frontend-domain>.vercel.app` (and `http://localhost:3000` if also testing locally).
5. In **Google Cloud Console → APIs & Services → Credentials → OAuth 2.0 Client**:
   - Add `https://<frontend-domain>.vercel.app/api/auth/callback/google` under **Authorized redirect URIs**.
   - Ensure both allowed emails are listed under **OAuth consent screen → Test users** while the app is in Testing status.

## 3. Connect MCP Server to claude.ai

Each user connects their own claude.ai account to the shared backend using their dedicated MCP token:

1. In **claude.ai**, open **Settings → Connectors → Add custom connector**.
2. Set **Remote MCP server URL**:
   - User A: `https://<backend>/mcp?key=<MCP_TOKEN_USER_A>`
   - User B: `https://<backend>/mcp?key=<MCP_TOKEN_USER_B>`
3. Save and enable the connector. Every tool call (`list_events`, `create_event`, `update_event`, `delete_event`, `check_availability`) executes as the mapped user in `ALLOWED_EMAILS`.
