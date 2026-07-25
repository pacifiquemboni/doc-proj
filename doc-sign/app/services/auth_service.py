"""
AuthService — registration, login, token lifecycle, and password management.

Security guarantees:
  - Passwords are hashed with bcrypt (cost 12) and never logged.
  - Refresh tokens are stored only as SHA-256 hashes (rotation on every use).
  - Failed logins increment a counter; 5 failures locks the account.
  - Password reset and invitation tokens are single-use (hash invalidated on use).
  - All token lookups are O(1) via indexed hash columns.
"""

import logging
import uuid
from datetime import UTC, datetime, timedelta
from typing import Optional

from fastapi import HTTPException, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_refresh_token,
    generate_secure_token,
    hash_password,
    hash_token,
    validate_password_strength,
    verify_password,
)
from app.models.organization import (
    Invitation,
    InvitationStatus,
    Organization,
    Permission,
    RefreshToken,
    Role,
    UserRole,
    WorkspaceSettings,
)
from app.models.users import User
from app.repositories.organization_repository import OrganizationRepository
from app.schemas.auth import (
    ChangePasswordRequest,
    LoginRequest,
    RegisterRequest,
    ResetPasswordRequest,
    AcceptInvitationRequest,
)
from app.services.email_service import _email_service

logger = logging.getLogger(__name__)

_repo = OrganizationRepository()

_MAX_FAILED_ATTEMPTS = 5
_INVITATION_TTL_DAYS = 7
_PASSWORD_RESET_TTL_HOURS = 1

# ── Default roles seeded for every new organization ───────────────────────────

_DEFAULT_PERMISSIONS: list[tuple[str, str, str]] = [
    # (code, description, resource)
    ("document.create",   "Create new documents",               "document"),
    ("document.read",     "View and download documents",         "document"),
    ("document.update",   "Edit document pages and fields",      "document"),
    ("document.delete",   "Delete documents",                    "document"),
    ("session.create",    "Create signing sessions",             "session"),
    ("session.send",      "Send signing invitations",            "session"),
    ("session.cancel",    "Cancel signing sessions",             "session"),
    ("session.view",      "View session status and audit trail", "session"),
    ("user.invite",       "Invite users to the organization",    "user"),
    ("user.manage",       "Edit and deactivate users",           "user"),
    ("user.view",         "List and view user profiles",         "user"),
    ("role.manage",       "Create, edit, and assign roles",      "role"),
    ("organization.update", "Update organization name and settings", "organization"),
    ("organization.billing", "Manage billing and subscription",  "organization"),
    ("organization.branding", "Update branding and logo",        "organization"),
    ("api_key.manage",    "Create and revoke API keys",          "api_key"),
    ("workspace.settings", "Manage workspace preferences",       "workspace"),
]

_ROLE_PERMISSIONS: dict[str, list[str]] = {
    "Owner": [p[0] for p in _DEFAULT_PERMISSIONS],
    "Administrator": [p[0] for p in _DEFAULT_PERMISSIONS if p[0] != "organization.billing"],
    "Manager": [
        "document.create", "document.read", "document.update", "document.delete",
        "session.create", "session.send", "session.cancel", "session.view",
        "user.invite", "user.view", "workspace.settings",
    ],
    "Member": [
        "document.create", "document.read", "document.update",
        "session.create", "session.view",
    ],
    "Viewer": ["document.read", "session.view"],
}


class AuthService:

    # ── Registration ──────────────────────────────────────────────────────────

    async def register(
        self, db: AsyncSession, req: RegisterRequest
    ) -> tuple[User, str, str]:
        """
        Register a new organization and its Owner user.
        Returns (user, access_token, refresh_token).
        """
        errors = validate_password_strength(req.password)
        if errors:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail={"password_errors": errors},
            )

        if await _repo.get_by_slug(db, req.organization_slug):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Organization slug '{req.organization_slug}' is already taken.",
            )

        if await _repo.get_user_by_email(db, req.email):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="An account with this email already exists.",
            )

        # 1. Create organization
        org = Organization(
            name=req.organization_name,
            slug=req.organization_slug.lower(),
        )
        org = await _repo.create_organization(db, org)

        # 2. Seed permissions (platform-wide, idempotent)
        perm_map = await self._ensure_permissions(db)

        # 3. Seed default roles for this org
        role_map = await self._seed_roles(db, org.id, perm_map)

        # 4. Create Owner user
        user = User(
            organization_id=org.id,
            first_name=req.first_name,
            last_name=req.last_name,
            name=f"{req.first_name} {req.last_name}",
            email=req.email.lower(),
            password_hash=hash_password(req.password),
            status="ACTIVE",
            email_verified=False,
        )
        user = await _repo.create_user(db, user)

        # 5. Assign Owner role
        owner_role = role_map["Owner"]
        ur = UserRole(user_id=user.id, role_id=owner_role.id, assigned_by=None)
        await _repo.assign_role(db, ur)

        # 6. Create workspace settings
        ws = WorkspaceSettings(organization_id=org.id)
        await _repo.create_workspace_settings(db, ws)

        # 7. Issue tokens
        access, refresh, expires_at = await self._issue_token_pair(db, user, org.id, "Owner")

        await db.commit()
        await db.refresh(user)

        logger.info("Organization registered: slug=%s  owner=%s", org.slug, user.id)
        return user, access, refresh

    # ── Login ─────────────────────────────────────────────────────────────────

    async def login(
        self,
        db: AsyncSession,
        req: LoginRequest,
        ip_address: Optional[str] = None,
        user_agent: Optional[str] = None,
    ) -> tuple[User, str, str]:
        user = await _repo.get_user_by_email(db, req.email)

        # Use a constant-time check even when the user doesn't exist
        # (dummy hash prevents timing attacks revealing valid emails)
        _dummy = "$2b$12$dummyhashfordummyuser"
        stored = user.password_hash if (user and user.password_hash) else _dummy

        if not verify_password(req.password, stored) or user is None:
            if user:
                failures = await _repo.increment_failed_logins(db, user.id)
                if failures >= _MAX_FAILED_ATTEMPTS:
                    user.status = "LOCKED"
                    await _repo.update_user(db, user)
                    await db.commit()
                    raise HTTPException(
                        status_code=status.HTTP_403_FORBIDDEN,
                        detail="Account locked after too many failed attempts. Contact your administrator.",
                    )
                await db.commit()
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid email or password.",
                headers={"WWW-Authenticate": "Bearer"},
            )

        if user.status == "LOCKED":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Account is locked. Contact your administrator.",
            )
        if user.status == "SUSPENDED":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Account is suspended.",
            )

        role_name = await self._get_user_role_name(db, user.id)
        access, refresh, _ = await self._issue_token_pair(
            db, user, user.organization_id, role_name, ip_address, user_agent
        )
        await _repo.reset_failed_logins(db, user.id)
        await db.commit()

        logger.info("User logged in: id=%s", user.id)
        return user, access, refresh

    # ── Refresh ───────────────────────────────────────────────────────────────

    async def refresh(
        self, db: AsyncSession, raw_refresh_token: str
    ) -> tuple[str, str]:
        """Rotate refresh token: revoke old, issue new pair."""
        from jose import JWTError
        try:
            payload = decode_refresh_token(raw_refresh_token)
        except JWTError as exc:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail=f"Invalid refresh token: {exc}",
            )

        token_hash = hash_token(raw_refresh_token)
        stored = await _repo.get_refresh_token_by_hash(db, token_hash)
        if stored is None or stored.revoked:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Refresh token has been revoked or does not exist.",
            )
        now = datetime.now(UTC)
        exp = stored.expires_at.replace(tzinfo=UTC) if stored.expires_at.tzinfo is None else stored.expires_at
        if now > exp:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Refresh token has expired.",
            )

        # Revoke old token
        await _repo.revoke_refresh_token(db, stored.id)

        user = await _repo.get_user_by_id(db, stored.user_id)
        if user is None or user.status not in ("ACTIVE", "PENDING"):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="User account is not active.",
            )

        role_name = await self._get_user_role_name(db, user.id)
        access, new_refresh, _ = await self._issue_token_pair(
            db, user, user.organization_id, role_name
        )
        await db.commit()
        return access, new_refresh

    # ── Logout ────────────────────────────────────────────────────────────────

    async def logout(self, db: AsyncSession, raw_refresh_token: str) -> None:
        token_hash = hash_token(raw_refresh_token)
        stored = await _repo.get_refresh_token_by_hash(db, token_hash)
        if stored and not stored.revoked:
            await _repo.revoke_refresh_token(db, stored.id)
        await db.commit()

    async def logout_all_devices(self, db: AsyncSession, user_id: uuid.UUID) -> None:
        await _repo.revoke_all_user_tokens(db, user_id)
        await db.commit()

    # ── Password management ───────────────────────────────────────────────────

    async def forgot_password(self, db: AsyncSession, email: str) -> None:
        """
        Always returns 200 — never reveal whether the email exists.
        Stores the reset token hash and emails the raw token.
        """
        user = await _repo.get_user_by_email(db, email)
        if user is None or user.organization_id is None:
            return  # silent

        raw, token_hash = generate_secure_token()
        expires_at = datetime.now(UTC) + timedelta(hours=_PASSWORD_RESET_TTL_HOURS)

        # Store as invitation record with a special status (reuse Invitation table)
        inv = Invitation(
            organization_id=user.organization_id,
            email=user.email,
            role_id=await self._get_user_role_id(db, user.id),
            token_hash=token_hash,
            status="PASSWORD_RESET",
            expires_at=expires_at,
        )
        await _repo.create_invitation(db, inv)
        await db.commit()

        reset_url = f"{settings.SIGNING_BASE_URL}/auth/reset-password?token={raw}"
        await _email_service._send(
            _email_service._build_password_reset_email(user.email, reset_url)
        )

    async def reset_password(self, db: AsyncSession, req: ResetPasswordRequest) -> None:
        errors = validate_password_strength(req.new_password)
        if errors:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail={"password_errors": errors},
            )

        token_hash = hash_token(req.token)
        inv = await _repo.get_invitation_by_token_hash(db, token_hash)
        if inv is None or inv.status != "PASSWORD_RESET":
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid or expired password reset link.",
            )
        now = datetime.now(UTC)
        exp = inv.expires_at.replace(tzinfo=UTC) if inv.expires_at.tzinfo is None else inv.expires_at
        if now > exp:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Password reset link has expired. Request a new one.",
            )

        user = await _repo.get_user_by_email(db, inv.email)
        if user is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")

        user.password_hash = hash_password(req.new_password)
        await _repo.update_user(db, user)
        inv.status = InvitationStatus.ACCEPTED.value
        await _repo.update_invitation(db, inv)
        await _repo.revoke_all_user_tokens(db, user.id)
        await db.commit()

        logger.info("Password reset for user: id=%s", user.id)

    async def change_password(
        self, db: AsyncSession, user_id: uuid.UUID, req: ChangePasswordRequest
    ) -> None:
        user = await _repo.get_user_by_id(db, user_id)
        if user is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")

        if not verify_password(req.current_password, user.password_hash or ""):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Current password is incorrect.",
            )

        errors = validate_password_strength(req.new_password)
        if errors:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail={"password_errors": errors},
            )

        user.password_hash = hash_password(req.new_password)
        await _repo.update_user(db, user)
        await _repo.revoke_all_user_tokens(db, user_id)
        await db.commit()
        logger.info("Password changed for user: id=%s", user_id)

    # ── Invitation ────────────────────────────────────────────────────────────

    async def accept_invitation(
        self, db: AsyncSession, req: AcceptInvitationRequest
    ) -> tuple[User, str, str]:
        errors = validate_password_strength(req.password)
        if errors:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail={"password_errors": errors},
            )

        token_hash = hash_token(req.token)
        inv = await _repo.get_invitation_by_token_hash(db, token_hash)
        if inv is None or inv.status != InvitationStatus.PENDING.value:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid or already used invitation link.",
            )
        now = datetime.now(UTC)
        exp = inv.expires_at.replace(tzinfo=UTC) if inv.expires_at.tzinfo is None else inv.expires_at
        if now > exp:
            inv.status = InvitationStatus.EXPIRED.value
            await _repo.update_invitation(db, inv)
            await db.commit()
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invitation has expired. Ask the administrator to re-invite you.",
            )

        # Create or activate the user
        user = await _repo.get_user_by_email_and_org(db, inv.email, inv.organization_id)
        if user is None:
            user = User(
                organization_id=inv.organization_id,
                email=inv.email,
                first_name=req.first_name,
                last_name=req.last_name,
                name=f"{req.first_name} {req.last_name}",
                password_hash=hash_password(req.password),
                status="ACTIVE",
                email_verified=True,
            )
            user = await _repo.create_user(db, user)
            ur = UserRole(user_id=user.id, role_id=inv.role_id, assigned_by=inv.invited_by)
            await _repo.assign_role(db, ur)
        else:
            user.password_hash = hash_password(req.password)
            user.first_name = req.first_name
            user.last_name = req.last_name
            user.name = f"{req.first_name} {req.last_name}"
            user.status = "ACTIVE"
            user.email_verified = True
            await _repo.update_user(db, user)

        inv.status = InvitationStatus.ACCEPTED.value
        inv.accepted_at = now
        await _repo.update_invitation(db, inv)

        role = await _repo.get_role_by_id(db, inv.role_id)
        role_name = role.name if role else "Member"
        access, refresh, _ = await self._issue_token_pair(
            db, user, inv.organization_id, role_name
        )
        await db.commit()
        await db.refresh(user)

        logger.info("Invitation accepted: user=%s  org=%s", user.id, inv.organization_id)
        return user, access, refresh

    # ── Private helpers ───────────────────────────────────────────────────────

    async def _issue_token_pair(
        self,
        db: AsyncSession,
        user: User,
        org_id: uuid.UUID,
        role: str,
        ip_address: Optional[str] = None,
        user_agent: Optional[str] = None,
    ) -> tuple[str, str, datetime]:
        access = create_access_token(user.id, org_id, role)
        raw_refresh, expires_at = create_refresh_token(user.id)
        rt = RefreshToken(
            user_id=user.id,
            token_hash=hash_token(raw_refresh),
            expires_at=expires_at,
            ip_address=ip_address,
            user_agent=user_agent,
        )
        await _repo.create_refresh_token(db, rt)
        return access, raw_refresh, expires_at

    async def _get_user_role_name(self, db: AsyncSession, user_id: uuid.UUID) -> str:
        ur = await _repo.get_user_role(db, user_id)
        if ur is None:
            return "Member"
        role = await _repo.get_role_by_id(db, ur.role_id)
        return role.name if role else "Member"

    async def _get_user_role_id(self, db: AsyncSession, user_id: uuid.UUID) -> uuid.UUID:
        ur = await _repo.get_user_role(db, user_id)
        return ur.role_id if ur else uuid.uuid4()

    async def _ensure_permissions(self, db: AsyncSession) -> dict[str, Permission]:
        """Seed platform-wide permissions idempotently. Returns code → Permission map."""
        perm_map: dict[str, Permission] = {}
        for code, description, resource in _DEFAULT_PERMISSIONS:
            existing = await _repo.get_permission_by_code(db, code)
            if existing is None:
                existing = await _repo.create_permission(
                    db, Permission(code=code, description=description, resource=resource)
                )
            perm_map[code] = existing
        return perm_map

    async def _seed_roles(
        self, db: AsyncSession, org_id: uuid.UUID, perm_map: dict[str, Permission]
    ) -> dict[str, Role]:
        """Create default roles for a new organization and assign permissions."""
        role_map: dict[str, Role] = {}
        for role_name, perm_codes in _ROLE_PERMISSIONS.items():
            role = Role(organization_id=org_id, name=role_name, is_system=True)
            role = await _repo.create_role(db, role)
            perm_ids = [perm_map[c].id for c in perm_codes if c in perm_map]
            await _repo.set_role_permissions(db, role.id, perm_ids)
            role_map[role_name] = role
        return role_map
