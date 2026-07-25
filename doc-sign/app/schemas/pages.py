"""Pydantic v2 schemas for page-management endpoints."""

import enum
from datetime import datetime
from typing import Generic, List, Literal, Optional, TypeVar
from uuid import UUID

from pydantic import BaseModel, Field, field_validator

from app.core.constants import VALID_ROTATIONS

DataT = TypeVar("DataT")


# ── Re-usable envelope types ──────────────────────────────────────────────────

class APIResponse(BaseModel, Generic[DataT]):
    success: bool
    message: str
    data: Optional[DataT] = None


class APIListResponse(BaseModel, Generic[DataT]):
    success: bool
    message: str
    data: List[DataT]
    total: int


# ── Page representation ───────────────────────────────────────────────────────

class PageResponse(BaseModel):
    """Serialised representation of a single DocumentPage."""

    id: UUID
    document_id: UUID
    page_number: int
    original_page_index: Optional[int] = None
    page_width: float
    page_height: float
    rotation: int
    thumbnail_path: Optional[str] = None
    page_source: str = "ORIGINAL"
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class ViewerResponse(BaseModel):
    """Combined document + pages payload for the viewer endpoint."""

    document_id: UUID
    original_name: str
    page_count: int
    pages: List[PageResponse]

    model_config = {"from_attributes": True}


# ── Existing request bodies ───────────────────────────────────────────────────

class RotatePageRequest(BaseModel):
    degrees: int = Field(..., description="Clockwise rotation to apply: 90, 180, or 270")

    @field_validator("degrees")
    @classmethod
    def must_be_valid_rotation(cls, v: int) -> int:
        if v not in VALID_ROTATIONS:
            raise ValueError(f"degrees must be one of {sorted(VALID_ROTATIONS)}")
        return v


class ReorderPagesRequest(BaseModel):
    pages: List[int] = Field(
        ...,
        min_length=1,
        description="Ordered list of current 1-based page numbers representing the desired sequence",
    )


# ── Phase 3: page insertion request bodies ────────────────────────────────────

class PageSizeEnum(str, enum.Enum):
    A4 = "A4"
    LETTER = "LETTER"


class PageOrientationEnum(str, enum.Enum):
    PORTRAIT = "portrait"
    LANDSCAPE = "landscape"


class InsertBlankPageRequest(BaseModel):
    position: Literal["before", "after"] = Field(
        ..., description="Insert the blank page before or after the target page"
    )
    page: int = Field(..., ge=1, description="1-based target page number")
    size: PageSizeEnum = Field(PageSizeEnum.A4, description="Page size")
    orientation: PageOrientationEnum = Field(
        PageOrientationEnum.PORTRAIT, description="Page orientation"
    )


class InsertFromSourceRequest(BaseModel):
    source_document_id: UUID = Field(..., description="ID returned by the upload-source endpoint")
    pages: List[int] = Field(
        ..., min_length=1, description="1-based page numbers to import from the source document"
    )
    position: Literal["before", "after"] = Field(
        ..., description="Insert before or after the target page"
    )
    target_page: int = Field(..., ge=1, description="1-based target page number in the destination")


# ── Phase 3: upload-source response ──────────────────────────────────────────

class UploadSourceResponse(BaseModel):
    source_document_id: UUID
    original_name: str
    page_count: int
    pages: List[PageResponse]
