import enum
import uuid
from datetime import datetime

from sqlalchemy import BigInteger, DateTime, Float, ForeignKey, Integer, String
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.sql import func

from app.database.base import Base


class SignatureType(str, enum.Enum):
    DRAWN = "DRAWN"
    UPLOADED = "UPLOADED"
    TYPED = "TYPED"


class Signature(Base):
    """
    A reusable signature image (drawn, uploaded, or typed).

    image_path is relative to STORAGE_ROOT (e.g. "signatures/drawn/uuid.png").
    user_id is nullable for the MVP; Sprint 5 will link to an authenticated user.
    """

    __tablename__ = "signatures"
    __allow_unmapped__ = True

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, index=True
    )
    # nullable for MVP — Sprint 5 will enforce user ownership
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), nullable=True
    )
    # VARCHAR(20): new types (CERTIFICATE, STAMP) need no migration
    signature_type: Mapped[str] = mapped_column(String(20), nullable=False)
    # Path relative to STORAGE_ROOT — never exposed raw to clients
    image_path: Mapped[str] = mapped_column(String(512), nullable=False)
    # TYPED only
    font_name: Mapped[str | None] = mapped_column(String(100), nullable=True)
    signature_text: Mapped[str | None] = mapped_column(String(512), nullable=True)
    # Pixel dimensions of the stored image
    width: Mapped[int] = mapped_column(Integer, nullable=False)
    height: Mapped[int] = mapped_column(Integer, nullable=False)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class DocumentSignature(Base):
    """
    One signature image applied to one field on a document.

    field_id has a UNIQUE constraint — each field can only be signed once.
    Coordinates are copied from the field at signing time so the record
    is self-contained even if the field is later moved or deleted.
    """

    __tablename__ = "document_signatures"
    __allow_unmapped__ = True

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    document_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("documents.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    # UNIQUE: each field can only be signed once
    field_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("signature_fields.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
    )
    signature_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("signatures.id", ondelete="RESTRICT"),
        nullable=False,
    )
    # Snapshot of field position at signing time (field may move later, but the
    # signed PDF was generated with these coordinates)
    page_number: Mapped[int] = mapped_column(Integer, nullable=False)
    x: Mapped[float] = mapped_column(Float, nullable=False)
    y: Mapped[float] = mapped_column(Float, nullable=False)
    width: Mapped[float] = mapped_column(Float, nullable=False)
    height: Mapped[float] = mapped_column(Float, nullable=False)

    signed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    # Relationship — loaded eagerly by SignatureRepository.get_applied_for_document
    signature: Mapped["Signature"] = relationship("Signature", lazy="noload")


class SignedDocument(Base):
    """
    A finalized, signed version of a document.

    The original document is never modified — every generation creates a
    new SignedDocument pointing to a new file in storage/signed/.
    """

    __tablename__ = "signed_documents"
    __allow_unmapped__ = True

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    original_document_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("documents.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    # Path relative to STORAGE_ROOT: e.g. "signed/uuid.pdf"
    signed_document_path: Mapped[str] = mapped_column(String(512), nullable=False)
    checksum: Mapped[str] = mapped_column(String(64), nullable=False)
    file_size: Mapped[int] = mapped_column(BigInteger, nullable=False)

    signed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
