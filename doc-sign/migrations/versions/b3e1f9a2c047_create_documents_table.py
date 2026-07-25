"""create documents table

Revision ID: b3e1f9a2c047
Revises: faeda86fc524
Create Date: 2026-06-29 00:00:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "b3e1f9a2c047"
down_revision: Union[str, Sequence[str], None] = "faeda86fc524"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TYPE documentstatus AS ENUM (
            'UPLOADED', 'PROCESSING', 'READY', 'SIGNED', 'ARCHIVED', 'DELETED'
        )
        """
    )
    op.create_table(
        "documents",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("original_name", sa.String(255), nullable=False),
        sa.Column("stored_name", sa.String(255), nullable=False),
        sa.Column("mime_type", sa.String(100), nullable=False),
        sa.Column("file_size", sa.BigInteger(), nullable=False),
        sa.Column("page_count", sa.Integer(), nullable=False),
        sa.Column("checksum", sa.String(64), nullable=False),
        sa.Column(
            "status",
            postgresql.ENUM(
                "UPLOADED", "PROCESSING", "READY", "SIGNED", "ARCHIVED", "DELETED",
                name="documentstatus",
                create_type=False,
            ),
            nullable=False,
        ),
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
    )
    op.create_index("ix_documents_id", "documents", ["id"])
    op.create_index("ix_documents_checksum", "documents", ["checksum"])
    op.create_unique_constraint("uq_documents_stored_name", "documents", ["stored_name"])


def downgrade() -> None:
    op.drop_constraint("uq_documents_stored_name", "documents", type_="unique")
    op.drop_index("ix_documents_checksum", table_name="documents")
    op.drop_index("ix_documents_id", table_name="documents")
    op.drop_table("documents")
    op.execute("DROP TYPE IF EXISTS documentstatus")
