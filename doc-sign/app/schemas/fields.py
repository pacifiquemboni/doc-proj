"""Pydantic v2 schemas for the Sprint 3 Signature Field Designer."""

from datetime import datetime
from typing import Optional
from uuid import UUID

from pydantic import BaseModel, Field

from app.models.signature_field import FieldType
from app.schemas.pages import APIListResponse, APIResponse  # noqa: F401 — re-exported for routes

__all__ = [
    "APIResponse",
    "APIListResponse",
    "CreateFieldRequest",
    "UpdateFieldRequest",
    "MoveFieldRequest",
    "ResizeFieldRequest",
    "FieldResponse",
    "PageFieldGroup",
]


# ── Request bodies ─────────────────────────────────────────────────────────────

class CreateFieldRequest(BaseModel):
    field_type: FieldType
    page_number: int = Field(ge=1, description="1-based page number in the document")
    x: float = Field(ge=0, description="Left edge in PDF points from page origin")
    y: float = Field(ge=0, description="Bottom edge in PDF points from page origin")
    width: float = Field(gt=0, description="Field width in PDF points")
    height: float = Field(gt=0, description="Field height in PDF points")
    rotation: float = Field(default=0.0, ge=0.0, lt=360.0)
    label: Optional[str] = Field(default=None, max_length=256)
    placeholder: Optional[str] = Field(default=None, max_length=256)
    required: bool = False
    locked: bool = False
    visible: bool = True
    z_index: int = Field(default=0, ge=0)
    recipient_id: Optional[UUID] = None


class UpdateFieldRequest(BaseModel):
    """Partial update — every field is optional. Omitted fields are unchanged."""

    x: Optional[float] = Field(default=None, ge=0)
    y: Optional[float] = Field(default=None, ge=0)
    width: Optional[float] = Field(default=None, gt=0)
    height: Optional[float] = Field(default=None, gt=0)
    rotation: Optional[float] = Field(default=None, ge=0.0, lt=360.0)
    label: Optional[str] = Field(default=None, max_length=256)
    placeholder: Optional[str] = Field(default=None, max_length=256)
    required: Optional[bool] = None
    locked: Optional[bool] = None
    visible: Optional[bool] = None
    z_index: Optional[int] = Field(default=None, ge=0)
    recipient_id: Optional[UUID] = None


class MoveFieldRequest(BaseModel):
    x: float = Field(ge=0, description="New left edge in PDF points")
    y: float = Field(ge=0, description="New bottom edge in PDF points")


class ResizeFieldRequest(BaseModel):
    width: float = Field(gt=0, description="New width in PDF points")
    height: float = Field(gt=0, description="New height in PDF points")


# ── Response shapes ────────────────────────────────────────────────────────────

class FieldResponse(BaseModel):
    id: UUID
    document_id: UUID
    page_number: int
    field_type: str
    recipient_id: Optional[UUID]
    x: float
    y: float
    width: float
    height: float
    rotation: float
    label: Optional[str]
    placeholder: Optional[str]
    required: bool
    locked: bool
    visible: bool
    z_index: int
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class PageFieldGroup(BaseModel):
    """All fields on a single page, ordered by z_index then created_at."""

    page_number: int
    fields: list[FieldResponse]
