"""phase3: page insertion — add page_source fields and TEMP document status

Revision ID: e7a3c1f0b825
Revises: c4f2a1b8d903
Create Date: 2026-06-30 00:00:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "e7a3c1f0b825"
down_revision: Union[str, Sequence[str], None] = "c4f2a1b8d903"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 1. Extend the documentstatus enum with TEMP
    op.execute("ALTER TYPE documentstatus ADD VALUE IF NOT EXISTS 'TEMP'")

    # 2. Make original_page_index nullable (blank/imported/duplicate pages have no index)
    op.alter_column(
        "document_pages",
        "original_page_index",
        existing_type=sa.Integer(),
        nullable=True,
    )

    # 3. Add page_source — records origin of each page (ORIGINAL/BLANK/IMPORTED/DUPLICATE)
    op.add_column(
        "document_pages",
        sa.Column(
            "page_source",
            sa.String(20),
            nullable=False,
            server_default="ORIGINAL",
        ),
    )

    # 4. Add source reference columns for IMPORTED and DUPLICATE pages
    op.add_column(
        "document_pages",
        sa.Column("source_doc_stored_name", sa.String(512), nullable=True),
    )
    op.add_column(
        "document_pages",
        sa.Column("source_page_index", sa.Integer(), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("document_pages", "source_page_index")
    op.drop_column("document_pages", "source_doc_stored_name")
    op.drop_column("document_pages", "page_source")

    op.alter_column(
        "document_pages",
        "original_page_index",
        existing_type=sa.Integer(),
        nullable=False,
    )
    # Note: PostgreSQL does not support removing enum values — TEMP stays in the type on downgrade
