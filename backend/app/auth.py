"""Authentication dependency supporting Google ID tokens and MCP tokens."""

from __future__ import annotations

import hmac
from typing import Annotated

from fastapi import Depends, Header, HTTPException, Query, status
from google.auth.transport import requests as google_requests
from google.oauth2 import id_token

from app.config import Settings, get_settings


def _match_mcp_token(token: str, settings: Settings) -> str | None:
    """Return the mapped email if token matches a configured MCP token, else None."""
    token_bytes = token.encode("utf-8")
    candidates = [
        (settings.mcp_token_user_a, 0),
        (settings.mcp_token_user_b, 1),
    ]
    for expected, email_index in candidates:
        if expected and hmac.compare_digest(token_bytes, expected.encode("utf-8")):
            if email_index >= len(settings.allowed_emails):
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Allowed email mapping is not configured for this token",
                )
            return settings.allowed_emails[email_index]
    return None


def _verify_google_token(token: str, settings: Settings) -> str:
    """Verify a Google ID token and return the authorized email address."""
    if not settings.google_client_id:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="GOOGLE_CLIENT_ID is not configured",
        )
    try:
        idinfo = id_token.verify_oauth2_token(
            token,
            google_requests.Request(),
            settings.google_client_id,
        )
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid Google ID token",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc

    email = str(idinfo.get("email", "")).strip().lower()
    if not email or idinfo.get("email_verified") is False:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Verified email claim missing from token",
        )
    if email not in settings.allowed_emails:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Email is not in ALLOWED_EMAILS",
        )
    return email


def get_current_user(
    authorization: Annotated[str | None, Header()] = None,
    key: Annotated[str | None, Query()] = None,
    settings: Settings = Depends(get_settings),
) -> str:
    """Authenticate the caller via Bearer token (Google ID or MCP) or ?key= MCP token."""
    if authorization:
        scheme, _, token = authorization.strip().partition(" ")
        if scheme.lower() != "bearer" or not token.strip():
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid Authorization header",
                headers={"WWW-Authenticate": "Bearer"},
            )
        token = token.strip()
        mcp_email = _match_mcp_token(token, settings)
        if mcp_email is not None:
            return mcp_email
        return _verify_google_token(token, settings)

    if key:
        mcp_email = _match_mcp_token(key.strip(), settings)
        if mcp_email is not None:
            return mcp_email
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid API key",
        )

    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Missing authentication credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )
