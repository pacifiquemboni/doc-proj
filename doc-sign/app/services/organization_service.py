"""
OrganizationService — manages organization settings, users, roles, API keys,
invitations, and workspace configuration.
"""

import logging
import uuid
from datetime import UTC, datetime, timedelta

from fastapi import HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import generate_api_key, generate_secure_token, hash_password
from app.models.organization import (
    ApiKey,
    Invitation,
    InvitationStatus,
    Role,
    UserRole,
    WorkspaceSettings,
)
from app.models.users import User
from app.repositories.organization_repository import OrganizationRepository
from app.schemas.auth import (
    AssignRoleRequest,
    CreateApiKeyRequest,
    CreateRoleRequest,
    InviteUserRequest,
    UpdateBrandingRequest,
    UpdateRoleRequest,
    UpdateUserRequest,
    UpdateWorkspaceSettingsRequest,
)
from app.services.email_service import _email_service
from app.core.config import settings

logger = logging.getLogger(__name__)

_repo = OrganizationRepository()
_INVITATION_TTL_DAYS = 7
_OWNER_ROLE_NAME = "Owner"


class OrganizationService:

    # ── Users ──────────────────────────────────────────────────────────────────

    async def list_users(
        self, db: AsyncSession, org_id: uuid.UUID
    ) -> list[dict]:
        users = await _repo.list_users(db, org_id)
        result = []
        for u in users:
            ur = await _repo.get_user_role(db, u.id)
            role_name = None
            if ur:
                role = await _repo.get_role_by_id(db, ur.role_id)
                role_name = role.name if role else None
            result.append({**u.__dict__, "role": role_name})
        return result

    async def get_user(
        self, db: AsyncSession, user_id: uuid.UUID, org_id: uuid.UUID
    ) -> dict:
        user = await _repo.get_user_by_id(db, user_id)
        if user is None or user.organization_id != org_id:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")
        ur = await _repo.get_user_role(db, user_id)
        role_name = None
        if ur:
            role = await _repo.get_role_by_id(db, ur.role_id)
            role_name = role.name if role else None
        return {**user.__dict__, "role": role_name}

    async def update_user(
        self, db: AsyncSession, user_id: uuid.UUID, org_id: uuid.UUID, req: UpdateUserRequest
    ) -> User:
        user = await _repo.get_user_by_id(db, user_id)
        if user is None or user.organization_id != org_id:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")
        if req.first_name is not None:
            user.first_name = req.first_name
        if req.last_name is not None:
            user.last_name = req.last_name
        if req.first_name or req.last_name:
            user.name = f"{user.first_name or ''} {user.last_name or ''}".strip()
        if req.avatar_url is not None:
            user.avatar_url = req.avatar_url
        updated = await _repo.update_user(db, user)
        await db.commit()
        await db.refresh(updated)
        return updated

    async def deactivate_user(
        self, db: AsyncSession, user_id: uuid.UUID, org_id: uuid.UUID, requester_id: uuid.UUID
    ) -> None:
        if user_id == requester_id:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="You cannot deactivate your own account.",
            )
        user = await _repo.get_user_by_id(db, user_id)
        if user is None or user.organization_id != org_id:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")

        # Prevent deactivating the Owner
        ur = await _repo.get_user_role(db, user_id)
        if ur:
            role = await _repo.get_role_by_id(db, ur.role_id)
            if role and role.name == _OWNER_ROLE_NAME:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                    detail="Cannot deactivate the Owner. Transfer ownership first.",
                )

        user.status = "SUSPENDED"
        await _repo.update_user(db, user)
        await db.commit()
        logger.info("User deactivated: id=%s  by=%s", user_id, requester_id)

    # ── Invitations ────────────────────────────────────────────────────────────

    async def invite_user(
        self,
        db: AsyncSession,
        org_id: uuid.UUID,
        requester_id: uuid.UUID,
        req: InviteUserRequest,
    ) -> Invitation:
        role = await _repo.get_role_by_id(db, req.role_id)
        if role is None or role.organization_id != org_id:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Role not found in this organization.",
            )
        if role.name == _OWNER_ROLE_NAME:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="Cannot invite a user as Owner. Transfer ownership instead.",
            )

        normalised = req.email.lower()
        existing = await _repo.get_user_by_email_and_org(db, normalised, org_id)
        if existing and existing.status == "ACTIVE":
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="A user with this email already exists in your organization.",
            )

        raw, token_hash = generate_secure_token()
        expires_at = datetime.now(UTC) + timedelta(days=_INVITATION_TTL_DAYS)

        inv = Invitation(
            organization_id=org_id,
            email=normalised,
            role_id=req.role_id,
            invited_by=requester_id,
            token_hash=token_hash,
            status=InvitationStatus.PENDING.value,
            expires_at=expires_at,
        )
        created = await _repo.create_invitation(db, inv)
        await db.commit()
        await db.refresh(created)

        accept_url = f"{settings.SIGNING_BASE_URL}/auth/accept-invitation?token={raw}"
        await _email_service.send_invitation(
            recipient_name=req.first_name or req.email,
            recipient_email=normalised,
            signing_url=accept_url,
            session_title="Join your team on DocSign",
            session_message=None,
            expires_at=expires_at,
        )

        logger.info("Invitation sent: email=%s  org=%s", normalised, org_id)
        return created

    # ── Roles ──────────────────────────────────────────────────────────────────

    async def list_roles(self, db: AsyncSession, org_id: uuid.UUID) -> list[dict]:
        roles = await _repo.list_roles(db, org_id)
        result = []
        for r in roles:
            perms = await _repo.get_permissions_for_role(db, r.id)
            result.append({**r.__dict__, "permissions": [p.code for p in perms]})
        return result

    async def create_role(
        self, db: AsyncSession, org_id: uuid.UUID, req: CreateRoleRequest
    ) -> dict:
        existing = await _repo.get_role_by_name(db, org_id, req.name)
        if existing:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Role '{req.name}' already exists.",
            )
        role = Role(
            organization_id=org_id,
            name=req.name,
            description=req.description,
            is_system=False,
        )
        role = await _repo.create_role(db, role)

        perm_ids = []
        for code in req.permission_codes:
            perm = await _repo.get_permission_by_code(db, code)
            if perm:
                perm_ids.append(perm.id)
        await _repo.set_role_permissions(db, role.id, perm_ids)
        await db.commit()
        await db.refresh(role)
        return {**role.__dict__, "permissions": req.permission_codes}

    async def update_role(
        self, db: AsyncSession, role_id: uuid.UUID, org_id: uuid.UUID, req: UpdateRoleRequest
    ) -> dict:
        role = await _repo.get_role_by_id(db, role_id)
        if role is None or role.organization_id != org_id:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Role not found.")
        if role.is_system and role.name == _OWNER_ROLE_NAME:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="The Owner role cannot be modified.",
            )
        if req.name is not None:
            role.name = req.name
        if req.description is not None:
            role.description = req.description

        from sqlalchemy import update as sa_update
        from app.models.organization import Role as RoleModel
        from app.database.db import AsyncSession as _AS

        from sqlalchemy.ext.asyncio import AsyncSession as _SAS
        await db.flush()
        await db.refresh(role)

        if req.permission_codes is not None:
            perm_ids = []
            for code in req.permission_codes:
                perm = await _repo.get_permission_by_code(db, code)
                if perm:
                    perm_ids.append(perm.id)
            await _repo.set_role_permissions(db, role.id, perm_ids)

        await db.commit()
        await db.refresh(role)
        perms = await _repo.get_permissions_for_role(db, role.id)
        return {**role.__dict__, "permissions": [p.code for p in perms]}

    async def delete_role(
        self, db: AsyncSession, role_id: uuid.UUID, org_id: uuid.UUID
    ) -> None:
        role = await _repo.get_role_by_id(db, role_id)
        if role is None or role.organization_id != org_id:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Role not found.")
        if role.is_system:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="System roles cannot be deleted.",
            )
        await _repo.delete_role(db, role)
        await db.commit()

    async def assign_role(
        self,
        db: AsyncSession,
        target_user_id: uuid.UUID,
        org_id: uuid.UUID,
        requester_id: uuid.UUID,
        req: AssignRoleRequest,
    ) -> None:
        target = await _repo.get_user_by_id(db, target_user_id)
        if target is None or target.organization_id != org_id:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")

        role = await _repo.get_role_by_id(db, req.role_id)
        if role is None or role.organization_id != org_id:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Role not found.")
        if role.name == _OWNER_ROLE_NAME:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="Transfer ownership through the ownership-transfer endpoint instead.",
            )

        ur = await _repo.get_user_role(db, target_user_id)
        if ur and ur.role_id == req.role_id:
            return  # already assigned

        await _repo.update_user_role(db, target_user_id, req.role_id, requester_id)
        await db.commit()
        logger.info("Role assigned: user=%s  role=%s  by=%s", target_user_id, req.role_id, requester_id)

    # ── API Keys ───────────────────────────────────────────────────────────────

    async def create_api_key(
        self,
        db: AsyncSession,
        org_id: uuid.UUID,
        user_id: uuid.UUID,
        req: CreateApiKeyRequest,
    ) -> tuple[ApiKey, str]:
        raw, key_hash = generate_api_key()
        expires_at = None
        if req.expires_in_days:
            expires_at = datetime.now(UTC) + timedelta(days=req.expires_in_days)

        key = ApiKey(
            organization_id=org_id,
            created_by=user_id,
            name=req.name,
            key_hash=key_hash,
            expires_at=expires_at,
        )
        created = await _repo.create_api_key(db, key)
        await db.commit()
        await db.refresh(created)
        logger.info("API key created: name=%s  org=%s", req.name, org_id)
        return created, raw

    async def list_api_keys(self, db: AsyncSession, org_id: uuid.UUID) -> list[ApiKey]:
        return await _repo.list_api_keys(db, org_id)

    async def revoke_api_key(
        self, db: AsyncSession, key_id: uuid.UUID, org_id: uuid.UUID
    ) -> None:
        from sqlalchemy import select
        from app.models.organization import ApiKey as AK
        result = await db.execute(
            select(AK).where(AK.id == key_id, AK.organization_id == org_id)
        )
        key = result.scalar_one_or_none()
        if key is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="API key not found.")
        await _repo.revoke_api_key(db, key)
        await db.commit()
        logger.info("API key revoked: id=%s  org=%s", key_id, org_id)

    # ── Workspace settings ─────────────────────────────────────────────────────

    async def get_workspace_settings(
        self, db: AsyncSession, org_id: uuid.UUID
    ) -> WorkspaceSettings:
        ws = await _repo.get_workspace_settings(db, org_id)
        if ws is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Workspace settings not found.",
            )
        return ws

    async def update_workspace_settings(
        self, db: AsyncSession, org_id: uuid.UUID, req: UpdateWorkspaceSettingsRequest
    ) -> WorkspaceSettings:
        ws = await _repo.get_workspace_settings(db, org_id)
        if ws is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Workspace not found.")

        if req.default_expiry_days is not None:
            ws.default_expiry_days = req.default_expiry_days
        if req.require_email_verification is not None:
            ws.require_email_verification = req.require_email_verification
        if req.allow_drawn_signatures is not None:
            ws.allow_drawn_signatures = req.allow_drawn_signatures
        if req.allow_typed_signatures is not None:
            ws.allow_typed_signatures = req.allow_typed_signatures
        if req.allow_uploaded_signatures is not None:
            ws.allow_uploaded_signatures = req.allow_uploaded_signatures
        if req.notification_settings is not None:
            ws.notification_settings = req.notification_settings

        updated = await _repo.update_workspace_settings(db, ws)
        await db.commit()
        await db.refresh(updated)
        return updated

    async def update_branding(
        self, db: AsyncSession, org_id: uuid.UUID, req: UpdateBrandingRequest
    ) -> WorkspaceSettings:
        org = await _repo.get_by_id(db, org_id)
        ws = await _repo.get_workspace_settings(db, org_id)
        if org is None or ws is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Organization not found.")

        if req.primary_color is not None:
            org.primary_color = req.primary_color
        if req.accent_color is not None:
            org.accent_color = req.accent_color
        if req.logo_url is not None:
            org.logo_url = req.logo_url

        branding = ws.branding or {}
        if req.company_name is not None:
            branding["company_name"] = req.company_name
        if req.email_footer is not None:
            branding["email_footer"] = req.email_footer
        ws.branding = branding

        await _repo.update_organization(db, org)
        updated = await _repo.update_workspace_settings(db, ws)
        await db.commit()
        await db.refresh(updated)
        return updated
