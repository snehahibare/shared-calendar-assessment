"""Obtain a Google OAuth2 refresh token for the shared calendar backend."""

from __future__ import annotations

import os
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from dotenv import load_dotenv
from google_auth_oauthlib.flow import Flow

REDIRECT_URI = "http://localhost:8000/auth/callback"
SCOPES = [
    "https://www.googleapis.com/auth/calendar.events",
    "https://www.googleapis.com/auth/calendar.readonly",
]


def _load_client_credentials() -> tuple[str, str]:
    env_path = Path(__file__).resolve().parent.parent / ".env"
    load_dotenv(env_path)
    client_id = os.getenv("GOOGLE_CLIENT_ID", "").strip()
    client_secret = os.getenv("GOOGLE_CLIENT_SECRET", "").strip()
    if not client_id or not client_secret:
        raise RuntimeError("GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET must be set in backend/.env")
    return client_id, client_secret


def main() -> None:
    client_id, client_secret = _load_client_credentials()
    client_config = {
        "web": {
            "client_id": client_id,
            "client_secret": client_secret,
            "auth_uri": "https://accounts.google.com/o/oauth2/auth",
            "token_uri": "https://oauth2.googleapis.com/token",
            "redirect_uris": [REDIRECT_URI],
        }
    }

    flow = Flow.from_client_config(
        client_config=client_config,
        scopes=SCOPES,
        redirect_uri=REDIRECT_URI,
    )
    auth_url, expected_state = flow.authorization_url(
        access_type="offline",
        prompt="consent",
    )

    captured: dict[str, str | None] = {"code": None, "error": None, "state": None}

    class CallbackHandler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:  # noqa: N802
            parsed = urlparse(self.path)
            if parsed.path != "/auth/callback":
                self.send_response(404)
                self.end_headers()
                return

            params = parse_qs(parsed.query)
            captured["error"] = params.get("error", [None])[0]
            captured["code"] = params.get("code", [None])[0]
            captured["state"] = params.get("state", [None])[0]

            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            if captured["error"]:
                self.wfile.write(b"<h1>Authorization failed. Check your terminal.</h1>")
            else:
                self.wfile.write(
                    b"<h1>Authorization complete. You may close this window and return to the terminal.</h1>"
                )

        def log_message(self, format: str, *args: object) -> None:  # noqa: A002
            return

    print("Open the following URL in your browser to authorize Google Calendar access:\n")
    print(auth_url)
    print("\nWaiting for OAuth callback on http://localhost:8000/auth/callback ...")

    server = HTTPServer(("localhost", 8000), CallbackHandler)
    try:
        while captured["code"] is None and captured["error"] is None:
            server.handle_request()
    finally:
        server.server_close()

    if captured["error"]:
        raise RuntimeError(f"OAuth authorization returned an error: {captured['error']}")
    if captured["state"] and captured["state"] != expected_state:
        raise RuntimeError("OAuth state mismatch; aborting token exchange")
    if not captured["code"]:
        raise RuntimeError("No authorization code received")

    flow.fetch_token(code=captured["code"])
    refresh_token = flow.credentials.refresh_token
    if not refresh_token:
        raise RuntimeError(
            "Google did not return a refresh_token. Revoke previous app access in Google Account "
            "permissions and re-run with prompt=consent."
        )

    print(f"\nGOOGLE_REFRESH_TOKEN={refresh_token}")


if __name__ == "__main__":
    main()
