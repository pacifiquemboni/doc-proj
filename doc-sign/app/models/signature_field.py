import enum
import uuid
from datetime import datetime
from typing import Optional

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func

from app.database.base import Base


class FieldType(str, enum.Enum):
    SIGNATURE = "SIGNATURE"
    INITIAL = "INITIAL"
    TEXT = "TEXT"
    DATE = "DATE"
    CHECKBOX = "CHECKBOX"


class SignatureField(Base):
    """
    Stores the position and metadata for a single signature/form field on a document page.

    Coordinates are in PDF point space (origin: bottom-left of the page).
    The field is purely metadata — the PDF file is never modified during the design phase.
    Sprint 4 will render signed content at these coordinates onto the final PDF.
    """

    __tablename__ = "signature_fields"
    __allow_unmapped__ = True

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, index=True
    )
    document_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("documents.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    page_number: Mapped[int] = mapped_column(Integer, nullable=False)

    # VARCHAR so new types are added by updating the Python enum only (no migration needed)
    field_type: Mapped[str] = mapped_column(String(20), nullable=False)

    # Nullable: will be populated in Sprint 4 when recipients are assigned
    recipient_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), nullable=True
    )

    # ── Position (PDF coordinate space, origin bottom-left) ───────────────────
    x: Mapped[float] = mapped_column(Float, nullable=False)
    y: Mapped[float] = mapped_column(Float, nullable=False)
    width: Mapped[float] = mapped_column(Float, nullable=False)
    height: Mapped[float] = mapped_column(Float, nullable=False)
    rotation: Mapped[float] = mapped_column(
        Float, nullable=False, default=0.0, server_default="0"
    )

    # ── Appearance ────────────────────────────────────────────────────────────
    label: Mapped[Optional[str]] = mapped_column(String(256), nullable=True)
    placeholder: Mapped[Optional[str]] = mapped_column(String(256), nullable=True)
    required: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false"
    )
    locked: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false"
    )
    visible: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default="true"
    )
    z_index: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )

    # ── Audit ─────────────────────────────────────────────────────────────────
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )
