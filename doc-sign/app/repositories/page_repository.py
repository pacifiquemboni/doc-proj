"""
PageRepository — all database access for DocumentPage records.

No business logic lives here. Every method performs exactly one focused
database operation and returns ORM objects or primitives.
"""

import logging
from typing import List, Optional
from uuid import UUID

from sqlalchemy import select, update, delete
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.document_page import DocumentPage

logger = logging.getLogger(__name__)


class PageRepository:
    """Low-level database access for DocumentPage records."""

    async def bulk_create(
        self, db: AsyncSession, pages: List[DocumentPage]
    ) -> List[DocumentPage]:
        """Persist a batch of new page records and return refreshed instances."""
        db.add_all(pages)
        await db.flush()           # assign PKs without committing the outer tx
        for page in pages:
            await db.refresh(page)
        await db.commit()
        logger.debug("bulk_create: persisted %d page records", len(pages))
        return pages

    async def get_active_pages(
        self, db: AsyncSession, document_id: UUID
    ) -> List[DocumentPage]:
        """Return all non-deleted pages for a document, ordered by page_number."""
        result = await db.execute(
            select(DocumentPage)
            .where(
                DocumentPage.document_id == document_id,
                DocumentPage.is_deleted.is_(False),
            )
            .order_by(DocumentPage.page_number)
        )
        return list(result.scalars().all())

    async def get_all_pages(
        self, db: AsyncSession, document_id: UUID
    ) -> List[DocumentPage]:
        """Return ALL page records (including deleted) for a document."""
        result = await db.execute(
            select(DocumentPage)
            .where(DocumentPage.document_id == document_id)
            .order_by(DocumentPage.original_page_index)
        )
        return list(result.scalars().all())

    async def get_by_page_number(
        self, db: AsyncSession, document_id: UUID, page_number: int
    ) -> Optional[DocumentPage]:
        """Return the active page at a given 1-based page_number, or None."""
        result = await db.execute(
            select(DocumentPage).where(
                DocumentPage.document_id == document_id,
                DocumentPage.page_number == page_number,
                DocumentPage.is_deleted.is_(False),
            )
        )
        return result.scalar_one_or_none()

    async def update_rotation(
        self, db: AsyncSession, page_id: UUID, new_rotation: int
    ) -> None:
        """Update the rotation field for a single page and commit."""
        await db.execute(
            update(DocumentPage)
            .where(DocumentPage.id == page_id)
            .values(rotation=new_rotation)
        )
        await db.commit()
        logger.debug("update_rotation: page_id=%s  rotation=%d°", page_id, new_rotation)

    async def update_thumbnail_path(
        self, db: AsyncSession, page_id: UUID, path: str
    ) -> None:
        """Persist the thumbnail path for a page."""
        await db.execute(
            update(DocumentPage)
            .where(DocumentPage.id == page_id)
            .values(thumbnail_path=path)
        )
        await db.commit()

    async def soft_delete_page(
        self, db: AsyncSession, page_id: UUID
    ) -> None:
        """Mark a page as deleted and clear its page_number."""
        await db.execute(
            update(DocumentPage)
            .where(DocumentPage.id == page_id)
            .values(is_deleted=True, page_number=None)
        )
        await db.commit()
        logger.debug("soft_delete_page: page_id=%s", page_id)

    async def renumber_pages(
        self, db: AsyncSession, document_id: UUID, ordered_page_ids: List[UUID]
    ) -> None:
        """
        Assign new sequential page_numbers (1-based) to the given pages.

        ordered_page_ids defines the new logical order.
        """
        for new_number, page_id in enumerate(ordered_page_ids, start=1):
            await db.execute(
                update(DocumentPage)
                .where(DocumentPage.id == page_id)
                .values(page_number=new_number)
            )
        await db.commit()
        logger.debug(
            "renumber_pages: document_id=%s  %d pages renumbered",
            document_id, len(ordered_page_ids),
        )

    async def delete_all_for_document(
        self, db: AsyncSession, document_id: UUID
    ) -> None:
        """Hard-delete all page records for a document (used after a successful save)."""
        await db.execute(
            delete(DocumentPage).where(DocumentPage.document_id == document_id)
        )
        await db.commit()

    async def shift_page_numbers(
        self, db: AsyncSession, document_id: UUID, from_page: int, delta: int
    ) -> None:
        """
        Shift page_number by `delta` for all active pages with page_number >= from_page.
        Used when inserting pages to make room for the new entries.
        """
        await db.execute(
            update(DocumentPage)
            .where(
                DocumentPage.document_id == document_id,
                DocumentPage.is_deleted.is_(False),
                DocumentPage.page_number >= from_page,
            )
            .values(page_number=DocumentPage.page_number + delta)
        )
        await db.commit()
        logger.debug(
            "shift_page_numbers: document_id=%s  from=%d  delta=%+d",
            document_id, from_page, delta,
        )

    async def insert_page_record(
        self, db: AsyncSession, page: DocumentPage
    ) -> DocumentPage:
        """Persist a single new page record and return the refreshed instance."""
        db.add(page)
        await db.flush()
        await db.refresh(page)
        await db.commit()
        return page

    async def insert_page_records(
        self, db: AsyncSession, pages: list[DocumentPage]
    ) -> list[DocumentPage]:
        """Persist multiple new page records and return refreshed instances."""
        db.add_all(pages)
        await db.flush()
        for p in pages:
            await db.refresh(p)
        await db.commit()
        return pages
