"""Pydantic v2 schemas for the Sprint 5 Signing Session system."""

from datetime import datetime
from typing import Any, Optional
from uuid import UUID

from pydantic import BaseModel, EmailStr, Field

from app.models.session import AuditEventType, RecipientStatus, SessionStatus, SigningOrderMode
from app.schemas.pages import APIResponse  # noqa: F401 — re-exported for routes

__all__ = [
    "APIResponse",
    "CreateSessionRequest",
    "UpdateSessionRequest",
    "AddRecipientRequest",
    "UpdateRecipientRequest",
    "AssignFieldsRequest",
    "ApplyAndCompleteRequest",
    "RecipientResponse",
    "RecipientFieldResponse",
    "SigningLinkResponse",
    "AuditEventResponse",
    "SessionResponse",
    "SessionDetailResponse",
    "SigningContextResponse",
    "SessionProgressResponse",
]


# ── Requests ──────────────────────────────────────────────────────────────────

class CreateSessionRequest(BaseModel):
    title: str = Field(min_length=1, max_length=256)
    message: Optional[str] = Field(default=None, max_length=4000)
    signing_order: SigningOrderMode = SigningOrderMode.PARALLEL
    expires_in_days: Optional[int] = Field(default=None, ge=1, le=365)


class UpdateSessionRequest(BaseModel):
    title: Optional[str] = Field(default=None, min_length=1, max_length=256)
    message: Optional[str] = Field(default=None, max_length=4000)


class AddRecipientRequest(BaseModel):
    full_name: str = Field(min_length=1, max_length=256)
    email: EmailStr
    color: str = Field(default="#3B82F6", pattern=r"^#[0-9A-Fa-f]{6}$")
    signing_order: int = Field(default=1, ge=1, le=100)


class UpdateRecipientRequest(BaseModel):
    full_name: Optional[str] = Field(default=None, min_length=1, max_length=256)
    email: Optional[EmailStr] = None
    color: Optional[str] = Field(default=None, pattern=r"^#[0-9A-Fa-f]{6}$")
    signing_order: Optional[int] = Field(default=None, ge=1, le=100)


class AssignFieldsRequest(BaseModel):
    field_ids: list[UUID] = Field(min_length=1)


# ── Responses ─────────────────────────────────────────────────────────────────

class RecipientFieldResponse(BaseModel):
    id: UUID
    recipient_id: UUID
    field_id: UUID

    model_config = {"from_attributes": True}


class RecipientResponse(BaseModel):
    id: UUID
    session_id: UUID
    full_name: str
    email: str
    color: str
    signing_order: int
    status: str
    viewed_at: Optional[datetime]
    signed_at: Optional[datetime]
    created_at: datetime

    model_config = {"from_attributes": True}


class SigningLinkResponse(BaseModel):
    id: UUID
    recipient_id: UUID
    signing_url: str
    expires_at: datetime
    created_at: datetime

    model_config = {"from_attributes": True}


class AuditEventResponse(BaseModel):
    id: UUID
    session_id: UUID
    recipient_id: Optional[UUID]
    event_type: str
    ip_address: Optional[str]
    event_metadata: Optional[dict[str, Any]]
    created_at: datetime

    model_config = {"from_attributes": True}


class SessionProgressResponse(BaseModel):
    total: int
    pending: int
    viewed: int
    signed: int
    declined: int


class SessionResponse(BaseModel):
    id: UUID
    document_id: UUID
    title: str
    message: Optional[str]
    status: str
    signing_order: str
    expires_at: Optional[datetime]
    completed_at: Optional[datetime]
    created_at: datetime

    model_config = {"from_attributes": True}


class SessionDetailResponse(BaseModel):
    """Full session response including recipients, progress, and audit trail."""

    id: UUID
    document_id: UUID
    title: str
    message: Optional[str]
    status: str
    signing_order: str
    expires_at: Optional[datetime]
    completed_at: Optional[datetime]
    created_at: datetime
    recipients: list[RecipientResponse]
    progress: SessionProgressResponse
    recent_events: list[AuditEventResponse]

    model_config = {"from_attributes": True}


class SigningContextResponse(BaseModel):
    """
    Payload returned when a recipient opens their signing link.
    Contains everything the signing UI needs — document details,
    assigned fields, and session metadata — without exposing internal IDs
    beyond what is strictly necessary.
    """

    session_title: str
    session_message: Optional[str]
    session_expires_at: Optional[datetime]
    recipient_name: str
    recipient_email: str
    recipient_color: str
    document_id: UUID      # needed for the frontend to load the PDF
    assigned_fields: list[RecipientFieldResponse]
    already_signed: bool
