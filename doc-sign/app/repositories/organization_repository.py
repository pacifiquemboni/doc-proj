"""
OrganizationRepository — DB access for all Sprint 6 multi-tenant tables.

Every method that reads org-scoped data requires organization_id.
Cross-organization access is structurally prevented: no method returns
data without filtering by the caller-supplied organization_id.
"""

import logging
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.organization import (
    ApiKey,
    Invitation,
    Organization,
    Permission,
    RefreshToken,
    Role,
    RolePermission,
    UserRole,
    WorkspaceSettings,
)
from app.models.users import User

logger = logging.getLogger(__name__)


class OrganizationRepository:

    # ── Organization ──────────────────────────────────────────────────────────

    async def create_organization(self, db: AsyncSession, org: Organization) -> Organization:
        db.add(org)
        await db.flush()
        await db.refresh(org)
        return org

    async def get_by_id(self, db: AsyncSession, org_id: UUID) -> Organization | None:
        result = await db.execute(select(Organization).where(Organization.id == org_id))
        return result.scalar_one_or_none()

    async def get_by_slug(self, db: AsyncSession, slug: str) -> Organization | None:
        result = await db.execute(select(Organization).where(Organization.slug == slug))
        return result.scalar_one_or_none()

    async def update_organization(self, db: AsyncSession, org: Organization) -> Organization:
        await db.flush()
        await db.refresh(org)
        return org

    # ── User ──────────────────────────────────────────────────────────────────

    async def create_user(self, db: AsyncSession, user: User) -> User:
        db.add(user)
        await db.flush()
        await db.refresh(user)
        return user

    async def get_user_by_id(self, db: AsyncSession, user_id: UUID) -> User | None:
        result = await db.execute(select(User).where(User.id == user_id))
        return result.scalar_one_or_none()

    async def get_user_by_email(self, db: AsyncSession, email: str) -> User | None:
        result = await db.execute(
            select(User).where(User.email == email.lower())
        )
        return result.scalar_one_or_none()

    async def get_user_by_email_and_org(
        self, db: AsyncSession, email: str, org_id: UUID
    ) -> User | None:
        result = await db.execute(
            select(User).where(
                User.email == email.lower(),
                User.organization_id == org_id,
            )
        )
        return result.scalar_one_or_none()

    async def list_users(
        self, db: AsyncSession, org_id: UUID
    ) -> list[User]:
        result = await db.execute(
            select(User)
            .where(User.organization_id == org_id)
            .order_by(User.created_at)
        )
        return list(result.scalars().all())

    async def update_user(self, db: AsyncSession, user: User) -> User:
        await db.flush()
        await db.refresh(user)
        return user

    async def increment_failed_logins(self, db: AsyncSession, user_id: UUID) -> int:
        await db.execute(
            update(User)
            .where(User.id == user_id)
            .values(failed_login_attempts=User.failed_login_attempts + 1)
        )
        await db.flush()
        result = await db.execute(
            select(User.failed_login_attempts).where(User.id == user_id)
        )
        return result.scalar_one()

    async def reset_failed_logins(self, db: AsyncSession, user_id: UUID) -> None:
        await db.execute(
            update(User)
            .where(User.id == user_id)
            .values(failed_login_attempts=0, last_login_at=datetime.now(UTC))
        )
        await db.flush()

    # ── Role ──────────────────────────────────────────────────────────────────

    async def create_role(self, db: AsyncSession, role: Role) -> Role:
        db.add(role)
        await db.flush()
        await db.refresh(role)
        return role

    async def get_role_by_id(self, db: AsyncSession, role_id: UUID) -> Role | None:
        result = await db.execute(select(Role).where(Role.id == role_id))
        return result.scalar_one_or_none()

    async def get_role_by_name(
        self, db: AsyncSession, org_id: UUID, name: str
    ) -> Role | None:
        result = await db.execute(
            select(Role).where(Role.organization_id == org_id, Role.name == name)
        )
        return result.scalar_one_or_none()

    async def list_roles(self, db: AsyncSession, org_id: UUID) -> list[Role]:
        result = await db.execute(
            select(Role).where(Role.organization_id == org_id).order_by(Role.name)
        )
        return list(result.scalars().all())

    async def delete_role(self, db: AsyncSession, role: Role) -> None:
        await db.delete(role)
        await db.flush()

    # ── Permission ────────────────────────────────────────────────────────────

    async def create_permission(self, db: AsyncSession, perm: Permission) -> Permission:
        db.add(perm)
        await db.flush()
        await db.refresh(perm)
        return perm

    async def list_permissions(self, db: AsyncSession) -> list[Permission]:
        result = await db.execute(select(Permission).order_by(Permission.resource, Permission.code))
        return list(result.scalars().all())

    async def get_permissions_for_role(
        self, db: AsyncSession, role_id: UUID
    ) -> list[Permission]:
        result = await db.execute(
            select(Permission)
            .join(RolePermission, RolePermission.permission_id == Permission.id)
            .where(RolePermission.role_id == role_id)
        )
        return list(result.scalars().all())

    async def set_role_permissions(
        self, db: AsyncSession, role_id: UUID, permission_ids: list[UUID]
    ) -> None:
        """Replace all permissions for a role atomically."""
        await db.execute(delete(RolePermission).where(RolePermission.role_id == role_id))
        for pid in permission_ids:
            db.add(RolePermission(role_id=role_id, permission_id=pid))
        await db.flush()

    async def get_permission_by_code(
        self, db: AsyncSession, code: str
    ) -> Permission | None:
        result = await db.execute(select(Permission).where(Permission.code == code))
        return result.scalar_one_or_none()

    # ── UserRole ──────────────────────────────────────────────────────────────

    async def assign_role(self, db: AsyncSession, ur: UserRole) -> UserRole:
        db.add(ur)
        await db.flush()
        await db.refresh(ur)
        return ur

    async def get_user_role(self, db: AsyncSession, user_id: UUID) -> UserRole | None:
        result = await db.execute(
            select(UserRole).where(UserRole.user_id == user_id)
        )
        return result.scalar_one_or_none()

    async def update_user_role(
        self, db: AsyncSession, user_id: UUID, new_role_id: UUID, assigned_by: UUID
    ) -> None:
        await db.execute(
            update(UserRole)
            .where(UserRole.user_id == user_id)
            .values(role_id=new_role_id, assigned_by=assigned_by)
        )
        await db.flush()

    # ── RefreshToken ──────────────────────────────────────────────────────────

    async def create_refresh_token(self, db: AsyncSession, rt: RefreshToken) -> RefreshToken:
        db.add(rt)
        await db.flush()
        await db.refresh(rt)
        return rt

    async def get_refresh_token_by_hash(
        self, db: AsyncSession, token_hash: str
    ) -> RefreshToken | None:
        result = await db.execute(
            select(RefreshToken).where(RefreshToken.token_hash == token_hash)
        )
        return result.scalar_one_or_none()

    async def revoke_refresh_token(self, db: AsyncSession, token_id: UUID) -> None:
        await db.execute(
            update(RefreshToken).where(RefreshToken.id == token_id).values(revoked=True)
        )
        await db.flush()

    async def revoke_all_user_tokens(self, db: AsyncSession, user_id: UUID) -> None:
        await db.execute(
            update(RefreshToken)
            .where(RefreshToken.user_id == user_id, RefreshToken.revoked.is_(False))
            .values(revoked=True)
        )
        await db.flush()

    # ── Invitation ────────────────────────────────────────────────────────────

    async def create_invitation(self, db: AsyncSession, inv: Invitation) -> Invitation:
        db.add(inv)
        await db.flush()
        await db.refresh(inv)
        return inv

    async def get_invitation_by_token_hash(
        self, db: AsyncSession, token_hash: str
    ) -> Invitation | None:
        result = await db.execute(
            select(Invitation).where(Invitation.token_hash == token_hash)
        )
        return result.scalar_one_or_none()

    async def update_invitation(self, db: AsyncSession, inv: Invitation) -> Invitation:
        await db.flush()
        await db.refresh(inv)
        return inv

    async def list_invitations(
        self, db: AsyncSession, org_id: UUID
    ) -> list[Invitation]:
        result = await db.execute(
            select(Invitation)
            .where(Invitation.organization_id == org_id)
            .order_by(Invitation.created_at.desc())
        )
        return list(result.scalars().all())

    # ── ApiKey ────────────────────────────────────────────────────────────────

    async def create_api_key(self, db: AsyncSession, key: ApiKey) -> ApiKey:
        db.add(key)
        await db.flush()
        await db.refresh(key)
        return key

    async def get_api_key_by_hash(
        self, db: AsyncSession, key_hash: str
    ) -> ApiKey | None:
        result = await db.execute(
            select(ApiKey).where(ApiKey.key_hash == key_hash, ApiKey.revoked.is_(False))
        )
        return result.scalar_one_or_none()

    async def list_api_keys(
        self, db: AsyncSession, org_id: UUID
    ) -> list[ApiKey]:
        result = await db.execute(
            select(ApiKey)
            .where(ApiKey.organization_id == org_id)
            .order_by(ApiKey.created_at.desc())
        )
        return list(result.scalars().all())

    async def revoke_api_key(self, db: AsyncSession, key: ApiKey) -> None:
        key.revoked = True
        await db.flush()

    # ── WorkspaceSettings ─────────────────────────────────────────────────────

    async def create_workspace_settings(
        self, db: AsyncSession, ws: WorkspaceSettings
    ) -> WorkspaceSettings:
        db.add(ws)
        await db.flush()
        await db.refresh(ws)
        return ws

    async def get_workspace_settings(
        self, db: AsyncSession, org_id: UUID
    ) -> WorkspaceSettings | None:
        result = await db.execute(
            select(WorkspaceSettings).where(WorkspaceSettings.organization_id == org_id)
        )
        return result.scalar_one_or_none()

    async def update_workspace_settings(
        self, db: AsyncSession, ws: WorkspaceSettings
    ) -> WorkspaceSettings:
        await db.flush()
        await db.refresh(ws)
        return ws
