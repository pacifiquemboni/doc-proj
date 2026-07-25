"""Pydantic v2 schemas for Sprint 6 authentication and organization management."""

from datetime import datetime
from typing import Optional
from uuid import UUID

from pydantic import BaseModel, EmailStr, Field, field_validator

from app.schemas.pages import APIResponse  # noqa: F401 — re-exported for routes

__all__ = [
    "APIResponse",
    "RegisterRequest",
    "LoginRequest",
    "RefreshRequest",
    "ForgotPasswordRequest",
    "ResetPasswordRequest",
    "ChangePasswordRequest",
    "AcceptInvitationRequest",
    "InviteUserRequest",
    "UpdateUserRequest",
    "CreateRoleRequest",
    "UpdateRoleRequest",
    "AssignRoleRequest",
    "CreateApiKeyRequest",
    "UpdateWorkspaceSettingsRequest",
    "UpdateBrandingRequest",
    "OrganizationResponse",
    "UserResponse",
    "RoleResponse",
    "PermissionResponse",
    "TokenResponse",
    "ApiKeyResponse",
    "ApiKeyCreatedResponse",
    "WorkspaceSettingsResponse",
    "InvitationResponse",
]


# ── Auth requests ──────────────────────────────────────────────────────────────

class RegisterRequest(BaseModel):
    organization_name: str = Field(min_length=2, max_length=256)
    organization_slug: str = Field(
        min_length=3, max_length=64,
        pattern=r"^[a-z0-9][a-z0-9\-]{1,62}[a-z0-9]$",
        description="URL-safe lowercase identifier, e.g. 'acme-corp'",
    )
    first_name: str = Field(min_length=1, max_length=128)
    last_name: str = Field(min_length=1, max_length=128)
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class RefreshRequest(BaseModel):
    refresh_token: str


class ForgotPasswordRequest(BaseModel):
    email: EmailStr


class ResetPasswordRequest(BaseModel):
    token: str
    new_password: str = Field(min_length=8, max_length=128)


class ChangePasswordRequest(BaseModel):
    current_password: str
    new_password: str = Field(min_length=8, max_length=128)


class AcceptInvitationRequest(BaseModel):
    token: str
    first_name: str = Field(min_length=1, max_length=128)
    last_name: str = Field(min_length=1, max_length=128)
    password: str = Field(min_length=8, max_length=128)


# ── User management ────────────────────────────────────────────────────────────

class InviteUserRequest(BaseModel):
    email: EmailStr
    role_id: UUID
    first_name: Optional[str] = Field(default=None, max_length=128)
    last_name: Optional[str] = Field(default=None, max_length=128)


class UpdateUserRequest(BaseModel):
    first_name: Optional[str] = Field(default=None, min_length=1, max_length=128)
    last_name: Optional[str] = Field(default=None, min_length=1, max_length=128)
    avatar_url: Optional[str] = Field(default=None, max_length=512)


# ── Roles ──────────────────────────────────────────────────────────────────────

class CreateRoleRequest(BaseModel):
    name: str = Field(min_length=1, max_length=64)
    description: Optional[str] = Field(default=None, max_length=256)
    permission_codes: list[str] = Field(default_factory=list)


class UpdateRoleRequest(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=64)
    description: Optional[str] = Field(default=None, max_length=256)
    permission_codes: Optional[list[str]] = None


class AssignRoleRequest(BaseModel):
    role_id: UUID


# ── API Keys ───────────────────────────────────────────────────────────────────

class CreateApiKeyRequest(BaseModel):
    name: str = Field(min_length=1, max_length=128)
    expires_in_days: Optional[int] = Field(default=None, ge=1, le=3650)


# ── Workspace ──────────────────────────────────────────────────────────────────

class UpdateWorkspaceSettingsRequest(BaseModel):
    default_expiry_days: Optional[int] = Field(default=None, ge=1, le=365)
    require_email_verification: Optional[bool] = None
    allow_drawn_signatures: Optional[bool] = None
    allow_typed_signatures: Optional[bool] = None
    allow_uploaded_signatures: Optional[bool] = None
    notification_settings: Optional[dict] = None


class UpdateBrandingRequest(BaseModel):
    primary_color: Optional[str] = Field(default=None, pattern=r"^#[0-9A-Fa-f]{6}$")
    accent_color: Optional[str] = Field(default=None, pattern=r"^#[0-9A-Fa-f]{6}$")
    logo_url: Optional[str] = Field(default=None, max_length=512)
    company_name: Optional[str] = Field(default=None, max_length=256)
    email_footer: Optional[str] = Field(default=None, max_length=1000)


# ── Responses ──────────────────────────────────────────────────────────────────

class OrganizationResponse(BaseModel):
    id: UUID
    name: str
    slug: str
    logo_url: Optional[str]
    primary_color: str
    accent_color: str
    timezone: str
    locale: str
    subscription_plan: str
    status: str
    created_at: datetime

    model_config = {"from_attributes": True}


class UserResponse(BaseModel):
    id: UUID
    organization_id: Optional[UUID]
    first_name: Optional[str]
    last_name: Optional[str]
    email: str
    avatar_url: Optional[str]
    status: str
    email_verified: bool
    last_login_at: Optional[datetime]
    created_at: datetime
    role: Optional[str] = None       # populated by service from user_roles

    model_config = {"from_attributes": True}


class PermissionResponse(BaseModel):
    id: UUID
    code: str
    description: str
    resource: str

    model_config = {"from_attributes": True}


class RoleResponse(BaseModel):
    id: UUID
    organization_id: UUID
    name: str
    description: Optional[str]
    is_system: bool
    permissions: list[str] = Field(default_factory=list)  # permission codes

    model_config = {"from_attributes": True}


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int  # seconds until access token expires


class ApiKeyResponse(BaseModel):
    id: UUID
    name: str
    last_used_at: Optional[datetime]
    expires_at: Optional[datetime]
    revoked: bool
    created_at: datetime

    model_config = {"from_attributes": True}


class ApiKeyCreatedResponse(ApiKeyResponse):
    """Returned once at creation. raw_key is never shown again."""
    raw_key: str


class WorkspaceSettingsResponse(BaseModel):
    organization_id: UUID
    default_expiry_days: int
    require_email_verification: bool
    allow_drawn_signatures: bool
    allow_typed_signatures: bool
    allow_uploaded_signatures: bool
    notification_settings: Optional[dict]
    branding: Optional[dict]

    model_config = {"from_attributes": True}


class InvitationResponse(BaseModel):
    id: UUID
    organization_id: UUID
    email: str
    role_id: UUID
    status: str
    expires_at: datetime
    created_at: datetime

    model_config = {"from_attributes": True}
