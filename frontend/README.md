# Shared Calendar Frontend

Next.js (App Router, TypeScript, Tailwind CSS) frontend using FullCalendar and NextAuth v4 (Google OAuth) to view and manage events on the shared Google Calendar.

## Environment Variables

Copy `frontend/.env.example` to `frontend/.env.local` and configure:

- `GOOGLE_CLIENT_ID`: Google OAuth 2.0 client ID (matching the backend's `GOOGLE_CLIENT_ID`).
- `GOOGLE_CLIENT_SECRET`: Google OAuth 2.0 client secret.
- `NEXTAUTH_URL`: Frontend URL (e.g. `http://localhost:3000`).
- `NEXTAUTH_SECRET`: Random secret used by NextAuth to encrypt session JWTs.
- `NEXT_PUBLIC_API_URL`: FastAPI backend base URL (e.g. `http://localhost:8000`).
- `ALLOWED_EMAILS`: Comma-separated list of Google accounts allowed to sign in (`connectwithsne@gmail.com,snehibare@gmail.com`).

Make sure Google Cloud Console has `http://localhost:3000/api/auth/callback/google` configured as an authorized redirect URI for `GOOGLE_CLIENT_ID`.

## Run Locally

1. Install dependencies:

   ```bash
   cd frontend
   npm install
   ```

2. Start the development server on port `3000`:

   ```bash
   npm run dev
   ```

3. Run tests and production build check:

   ```bash
   npm test
   npm run build
   ```

## How It Talks to the Backend

1. Users sign in with Google via NextAuth (`openid email profile`, `access_type=offline`, `prompt=consent`).
2. NextAuth validates the user's email against `ALLOWED_EMAILS`, stores the Google `id_token` and `refresh_token` in the encrypted NextAuth JWT, and automatically refreshes the `id_token` before expiry.
3. The browser sends the user's `id_token` as `Authorization: Bearer <id_token>` via `frontend/lib/api.ts` to the FastAPI backend (`NEXT_PUBLIC_API_URL`):
   - `GET /events?start=&end=` (polled every 4 seconds while the tab is visible, plus manual Refresh)
   - `POST /events` (returns `201` on success, or `409` with conflicts and suggested slots)
   - `PATCH /events/{id}` and `DELETE /events/{id}` (available only for events created by the signed-in user)
