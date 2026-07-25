"""sprint4: add signatures, document_signatures, signed_documents tables

Revision ID: b1e5c9f2d403
Revises: a8d3f2e1c097
Create Date: 2026-06-30

Introduces the three tables used by the Sprint 4 Electronic Signature Engine.

  signatures           — reusable signature images (drawn / uploaded / typed)
  document_signatures  — one applied signature per field (UNIQUE on field_id)
  signed_documents     — finalized signed PDFs (original is never modified)

Coordinate columns in document_signatures are copied from signature_fields at
signing time so each record is self-contained and immutable after creation.
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "b1e5c9f2d403"
down_revision: Union[str, Sequence[str], None] = "a8d3f2e1c097"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # ── signatures ────────────────────────────────────────────────────────────
    op.create_table(
        "signatures",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("signature_type", sa.String(length=20), nullable=False),
        sa.Column("image_path", sa.String(length=512), nullable=False),
        sa.Column("font_name", sa.String(length=100), nullable=True),
        sa.Column("signature_text", sa.String(length=512), nullable=True),
        sa.Column("width", sa.Integer(), nullable=False),
        sa.Column("height", sa.Integer(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_signatures_id", "signatures", ["id"])
    op.create_index("ix_signatures_user_id", "signatures", ["user_id"])

    # ── document_signatures ───────────────────────────────────────────────────
    op.create_table(
        "document_signatures",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("document_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("field_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("signature_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("page_number", sa.Integer(), nullable=False),
        sa.Column("x", sa.Float(), nullable=False),
        sa.Column("y", sa.Float(), nullable=False),
        sa.Column("width", sa.Float(), nullable=False),
        sa.Column("height", sa.Float(), nullable=False),
        sa.Column(
            "signed_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["document_id"], ["documents.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["field_id"], ["signature_fields.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["signature_id"], ["signatures.id"], ondelete="RESTRICT"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("field_id", name="uq_document_signatures_field_id"),
    )
    op.create_index(
        "ix_document_signatures_document_id",
        "document_signatures",
        ["document_id"],
    )

    # ── signed_documents ──────────────────────────────────────────────────────
    op.create_table(
        "signed_documents",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column(
            "original_document_id", postgresql.UUID(as_uuid=True), nullable=False
        ),
        sa.Column("signed_document_path", sa.String(length=512), nullable=False),
        sa.Column("checksum", sa.String(length=64), nullable=False),
        sa.Column("file_size", sa.BigInteger(), nullable=False),
        sa.Column(
            "signed_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["original_document_id"], ["documents.id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_signed_documents_original_document_id",
        "signed_documents",
        ["original_document_id"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_signed_documents_original_document_id",
        table_name="signed_documents",
    )
    op.drop_table("signed_documents")

    op.drop_index(
        "ix_document_signatures_document_id",
        table_name="document_signatures",
    )
    op.drop_table("document_signatures")

    op.drop_index("ix_signatures_user_id", table_name="signatures")
    op.drop_index("ix_signatures_id", table_name="signatures")
    op.drop_table("signatures")
