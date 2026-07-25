"""sprint3: add signature_fields table

Revision ID: a8d3f2e1c097
Revises: e7a3c1f0b825
Create Date: 2026-06-30

Introduces the signature_fields table used by the Signature Field Designer.
Fields are stored as pure metadata — the PDF is never modified at this stage.

Coordinate columns (x, y, width, height) use PDF point space:
  - origin at the bottom-left corner of the page (ISO 32000 spec)
  - values validated by the service against document_pages.page_width/page_height

field_type is VARCHAR(20) rather than a PG enum so new types
(radio, stamp, attachment) can be added via a Python enum change only.
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "a8d3f2e1c097"
down_revision: Union[str, Sequence[str], None] = "e7a3c1f0b825"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "signature_fields",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("document_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("page_number", sa.Integer(), nullable=False),
        sa.Column("field_type", sa.String(length=20), nullable=False),
        sa.Column("recipient_id", postgresql.UUID(as_uuid=True), nullable=True),
        # Position in PDF coordinate space
        sa.Column("x", sa.Float(), nullable=False),
        sa.Column("y", sa.Float(), nullable=False),
        sa.Column("width", sa.Float(), nullable=False),
        sa.Column("height", sa.Float(), nullable=False),
        sa.Column("rotation", sa.Float(), nullable=False, server_default="0"),
        # Appearance
        sa.Column("label", sa.String(length=256), nullable=True),
        sa.Column("placeholder", sa.String(length=256), nullable=True),
        sa.Column("required", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("locked", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("visible", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column("z_index", sa.Integer(), nullable=False, server_default="0"),
        # Audit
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
        sa.ForeignKeyConstraint(
            ["document_id"], ["documents.id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    # Fast lookups: all fields for a document, all fields on a specific page
    op.create_index(
        "ix_signature_fields_document_id",
        "signature_fields",
        ["document_id"],
    )
    op.create_index(
        "ix_signature_fields_document_page",
        "signature_fields",
        ["document_id", "page_number"],
    )


def downgrade() -> None:
    op.drop_index("ix_signature_fields_document_page", table_name="signature_fields")
    op.drop_index("ix_signature_fields_document_id", table_name="signature_fields")
    op.drop_table("signature_fields")
