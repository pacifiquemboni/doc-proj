"""documents: property/unit scoping, decouple organization_id from local orgs

Revision ID: f1a2b3c4d5e6
Revises: d3e5f7a9b1c2
Create Date: 2026-07-25

organization_id on documents used to reference doc-sign's own `organizations`
table. Identity for tenant-scoped resources is now owned by prop-backend:
organization_id, property_id, and unit_id are opaque UUIDs copied from
prop-backend's Organization/Property/Unit records (no local FK — doc-sign
has no properties/units tables and does not validate them).

  documents.organization_id — FK to local organizations dropped, kept as a
                               plain indexed UUID column
  documents.property_id     — new, nullable, indexed
  documents.unit_id         — new, nullable, indexed
  documents.uploaded_by_id  — new, nullable, indexed (prop-backend user uuid)
"""

from typing import Sequence, Union

from alembic import op

revision: str = "f1a2b3c4d5e6"
down_revision: Union[str, Sequence[str], None] = "d3e5f7a9b1c2"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("""
        DO $$ BEGIN
            IF EXISTS (
                SELECT 1 FROM pg_constraint WHERE conname = 'fk_documents_organization_id'
            ) THEN
                ALTER TABLE documents DROP CONSTRAINT fk_documents_organization_id;
            END IF;
        END $$;
    """)

    op.execute("ALTER TABLE documents ADD COLUMN IF NOT EXISTS property_id UUID")
    op.execute("ALTER TABLE documents ADD COLUMN IF NOT EXISTS unit_id UUID")
    op.execute("ALTER TABLE documents ADD COLUMN IF NOT EXISTS uploaded_by_id UUID")

    op.execute("CREATE INDEX IF NOT EXISTS ix_documents_property_id ON documents(property_id);")
    op.execute("CREATE INDEX IF NOT EXISTS ix_documents_unit_id ON documents(unit_id);")
    op.execute("CREATE INDEX IF NOT EXISTS ix_documents_uploaded_by_id ON documents(uploaded_by_id);")


def downgrade() -> None:
    op.drop_index("ix_documents_uploaded_by_id", table_name="documents")
    op.drop_index("ix_documents_unit_id", table_name="documents")
    op.drop_index("ix_documents_property_id", table_name="documents")
    op.drop_column("documents", "uploaded_by_id")
    op.drop_column("documents", "unit_id")
    op.drop_column("documents", "property_id")

    op.execute("""
        DO $$ BEGIN
            IF NOT EXISTS (
                SELECT 1 FROM pg_constraint WHERE conname = 'fk_documents_organization_id'
            ) THEN
                ALTER TABLE documents
                    ADD CONSTRAINT fk_documents_organization_id
                    FOREIGN KEY (organization_id) REFERENCES organizations(id) ON DELETE CASCADE;
            END IF;
        END $$;
    """)
