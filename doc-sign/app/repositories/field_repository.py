"""
FieldRepository — all database access for SignatureField records.

No business logic lives here. Every method performs one focused
database operation and returns ORM objects or primitives.
"""

import logging
from uuid import UUID

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.signature_field import SignatureField

logger = logging.getLogger(__name__)


class FieldRepository:

    async def create(self, db: AsyncSession, field: SignatureField) -> SignatureField:
        db.add(field)
        await db.flush()
        await db.refresh(field)
        return field

    async def get_by_id(
        self, db: AsyncSession, field_id: UUID
    ) -> SignatureField | None:
        result = await db.execute(
            select(SignatureField).where(SignatureField.id == field_id)
        )
        return result.scalar_one_or_none()

    async def get_by_document(
        self, db: AsyncSession, document_id: UUID
    ) -> list[SignatureField]:
        """All fields for a document, ordered by page then z_index then created_at."""
        result = await db.execute(
            select(SignatureField)
            .where(SignatureField.document_id == document_id)
            .order_by(
                SignatureField.page_number,
                SignatureField.z_index,
                SignatureField.created_at,
            )
        )
        return list(result.scalars().all())

    async def get_by_page(
        self, db: AsyncSession, document_id: UUID, page_number: int
    ) -> list[SignatureField]:
        """All fields on a specific page, ordered by z_index then created_at."""
        result = await db.execute(
            select(SignatureField)
            .where(
                SignatureField.document_id == document_id,
                SignatureField.page_number == page_number,
            )
            .order_by(SignatureField.z_index, SignatureField.created_at)
        )
        return list(result.scalars().all())

    async def update(self, db: AsyncSession, field: SignatureField) -> SignatureField:
        """Flush in-memory attribute changes to the DB. Caller must commit."""
        await db.flush()
        await db.refresh(field)
        return field

    async def delete(self, db: AsyncSession, field: SignatureField) -> None:
        await db.delete(field)
        await db.flush()
        logger.debug("delete: field_id=%s", field.id)

    async def delete_all_for_document(
        self, db: AsyncSession, document_id: UUID
    ) -> None:
        """Hard-delete every field belonging to a document."""
        await db.execute(
            delete(SignatureField).where(SignatureField.document_id == document_id)
        )
        await db.flush()
        logger.debug("delete_all_for_document: document_id=%s", document_id)
