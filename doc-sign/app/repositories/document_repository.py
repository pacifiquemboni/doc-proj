from typing import List, Optional
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.document import Document, DocumentStatus

# Statuses excluded from normal user-visible listings
_HIDDEN_STATUSES = (DocumentStatus.DELETED, DocumentStatus.TEMP)


class DocumentRepository:
    """Low-level database access for Document records."""

    async def create(self, db: AsyncSession, document: Document) -> Document:
        """Persist a new document and return the refreshed instance."""
        db.add(document)
        await db.commit()
        await db.refresh(document)
        return document

    async def get_by_id(
        self,
        db: AsyncSession,
        document_id: UUID,
        organization_id: Optional[UUID] = None,
    ) -> Optional[Document]:
        """
        Return a non-deleted document by primary key (includes TEMP).

        organization_id is optional: internal callers operating on a document
        they already resolved via another org-scoped path (signing sessions,
        fields, page insertion) omit it. Org-scoped API routes must pass it.
        """
        conditions = [Document.id == document_id, Document.status != DocumentStatus.DELETED]
        if organization_id is not None:
            conditions.append(Document.organization_id == organization_id)
        result = await db.execute(select(Document).where(*conditions))
        return result.scalar_one_or_none()

    async def get_all(
        self, db: AsyncSession, organization_id: UUID, skip: int = 0, limit: int = 20
    ) -> List[Document]:
        """Return a page of user-visible (non-deleted, non-temp) documents for an org."""
        result = await db.execute(
            select(Document)
            .where(
                Document.organization_id == organization_id,
                Document.status.not_in(_HIDDEN_STATUSES),
            )
            .order_by(Document.created_at.desc())
            .offset(skip)
            .limit(limit)
        )
        return list(result.scalars().all())

    async def count(self, db: AsyncSession, organization_id: UUID) -> int:
        """Return the total number of user-visible documents for an org."""
        result = await db.execute(
            select(func.count(Document.id)).where(
                Document.organization_id == organization_id,
                Document.status.not_in(_HIDDEN_STATUSES),
            )
        )
        return result.scalar_one()

    async def get_by_checksum(
        self, db: AsyncSession, checksum: str, organization_id: UUID
    ) -> Optional[Document]:
        """Return a user-visible document matching this checksum within an org, or None."""
        result = await db.execute(
            select(Document).where(
                Document.checksum == checksum,
                Document.organization_id == organization_id,
                Document.status.not_in(_HIDDEN_STATUSES),
            )
        )
        return result.scalar_one_or_none()

    async def update_page_count(
        self, db: AsyncSession, document_id: UUID, page_count: int
    ) -> None:
        """Update the cached page_count on a document record."""
        from sqlalchemy import update
        await db.execute(
            update(Document)
            .where(Document.id == document_id)
            .values(page_count=page_count)
        )
        await db.commit()

    async def soft_delete(
        self, db: AsyncSession, document_id: UUID, organization_id: UUID
    ) -> Optional[Document]:
        """Mark a document as DELETED and return it, or None if not found."""
        document = await self.get_by_id(db, document_id, organization_id)
        if document is None:
            return None
        document.status = DocumentStatus.DELETED
        await db.commit()
        await db.refresh(document)
        return document
