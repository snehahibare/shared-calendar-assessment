# Shared Google Calendar Backend

FastAPI backend for managing a shared Google Calendar with conflict detection, slot suggestions, and MongoDB metadata/audit logging.

## Run locally

1. Ensure `backend/.env` is configured based on `backend/.env.example`.
2. Activate the virtual environment and install dependencies:

   ```bash
   cd backend
   python -m pip install -r requirements.txt
   ```

3. Start the API server:

   ```bash
   uvicorn app.main:app --reload --port 8000
   ```

4. Run the test suite:

   ```bash
   pytest
   ```

## Helper scripts

Run these from the `backend/` directory (with the virtual environment active):

1. **Obtain a Google OAuth refresh token** (requires `GOOGLE_CLIENT_ID` and `GOOGLE_CLIENT_SECRET` in `backend/.env`, with `http://localhost:8000/auth/callback` authorized as a redirect URI in Google Cloud Console; stop the API server first so port `8000` is free):

   ```bash
   python scripts/get_refresh_token.py
   ```

   Open the printed authorization URL in your browser. After consent, the script prints `GOOGLE_REFRESH_TOKEN=<token>` to stdout without writing it to disk.

2. **Google Calendar credential & CRUD smoke test** (creates a 1-hour `"SMOKE TEST"` event on `SHARED_CALENDAR_ID`, prints up to 5 upcoming events, and deletes the test event):

   ```bash
   python scripts/smoke_test.py
   ```

3. **Live end-to-end API test** (requires the FastAPI server running on `http://localhost:8000` and `MCP_TOKEN_USER_A` / `MCP_TOKEN_USER_B` set in `backend/.env`):

   ```bash
   python scripts/live_api_test.py
   ```
