"""Pydantic v2 schemas for the Sprint 4 Signature Engine."""

from datetime import datetime
from typing import Optional
from uuid import UUID

from pydantic import BaseModel, Field

from app.models.signature import SignatureType
from app.schemas.pages import APIResponse  # noqa: F401 — re-exported for routes

__all__ = [
    "APIResponse",
    "TypeSignatureRequest",
    "ApplySignatureRequest",
    "SignatureResponse",
    "DocumentSignatureResponse",
    "SignedDocumentResponse",
]


# ── Requests ──────────────────────────────────────────────────────────────────

class TypeSignatureRequest(BaseModel):
    text: str = Field(min_length=1, max_length=256, description="Text to render as signature")
    font: str = Field(
        default="Pacifico",
        max_length=100,
        description="Font name. Place TTF files in the project fonts/ directory.",
    )


class ApplySignatureRequest(BaseModel):
    signature_id: UUID


# ── Responses ─────────────────────────────────────────────────────────────────

class SignatureResponse(BaseModel):
    id: UUID
    signature_type: str
    font_name: Optional[str]
    signature_text: Optional[str]
    width: int
    height: int
    created_at: datetime

    model_config = {"from_attributes": True}


class DocumentSignatureResponse(BaseModel):
    id: UUID
    document_id: UUID
    field_id: UUID
    signature_id: UUID
    page_number: int
    x: float
    y: float
    width: float
    height: float
    signed_at: datetime

    model_config = {"from_attributes": True}


class SignedDocumentResponse(BaseModel):
    id: UUID
    original_document_id: UUID
    checksum: str
    file_size: int
    signed_at: datetime

    model_config = {"from_attributes": True}
