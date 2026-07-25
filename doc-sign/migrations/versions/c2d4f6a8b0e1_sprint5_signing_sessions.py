"""sprint5: signing sessions, recipients, audit trail

Revision ID: c2d4f6a8b0e1
Revises: b1e5c9f2d403
Create Date: 2026-07-01

Introduces five tables for the Sprint 5 Signing Session system:

  signing_sessions  — document-level workflow container
  recipients        — one row per signer
  recipient_fields  — links recipients to signature_fields they must complete
  signing_links     — secure, expiring, revocable tokens for passwordless access
  audit_events      — immutable append-only workflow log (JSONB metadata)

All status/type columns are VARCHAR so new values are added by updating the
Python enum only — no migration needed for new statuses or event types.
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "c2d4f6a8b0e1"
down_revision: Union[str, Sequence[str], None] = "b1e5c9f2d403"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # ── signing_sessions ──────────────────────────────────────────────────────
    op.create_table(
        "signing_sessions",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("document_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("title", sa.String(length=256), nullable=False),
        sa.Column("message", sa.Text(), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="DRAFT"),
        sa.Column("signing_order", sa.String(length=20), nullable=False, server_default="PARALLEL"),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["document_id"], ["documents.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_signing_sessions_id", "signing_sessions", ["id"])
    op.create_index(
        "ix_signing_sessions_document_id", "signing_sessions", ["document_id"]
    )

    # ── recipients ────────────────────────────────────────────────────────────
    op.create_table(
        "recipients",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("session_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("full_name", sa.String(length=256), nullable=False),
        sa.Column("email", sa.String(length=320), nullable=False),
        sa.Column("color", sa.String(length=7), nullable=False, server_default="#3B82F6"),
        sa.Column("signing_order", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="PENDING"),
        sa.Column("viewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("signed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["session_id"], ["signing_sessions.id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id"),
        # One email per session — prevents duplicate invitations
        sa.UniqueConstraint("session_id", "email", name="uq_recipients_session_email"),
    )
    op.create_index("ix_recipients_session_id", "recipients", ["session_id"])

    # ── recipient_fields ──────────────────────────────────────────────────────
    op.create_table(
        "recipient_fields",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("recipient_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("field_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["recipient_id"], ["recipients.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["field_id"], ["signature_fields.id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id"),
        # Each field belongs to exactly one recipient
        sa.UniqueConstraint("field_id", name="uq_recipient_fields_field_id"),
    )
    op.create_index("ix_recipient_fields_recipient_id", "recipient_fields", ["recipient_id"])

    # ── signing_links ─────────────────────────────────────────────────────────
    op.create_table(
        "signing_links",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("recipient_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("token", sa.String(length=64), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_accessed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["recipient_id"], ["recipients.id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("token", name="uq_signing_links_token"),
    )
    # Critical: token lookup must be O(1)
    op.create_index("ix_signing_links_token", "signing_links", ["token"])
    op.create_index("ix_signing_links_recipient_id", "signing_links", ["recipient_id"])

    # ── audit_events ──────────────────────────────────────────────────────────
    op.create_table(
        "audit_events",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("session_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("recipient_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("event_type", sa.String(length=50), nullable=False),
        sa.Column("ip_address", sa.String(length=45), nullable=True),
        sa.Column("user_agent", sa.String(length=512), nullable=True),
        sa.Column("metadata", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["session_id"], ["signing_sessions.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["recipient_id"], ["recipients.id"], ondelete="SET NULL"
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_audit_events_session_id", "audit_events", ["session_id"])
    op.create_index("ix_audit_events_recipient_id", "audit_events", ["recipient_id"])
    op.create_index("ix_audit_events_event_type", "audit_events", ["event_type"])


def downgrade() -> None:
    op.drop_index("ix_audit_events_event_type", table_name="audit_events")
    op.drop_index("ix_audit_events_recipient_id", table_name="audit_events")
    op.drop_index("ix_audit_events_session_id", table_name="audit_events")
    op.drop_table("audit_events")

    op.drop_index("ix_signing_links_recipient_id", table_name="signing_links")
    op.drop_index("ix_signing_links_token", table_name="signing_links")
    op.drop_table("signing_links")

    op.drop_index("ix_recipient_fields_recipient_id", table_name="recipient_fields")
    op.drop_table("recipient_fields")

    op.drop_index("ix_recipients_session_id", table_name="recipients")
    op.drop_table("recipients")

    op.drop_index("ix_signing_sessions_document_id", table_name="signing_sessions")
    op.drop_index("ix_signing_sessions_id", table_name="signing_sessions")
    op.drop_table("signing_sessions")
