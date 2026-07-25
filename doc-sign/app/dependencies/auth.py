"""
FastAPI dependency injection for authentication and authorization.

Usage in routes:
    @router.get("/documents")
    async def list_docs(
        current_user: CurrentUser = Depends(get_current_user),
        db: AsyncSession = Depends(get_db),
    ): ...

    @router.delete("/documents/{id}")
    async def delete_doc(
        _: None = Depends(require_permission("document.delete")),
        current_user: CurrentUser = Depends(get_current_user),
        db: AsyncSession = Depends(get_db),
    ): ...

Two auth methods are supported:
  Bearer JWT: Authorization: Bearer <access_token>
  API key:    Authorization: Bearer dk_live_<key>
              X-API-Key: dk_live_<key>
"""

import uuid
from dataclasses import dataclass
from typing import Optional

from fastapi import Depends, HTTPException, Request, Security, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import decode_access_token, decode_service_token, hash_token
from app.database.db import get_db
from app.models.organization import ApiKey
from app.models.users import User
from app.repositories.organization_repository import OrganizationRepository

_repo = OrganizationRepository()
_bearer = HTTPBearer(auto_error=False)

_API_KEY_PREFIX = "dk_live_"


@dataclass
class CurrentUser:
    """Injected into route handlers via Depends(get_current_user)."""
    user_id: uuid.UUID
    organization_id: uuid.UUID
    role: str
    email: str
    # Permissions are loaded lazily via require_permission()
    _permissions: Optional[list[str]] = None


async def get_current_user(
    request: Request,
    credentials: Optional[HTTPAuthorizationCredentials] = Security(_bearer),
    db: AsyncSession = Depends(get_db),
) -> CurrentUser:
    """
    Validates the incoming request's credentials.

    Accepts:
      1. Service token minted by prop-backend (Authorization: Bearer eyJ...,
         type="service") — the trusted path for all tenant-scoped calls
         (upload, list, download, delete). No local DB lookup: prop-backend
         has already authenticated the user and resolved their org/property/
         unit access before calling doc-sign.
      2. Bearer JWT access token issued by doc-sign's own /auth/login — legacy
         path, only relevant to flows doc-sign still owns end-to-end (e.g.
         signer sessions), not organization/property/unit scoped resources.
      3. API key in Authorization  (Authorization: Bearer dk_live_...)
      4. API key in X-API-Key      (X-API-Key: dk_live_...)
    """
    # Check for API key first (X-API-Key header takes priority)
    raw_key = request.headers.get("X-API-Key")
    if raw_key and raw_key.startswith(_API_KEY_PREFIX):
        return await _auth_via_api_key(db, raw_key)

    if credentials is None:
        _unauthorized("Missing authentication credentials.")

    token = credentials.credentials  # type: ignore[union-attr]

    if token.startswith(_API_KEY_PREFIX):
        return await _auth_via_api_key(db, token)

    service_user = _try_auth_via_service_token(token)
    if service_user is not None:
        return service_user

    return await _auth_via_jwt(db, token)


def _try_auth_via_service_token(token: str) -> Optional[CurrentUser]:
    """Returns a CurrentUser if `token` is a valid prop-backend service token, else None."""
    try:
        payload = decode_service_token(token)
    except JWTError:
        return None

    return CurrentUser(
        user_id=uuid.UUID(payload["sub"]),
        organization_id=uuid.UUID(payload["org"]),
        role=payload.get("role", "Member"),
        email=payload.get("email", ""),
    )


async def _auth_via_jwt(db: AsyncSession, token: str) -> CurrentUser:
    try:
        payload = decode_access_token(token)
    except JWTError as exc:
        _unauthorized(f"Token validation failed: {exc}")

    user_id = uuid.UUID(payload["sub"])
    org_id = uuid.UUID(payload["org"])
    role = payload.get("role", "Member")

    # Light existence check — avoids a DB hit on every request by trusting the JWT
    # In high-security contexts, verify user.status here too.
    user = await _repo.get_user_by_id(db, user_id)
    if user is None or user.status not in ("ACTIVE",):
        _unauthorized("User account is not active.")

    return CurrentUser(
        user_id=user_id,
        organization_id=org_id,
        role=role,
        email=user.email,  # type: ignore[arg-type]
    )


async def _auth_via_api_key(db: AsyncSession, raw_key: str) -> CurrentUser:
    from datetime import UTC, datetime

    key_hash = hash_token(raw_key)
    key: ApiKey | None = await _repo.get_api_key_by_hash(db, key_hash)
    if key is None or key.revoked:
        _unauthorized("Invalid or revoked API key.")

    now = datetime.now(UTC)
    if key.expires_at:
        exp = key.expires_at.replace(tzinfo=UTC) if key.expires_at.tzinfo is None else key.expires_at
        if now > exp:
            _unauthorized("API key has expired.")

    # Update last_used_at asynchronously (best-effort, non-blocking)
    key.last_used_at = now
    await db.flush()

    org = await _repo.get_by_id(db, key.organization_id)
    if org is None or org.status not in ("ACTIVE", "TRIAL"):
        _unauthorized("Organization is not active.")

    return CurrentUser(
        user_id=key.created_by or uuid.UUID(int=0),
        organization_id=key.organization_id,
        role="Administrator",   # API keys carry Administrator-level access
        email="apikey@system",
    )


def require_permission(permission_code: str):
    """
    Returns a FastAPI dependency that aborts with 403 if the current user
    lacks the required permission.

    Usage:
        @router.post("/sessions/{id}/send")
        async def send(
            _: None = Depends(require_permission("session.send")),
            current_user: CurrentUser = Depends(get_current_user),
            ...
        ): ...
    """
    async def _check(
        current_user: CurrentUser = Depends(get_current_user),
        db: AsyncSession = Depends(get_db),
    ) -> CurrentUser:
        if current_user._permissions is None:
            # Load and cache permissions for this request
            ur = await _repo.get_user_role(db, current_user.user_id)
            if ur:
                perms = await _repo.get_permissions_for_role(db, ur.role_id)
                current_user._permissions = [p.code for p in perms]
            else:
                current_user._permissions = []

        if permission_code not in current_user._permissions:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Permission denied: '{permission_code}' is required.",
            )
        return current_user

    return _check


def require_owner():
    """Dependency that aborts unless the current user has the Owner role."""
    async def _check(current_user: CurrentUser = Depends(get_current_user)) -> CurrentUser:
        if current_user.role != "Owner":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only the organization Owner can perform this action.",
            )
        return current_user
    return _check


def _unauthorized(detail: str) -> None:
    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail=detail,
        headers={"WWW-Authenticate": "Bearer"},
    )
