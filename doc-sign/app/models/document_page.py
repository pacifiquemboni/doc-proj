import enum
import uuid
from datetime import datetime
from typing import Optional

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.sql import func, expression

from app.database.base import Base


class PageSource(str, enum.Enum):
    ORIGINAL = "ORIGINAL"
    BLANK = "BLANK"
    IMPORTED = "IMPORTED"
    DUPLICATE = "DUPLICATE"


class DocumentPage(Base):
    """
    Tracks per-page metadata and pending edits for a document.

    `original_page_index` is the 0-based position in the *original* uploaded
    PDF and is NULL for BLANK, IMPORTED, and DUPLICATE pages.

    `page_number` is the 1-based position in the *current* logical document
    and changes whenever the user reorders pages.

    `page_source` records the origin of each page so the save engine can
    reconstruct the final PDF correctly.

    `source_doc_stored_name` and `source_page_index` provide a pointer into
    the source PDF for IMPORTED and DUPLICATE pages.
    """

    __tablename__ = "document_pages"
    __table_args__ = (
        UniqueConstraint(
            "document_id",
            "original_page_index",
            name="uq_document_pages_doc_original_idx",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    document_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("documents.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    # 0-based index into the original/on-disk PDF — NULL for blank/imported/duplicate pages
    original_page_index: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    # 1-based position in the current logical document; NULL when deleted
    page_number: Mapped[Optional[int]] = mapped_column(Integer, nullable=True, index=True)

    page_width: Mapped[float] = mapped_column(Float, nullable=False)
    page_height: Mapped[float] = mapped_column(Float, nullable=False)
    rotation: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    thumbnail_path: Mapped[Optional[str]] = mapped_column(String(512), nullable=True)
    is_deleted: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=expression.false(), default=False
    )

    # ── Phase 3: page insertion ───────────────────────────────────────────────
    page_source: Mapped[str] = mapped_column(
        String(20), nullable=False, default=PageSource.ORIGINAL, server_default="ORIGINAL"
    )
    # Relative path from STORAGE_ROOT for IMPORTED/DUPLICATE source pages
    # e.g. "documents/uuid.pdf" or "temp/uuid.pdf"
    source_doc_stored_name: Mapped[Optional[str]] = mapped_column(String(512), nullable=True)
    # 0-based page index within the source document
    source_page_index: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    document: Mapped["Document"] = relationship(  # type: ignore[name-defined]
        "Document", back_populates="pages", lazy="noload"
    )
