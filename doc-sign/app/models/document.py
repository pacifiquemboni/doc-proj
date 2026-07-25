import enum
import uuid
from typing import List, TYPE_CHECKING

from sqlalchemy import BigInteger, Column, DateTime, Enum as SAEnum, Integer, String
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func

from app.database.base import Base

if TYPE_CHECKING:
    from app.models.document_page import DocumentPage


class DocumentStatus(str, enum.Enum):
    UPLOADED = "UPLOADED"
    PROCESSING = "PROCESSING"
    READY = "READY"
    SIGNED = "SIGNED"
    ARCHIVED = "ARCHIVED"
    DELETED = "DELETED"
    TEMP = "TEMP"  # temporary source PDF for page insertion — excluded from normal listings


class Document(Base):
    """SQLAlchemy ORM model for the documents table."""

    __tablename__ = "documents"
    __allow_unmapped__ = True

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, index=True)
    original_name = Column(String(255), nullable=False)
    stored_name = Column(String(255), nullable=False, unique=True)
    mime_type = Column(String(100), nullable=False)
    file_size = Column(BigInteger, nullable=False)
    page_count = Column(Integer, nullable=False)
    checksum = Column(String(64), nullable=False, index=True)
    status = Column(
        SAEnum(DocumentStatus, name="documentstatus"),
        nullable=False,
        default=DocumentStatus.UPLOADED,
    )

    # Tenant/ownership scoping. These are prop-backend identifiers (Organization/
    # Property/Unit/User uuids) — doc-sign has no local tables for them, so
    # there is no FK, just an indexed reference copied at upload time.
    organization_id = Column(UUID(as_uuid=True), nullable=True, index=True)
    property_id = Column(UUID(as_uuid=True), nullable=True, index=True)
    unit_id = Column(UUID(as_uuid=True), nullable=True, index=True)
    uploaded_by_id = Column(UUID(as_uuid=True), nullable=True, index=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    pages: List["DocumentPage"] = relationship(
        "DocumentPage",
        back_populates="document",
        cascade="all, delete-orphan",
        lazy="noload",
        order_by="DocumentPage.page_number",
    )
