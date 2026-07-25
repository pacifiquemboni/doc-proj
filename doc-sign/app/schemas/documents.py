from datetime import datetime
from typing import Generic, List, Optional, TypeVar
from uuid import UUID

from pydantic import BaseModel

from app.models.document import DocumentStatus

DataT = TypeVar("DataT")


class DocumentResponse(BaseModel):
    """Serialised representation of a Document record."""

    id: UUID
    original_name: str
    stored_name: str
    mime_type: str
    file_size: int
    page_count: int
    checksum: str
    status: DocumentStatus
    organization_id: Optional[UUID] = None
    property_id: Optional[UUID] = None
    unit_id: Optional[UUID] = None
    uploaded_by_id: Optional[UUID] = None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class APIResponse(BaseModel, Generic[DataT]):
    """Single-item envelope used by all endpoints."""

    success: bool
    message: str
    data: DataT | None = None


class APIListResponse(BaseModel, Generic[DataT]):
    """Paginated list envelope."""

    success: bool
    message: str
    data: List[DataT]
    total: int
