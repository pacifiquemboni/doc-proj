"""
TokenService — secure token generation and signing URL construction.

Tokens use secrets.token_urlsafe(32) which provides 256 bits of entropy
(43 URL-safe characters). This exceeds the NIST recommendation of 128 bits
for session tokens and makes brute-force attacks computationally infeasible.

Signing URLs are constructed from SIGNING_BASE_URL so they can point to
the frontend SPA or a backend signing proxy — configurable via environment.
"""

import secrets
from datetime import UTC, datetime, timedelta

from app.core.config import settings


class TokenService:

    @staticmethod
    def generate_token() -> str:
        """
        Generate a cryptographically secure URL-safe token.
        43 characters, 256 bits of entropy.
        """
        return secrets.token_urlsafe(32)

    @staticmethod
    def signing_url(token: str) -> str:
        """
        Construct the full URL a recipient will open to sign.
        Points to SIGNING_BASE_URL/sign/{token}.
        """
        base = settings.SIGNING_BASE_URL.rstrip("/")
        return f"{base}/sign/{token}"

    @staticmethod
    def link_expiry(ttl_days: int | None = None) -> datetime:
        """Return the expiry datetime for a new signing link."""
        days = ttl_days if ttl_days is not None else settings.SIGNING_LINK_TTL_DAYS
        return datetime.now(UTC) + timedelta(days=days)

    @staticmethod
    def session_expiry(ttl_days: int | None = None) -> datetime | None:
        """
        Return the expiry datetime for a session, or None if sessions never expire
        (SESSION_TTL_DAYS=0).
        """
        days = ttl_days if ttl_days is not None else settings.SESSION_TTL_DAYS
        if days == 0:
            return None
        return datetime.now(UTC) + timedelta(days=days)


_token_service = TokenService()
