"""
Security utilities — JWT token management and password hashing.

JWT design:
  Access token  — 15-minute lifetime, stateless, carries user_id + org_id + role.
  Refresh token — 7-day lifetime, only the SHA-256 hash is stored in the DB.
                  On every use the old token is revoked and a new pair issued
                  (rotation prevents token replay after theft).

Password hashing:
  bcrypt via passlib. Cost factor 12.
  Never store or log plaintext passwords.

API key hashing:
  SHA-256. The raw key is shown once on creation; only the hash lives in the DB.
"""

import hashlib
import secrets
import uuid
from datetime import UTC, datetime, timedelta
from typing import Optional

import bcrypt as _bcrypt
from jose import JWTError, jwt

from app.core.config import settings

# ── Password hashing (bcrypt 4/5 direct API — no passlib dependency) ─────────

_BCRYPT_ROUNDS = 12


def hash_password(plain: str) -> str:
    return _bcrypt.hashpw(plain.encode(), _bcrypt.gensalt(rounds=_BCRYPT_ROUNDS)).decode()


def verify_password(plain: str, hashed: str) -> bool:
    try:
        return _bcrypt.checkpw(plain.encode(), hashed.encode())
    except Exception:
        return False


def validate_password_strength(plain: str) -> list[str]:
    """Return a list of failed requirements. Empty list = password is acceptable."""
    errors: list[str] = []
    if len(plain) < 8:
        errors.append("Must be at least 8 characters.")
    if not any(c.isupper() for c in plain):
        errors.append("Must contain at least one uppercase letter.")
    if not any(c.isdigit() for c in plain):
        errors.append("Must contain at least one digit.")
    if not any(c in "!@#$%^&*()-_=+[]{}|;:',.<>?/`~" for c in plain):
        errors.append("Must contain at least one special character.")
    return errors


# ── JWT ───────────────────────────────────────────────────────────────────────

def _now() -> datetime:
    return datetime.now(UTC)


def create_access_token(
    user_id: uuid.UUID,
    organization_id: uuid.UUID,
    role: str,
    extra: Optional[dict] = None,
) -> str:
    expire = _now() + timedelta(minutes=settings.JWT_ACCESS_TOKEN_EXPIRE_MINUTES)
    payload: dict = {
        "sub": str(user_id),
        "org": str(organization_id),
        "role": role,
        "type": "access",
        "jti": str(uuid.uuid4()),
        "iat": _now(),
        "exp": expire,
        **(extra or {}),
    }
    return jwt.encode(payload, settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM)


def create_refresh_token(user_id: uuid.UUID) -> tuple[str, datetime]:
    """Returns (raw_token, expires_at). Store hash_token(raw) in DB, never the raw value."""
    expire = _now() + timedelta(days=settings.JWT_REFRESH_TOKEN_EXPIRE_DAYS)
    payload: dict = {
        "sub": str(user_id),
        "type": "refresh",
        "jti": str(uuid.uuid4()),
        "iat": _now(),
        "exp": expire,
    }
    raw = jwt.encode(payload, settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM)
    return raw, expire


def decode_access_token(token: str) -> dict:
    """Raises jose.JWTError on expired, bad signature, or wrong type."""
    payload = jwt.decode(token, settings.JWT_SECRET_KEY, algorithms=[settings.JWT_ALGORITHM])
    if payload.get("type") != "access":
        raise JWTError("Not an access token.")
    return payload


def decode_refresh_token(token: str) -> dict:
    payload = jwt.decode(token, settings.JWT_SECRET_KEY, algorithms=[settings.JWT_ALGORITHM])
    if payload.get("type") != "refresh":
        raise JWTError("Not a refresh token.")
    return payload


def decode_service_token(token: str) -> dict:
    """
    Decode a short-lived token minted by prop-backend on behalf of an
    already-authenticated propflow user. Signed with INTERNAL_SERVICE_SECRET
    (shared with prop-backend), never with JWT_SECRET_KEY.

    Expected claims: sub (propflow user uuid), org (propflow organization
    uuid), role, email, type="service".
    Raises jose.JWTError on expired, bad signature, or wrong type.
    """
    payload = jwt.decode(
        token, settings.INTERNAL_SERVICE_SECRET, algorithms=[settings.JWT_ALGORITHM]
    )
    if payload.get("type") != "service":
        raise JWTError("Not a service token.")
    return payload


# ── Generic token hashing ─────────────────────────────────────────────────────

def hash_token(raw: str) -> str:
    """SHA-256 hex digest — used for refresh tokens, API keys, invitations."""
    return hashlib.sha256(raw.encode()).hexdigest()


# ── API keys ──────────────────────────────────────────────────────────────────

_API_KEY_PREFIX = "dk_live_"


def generate_api_key() -> tuple[str, str]:
    """
    Returns (raw_key, key_hash).
    Display raw_key to the user exactly once. Store only key_hash.
    """
    raw = f"{_API_KEY_PREFIX}{secrets.token_urlsafe(32)}"
    return raw, hash_token(raw)


# ── Invitation / password-reset tokens ───────────────────────────────────────

def generate_secure_token() -> tuple[str, str]:
    """Returns (raw_token, token_hash) for invitation and password-reset emails."""
    raw = secrets.token_urlsafe(32)
    return raw, hash_token(raw)
