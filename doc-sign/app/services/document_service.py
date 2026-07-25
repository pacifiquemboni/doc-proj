import logging
from pathlib import Path
from typing import Optional
from uuid import UUID

from fastapi import HTTPException, UploadFile, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.models.document import Document, DocumentStatus
from app.repositories.document_repository import DocumentRepository
from app.utils.file_utils import (
    calculate_checksum,
    count_pdf_pages,
    document_path,
    enforce_size_limit,
    generate_stored_name,
    read_and_validate_pdf,
    write_file,
)

logger = logging.getLogger(__name__)
_repository = DocumentRepository()


class DocumentService:
    """Orchestrates all document business logic."""

    async def upload(
        self,
        db: AsyncSession,
        file: UploadFile,
        organization_id: UUID,
        uploaded_by_id: UUID,
        property_id: Optional[UUID] = None,
        unit_id: Optional[UUID] = None,
    ) -> Document:
        """
        Validate, deduplicate, persist, and store an uploaded PDF, scoped to
        the calling organization (and optionally a property/unit).
        After persisting, initialises DocumentPage records and thumbnails.
        """
        content = await read_and_validate_pdf(file)
        enforce_size_limit(content, settings.max_upload_size_bytes)

        checksum = calculate_checksum(content)
        if await _repository.get_by_checksum(db, checksum, organization_id):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="A document with identical content already exists.",
            )

        stored_name = generate_stored_name(file.filename or "upload.pdf")
        page_count = count_pdf_pages(content)

        await write_file(content, document_path(stored_name, settings.STORAGE_ROOT))

        document = Document(
            original_name=file.filename or "upload.pdf",
            stored_name=stored_name,
            mime_type=file.content_type or "application/pdf",
            file_size=len(content),
            page_count=page_count,
            checksum=checksum,
            status=DocumentStatus.READY,
            organization_id=organization_id,
            property_id=property_id,
            unit_id=unit_id,
            uploaded_by_id=uploaded_by_id,
        )
        document = await _repository.create(db, document)
        logger.info("Upload complete: document_id=%s  pages=%d", document.id, page_count)

        # Initialise per-page records and generate thumbnails
        from app.services.page_service import PageService
        await PageService().initialize_pages(db, document, content)

        return document

    async def list(
        self, db: AsyncSession, organization_id: UUID, skip: int, limit: int
    ) -> tuple[list[Document], int]:
        """Return a page of documents and the total non-deleted count for an org."""
        documents = await _repository.get_all(db, organization_id, skip=skip, limit=limit)
        total = await _repository.count(db, organization_id)
        return documents, total

    async def get(self, db: AsyncSession, document_id: UUID, organization_id: UUID) -> Document:
        """Return a document or raise 404."""
        doc = await _repository.get_by_id(db, document_id, organization_id)
        if doc is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Document not found.",
            )
        return doc

    async def delete(self, db: AsyncSession, document_id: UUID, organization_id: UUID) -> Document:
        """Soft-delete a document or raise 404."""
        doc = await _repository.soft_delete(db, document_id, organization_id)
        if doc is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Document not found.",
            )
        return doc

    async def resolve_file(
        self, db: AsyncSession, document_id: UUID, organization_id: UUID
    ) -> tuple[Document, Path]:
        """Return the document and its on-disk path, raising 404 if either is missing."""
        doc = await self.get(db, document_id, organization_id)
        path = document_path(doc.stored_name, settings.STORAGE_ROOT)
        if not path.exists():
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Document record exists but file is missing from storage.",
            )
        return doc, path
