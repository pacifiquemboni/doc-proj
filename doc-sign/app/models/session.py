"""
SQLAlchemy models for Sprint 5 — Signing Sessions.

Table hierarchy:
    signing_sessions   — one per document, orchestrates the signing workflow
    recipients         — each person who must sign
    recipient_fields   — which signature_fields belong to each recipient
    signing_links      — secure short-lived tokens distributed to recipients
    audit_events       — immutable append-only log of every workflow action
"""

import enum
import uuid
from datetime import datetime
from typing import Optional

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.sql import func

from app.database.base import Base


# ── Enums ─────────────────────────────────────────────────────────────────────

class SessionStatus(str, enum.Enum):
    DRAFT      = "DRAFT"
    SENT       = "SENT"
    IN_PROGRESS = "IN_PROGRESS"
    COMPLETED  = "COMPLETED"
    DECLINED   = "DECLINED"
    EXPIRED    = "EXPIRED"
    CANCELLED  = "CANCELLED"


class SigningOrderMode(str, enum.Enum):
    PARALLEL   = "PARALLEL"    # all recipients sign simultaneously
    SEQUENTIAL = "SEQUENTIAL"  # recipients sign one after another in order


class RecipientStatus(str, enum.Enum):
    PENDING  = "PENDING"
    VIEWED   = "VIEWED"
    SIGNED   = "SIGNED"
    DECLINED = "DECLINED"
    EXPIRED  = "EXPIRED"


class AuditEventType(str, enum.Enum):
    SESSION_CREATED      = "SESSION_CREATED"
    RECIPIENT_ADDED      = "RECIPIENT_ADDED"
    FIELD_ASSIGNED       = "FIELD_ASSIGNED"
    EMAIL_SENT           = "EMAIL_SENT"
    LINK_OPENED          = "LINK_OPENED"
    DOCUMENT_VIEWED      = "DOCUMENT_VIEWED"
    FIELD_COMPLETED      = "FIELD_COMPLETED"
    SIGNATURE_APPLIED    = "SIGNATURE_APPLIED"
    SIGNING_COMPLETED    = "SIGNING_COMPLETED"
    DOCUMENT_DOWNLOADED  = "DOCUMENT_DOWNLOADED"
    REMINDER_SENT        = "REMINDER_SENT"
    SESSION_EXPIRED      = "SESSION_EXPIRED"
    SESSION_CANCELLED    = "SESSION_CANCELLED"
    SESSION_DECLINED     = "SESSION_DECLINED"
    LINK_REVOKED         = "LINK_REVOKED"


# ── Models ────────────────────────────────────────────────────────────────────

class SigningSession(Base):
    """
    Orchestrates a complete signing workflow for one document.

    A document may have multiple signing sessions (e.g. re-sent after expiry),
    but only one should be in SENT/IN_PROGRESS state at a time (enforced by
    the service layer).
    """

    __tablename__ = "signing_sessions"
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
    title: Mapped[str] = mapped_column(String(256), nullable=False)
    message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    # VARCHAR(20) — no PG enum so new statuses need no migration
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default=SessionStatus.DRAFT, server_default="DRAFT"
    )
    signing_order: Mapped[str] = mapped_column(
        String(20), nullable=False, default=SigningOrderMode.PARALLEL, server_default="PARALLEL"
    )
    expires_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

    recipients: Mapped[list["Recipient"]] = relationship(
        "Recipient",
        back_populates="session",
        lazy="noload",
        cascade="all, delete-orphan",
        order_by="Recipient.signing_order",
    )


class Recipient(Base):
    """
    One person who must sign (or has already signed) within a signing session.

    `signing_order` is the 1-based position in sequential signing mode.
    In parallel mode, all recipients have signing_order=1 (or any value — it is ignored).
    """

    __tablename__ = "recipients"
    __allow_unmapped__ = True

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    session_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("signing_sessions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    full_name: Mapped[str] = mapped_column(String(256), nullable=False)
    email: Mapped[str] = mapped_column(String(320), nullable=False)
    # Hex colour used by the frontend to highlight this recipient's fields
    color: Mapped[str] = mapped_column(String(7), nullable=False, server_default="#3B82F6")
    signing_order: Mapped[int] = mapped_column(Integer, nullable=False, server_default="1")
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default=RecipientStatus.PENDING, server_default="PENDING"
    )
    viewed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    signed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    session: Mapped["SigningSession"] = relationship(
        "SigningSession", back_populates="recipients", lazy="noload"
    )
    fields: Mapped[list["RecipientField"]] = relationship(
        "RecipientField",
        back_populates="recipient",
        lazy="noload",
        cascade="all, delete-orphan",
    )
    signing_links: Mapped[list["SigningLink"]] = relationship(
        "SigningLink",
        back_populates="recipient",
        lazy="noload",
        cascade="all, delete-orphan",
    )


class RecipientField(Base):
    """
    Associates a recipient with a signature_field they are responsible for filling.

    UNIQUE(field_id) ensures each field belongs to exactly one recipient.
    """

    __tablename__ = "recipient_fields"
    __allow_unmapped__ = True

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    recipient_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("recipients.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    field_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("signature_fields.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,  # one recipient per field
    )

    recipient: Mapped["Recipient"] = relationship(
        "Recipient", back_populates="fields", lazy="noload"
    )


class SigningLink(Base):
    """
    A secure, expiring, revocable token that gives a recipient access to the
    signing interface without requiring a user account.

    Tokens are generated with secrets.token_urlsafe(32) (256-bit entropy).
    A recipient may have multiple links (one per resend), but only the latest
    non-revoked, non-expired link is valid.
    """

    __tablename__ = "signing_links"
    __allow_unmapped__ = True

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    recipient_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("recipients.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    token: Mapped[str] = mapped_column(String(64), nullable=False, unique=True, index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    last_accessed_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    revoked: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    recipient: Mapped["Recipient"] = relationship(
        "Recipient", back_populates="signing_links", lazy="noload"
    )


class AuditEvent(Base):
    """
    Immutable, append-only log entry.

    The service layer MUST NOT issue UPDATE or DELETE against this table.
    Every workflow action appends a new row. metadata is flexible JSONB
    for action-specific context (IP, email addresses, durations, etc.).
    """

    __tablename__ = "audit_events"
    __allow_unmapped__ = True

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    session_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("signing_sessions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    # Nullable — session-level events (e.g. SESSION_CREATED) have no recipient
    recipient_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("recipients.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    event_type: Mapped[str] = mapped_column(String(50), nullable=False)
    ip_address: Mapped[Optional[str]] = mapped_column(String(45), nullable=True)
    user_agent: Mapped[Optional[str]] = mapped_column(String(512), nullable=True)
    event_metadata: Mapped[Optional[dict]] = mapped_column("metadata", JSONB, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
