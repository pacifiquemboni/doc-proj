"""
SQLAlchemy models for Sprint 6 — Multi-Tenant SaaS Platform.

Hierarchy:
    Organization → User → Role → Permission
                       → RefreshToken
                       → Invitation
    Organization → ApiKey
    Organization → WorkspaceSettings

All organization-scoped tables include organization_id.
The users table is extended via ALTER TABLE in the migration.
"""

import enum
import uuid
from datetime import datetime
from typing import Optional

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func

from app.database.base import Base


# ── Enums ─────────────────────────────────────────────────────────────────────

class OrgStatus(str, enum.Enum):
    ACTIVE    = "ACTIVE"
    TRIAL     = "TRIAL"
    SUSPENDED = "SUSPENDED"
    CANCELLED = "CANCELLED"


class UserStatus(str, enum.Enum):
    PENDING   = "PENDING"    # invited, has not set password yet
    ACTIVE    = "ACTIVE"
    SUSPENDED = "SUSPENDED"
    LOCKED    = "LOCKED"     # failed login threshold exceeded


class InvitationStatus(str, enum.Enum):
    PENDING  = "PENDING"
    ACCEPTED = "ACCEPTED"
    EXPIRED  = "EXPIRED"
    REVOKED  = "REVOKED"


# ── Organization ──────────────────────────────────────────────────────────────

class Organization(Base):
    """
    Top-level tenant. Every org-scoped resource references this table.

    slug is a URL-safe unique identifier (e.g. "acme-corp").
    All documents, sessions, and users belong to exactly one org.
    """

    __tablename__ = "organizations"
    __allow_unmapped__ = True

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, index=True
    )
    name: Mapped[str] = mapped_column(String(256), nullable=False)
    slug: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    logo_url: Mapped[Optional[str]] = mapped_column(String(512), nullable=True)
    primary_color: Mapped[str] = mapped_column(String(7), nullable=False, server_default="#4F46E5")
    accent_color: Mapped[str] = mapped_column(String(7), nullable=False, server_default="#10B981")
    timezone: Mapped[str] = mapped_column(String(64), nullable=False, server_default="UTC")
    locale: Mapped[str] = mapped_column(String(10), nullable=False, server_default="en")
    subscription_plan: Mapped[str] = mapped_column(String(32), nullable=False, server_default="TRIAL")
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default=OrgStatus.TRIAL, server_default="TRIAL"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )


# ── Role ──────────────────────────────────────────────────────────────────────

class Role(Base):
    """
    Roles are per-organization — Owner creates a full set of default roles
    when a new org is registered. Custom roles can also be added.
    """

    __tablename__ = "roles"
    __allow_unmapped__ = True

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    organization_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    name: Mapped[str] = mapped_column(String(64), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(String(256), nullable=True)
    is_system: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default="true"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


# ── Permission ────────────────────────────────────────────────────────────────

class Permission(Base):
    """
    Platform-wide permission codes (e.g. "document.create").
    Created once at platform level, not per-org.
    """

    __tablename__ = "permissions"
    __allow_unmapped__ = True

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    code: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    description: Mapped[str] = mapped_column(String(256), nullable=False)
    resource: Mapped[str] = mapped_column(String(32), nullable=False)  # e.g. "document"


class RolePermission(Base):
    """Many-to-many: Role ↔ Permission."""

    __tablename__ = "role_permissions"
    __allow_unmapped__ = True

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    role_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("roles.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    permission_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("permissions.id", ondelete="CASCADE"),
        nullable=False,
    )


# ── UserRole ──────────────────────────────────────────────────────────────────

class UserRole(Base):
    """Maps a user to their role within the organization (one role per user)."""

    __tablename__ = "user_roles"
    __allow_unmapped__ = True

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,  # one role per user
        index=True,
    )
    role_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("roles.id", ondelete="RESTRICT"),
        nullable=False,
    )
    assigned_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    assigned_by: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), nullable=True  # null for the owner (self-assigned)
    )


# ── RefreshToken ──────────────────────────────────────────────────────────────

class RefreshToken(Base):
    """
    Stores the SHA-256 hash of issued refresh tokens.
    On logout or password change, all tokens for that user are revoked.
    On refresh, the old token is revoked and a new one is issued (rotation).
    """

    __tablename__ = "refresh_tokens"
    __allow_unmapped__ = True

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    revoked: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false"
    )
    ip_address: Mapped[Optional[str]] = mapped_column(String(45), nullable=True)
    user_agent: Mapped[Optional[str]] = mapped_column(String(512), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


# ── Invitation ────────────────────────────────────────────────────────────────

class Invitation(Base):
    """
    Email invitation for a new user to join an organization.
    token_hash stores SHA-256(raw_token). The raw token is emailed once.
    """

    __tablename__ = "invitations"
    __allow_unmapped__ = True

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    organization_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    email: Mapped[str] = mapped_column(String(320), nullable=False)
    role_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("roles.id", ondelete="RESTRICT"),
        nullable=False,
    )
    invited_by: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default=InvitationStatus.PENDING, server_default="PENDING"
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    accepted_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


# ── ApiKey ────────────────────────────────────────────────────────────────────

class ApiKey(Base):
    """
    Organization-level API key for machine-to-machine authentication.
    key_hash stores SHA-256(raw_key). Format: dk_live_<token_urlsafe(32)>.
    """

    __tablename__ = "api_keys"
    __allow_unmapped__ = True

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    organization_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    created_by: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    key_hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    last_used_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    expires_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    revoked: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


# ── WorkspaceSettings ─────────────────────────────────────────────────────────

class WorkspaceSettings(Base):
    """
    One row per organization. Stores all configurable workspace preferences.
    Uses JSONB for flexible extension without schema migrations.
    """

    __tablename__ = "workspace_settings"
    __allow_unmapped__ = True

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    organization_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,  # one settings row per org
    )
    # Signing preferences
    default_expiry_days: Mapped[int] = mapped_column(
        Integer, nullable=False, server_default="30"
    )
    require_email_verification: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default="true"
    )
    allow_drawn_signatures: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default="true"
    )
    allow_typed_signatures: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default="true"
    )
    allow_uploaded_signatures: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default="true"
    )
    # Notification preferences (JSONB for flexibility)
    notification_settings: Mapped[Optional[dict]] = mapped_column(JSONB, nullable=True)
    # Branding (stored here to avoid a separate table)
    branding: Mapped[Optional[dict]] = mapped_column(JSONB, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )
