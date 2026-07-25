"""
PageService — orchestrates all page-management business logic.

Interaction map:
    API route
        → PageService          (this file)
            → PageRepository   (database reads / writes)
            → PdfEngine        (open / validate / save)
            → PageEngine       (in-memory page manipulation)
            → ThumbnailEngine  (render thumbnails)
            → file system      (via asyncio.to_thread)

No SQL, no direct file I/O, and no PDF manipulation belongs in this service.
"""

import asyncio
import logging
from pathlib import Path
from typing import Literal
from uuid import UUID

import fitz

from fastapi import HTTPException, UploadFile, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.constants import PAGE_SIZES, VALID_ROTATIONS
from app.core.exceptions import (
    CorruptedPDFException,
    EncryptedPDFException,
    PageNotFoundException,
    ReorderValidationException,
    StorageFailureException,
    ThumbnailGenerationFailureException,
)
from app.engines.pdf.page_engine import PageEngine
from app.engines.pdf.pdf_engine import PdfEngine
from app.engines.pdf.thumbnail_engine import ThumbnailEngine
from app.models.document import Document, DocumentStatus
from app.models.document_page import DocumentPage, PageSource
from app.repositories.document_repository import DocumentRepository
from app.repositories.page_repository import PageRepository
from app.utils.file_utils import (
    calculate_checksum,
    document_path,
    generate_stored_name,
    read_and_validate_pdf,
    source_path_from_relative,
    temp_document_path,
)

logger = logging.getLogger(__name__)

_page_repo = PageRepository()
_doc_repo = DocumentRepository()


class PageService:
    """All business logic for page-level document operations."""

    # ── Initialisation (called once after upload or save) ─────────────────────

    async def initialize_pages(
        self, db: AsyncSession, document: Document, pdf_bytes: bytes
    ) -> None:
        """
        Extract page metadata from a PDF, generate thumbnails, and persist
        DocumentPage records.  All pages created here have source=ORIGINAL.
        Called by DocumentService after upload and by save_document after save.
        """
        logger.info("initialize_pages: document_id=%s", document.id)

        try:
            doc = PdfEngine.open_from_bytes(pdf_bytes)
        except (CorruptedPDFException, EncryptedPDFException) as exc:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=str(exc),
            ) from exc

        dimensions = PdfEngine.get_page_dimensions(doc)
        pages: list[DocumentPage] = []

        for idx, (width, height) in enumerate(dimensions):
            page_rotation = PdfEngine.get_page_rotation(doc, idx)
            page_record = DocumentPage(
                document_id=document.id,
                original_page_index=idx,
                page_number=idx + 1,
                page_width=width,
                page_height=height,
                rotation=page_rotation,
                page_source=PageSource.ORIGINAL,
            )
            pages.append(page_record)

        persisted = await _page_repo.bulk_create(db, pages)

        # Generate thumbnails concurrently (non-blocking)
        thumbnail_tasks = [
            ThumbnailEngine.generate(
                doc=doc,
                page_index=p.original_page_index,
                storage_root=settings.STORAGE_ROOT,
                document_id=document.id,
                page_uuid=p.id,
            )
            for p in persisted
        ]
        try:
            thumbnail_paths = await asyncio.gather(*thumbnail_tasks)
        except ThumbnailGenerationFailureException as exc:
            logger.warning("Thumbnail generation failed (non-fatal): %s", exc)
            doc.close()
            return

        # Persist thumbnail paths sequentially — asyncpg does not allow
        # concurrent operations on the same connection.
        for p, thumb_path in zip(persisted, thumbnail_paths):
            await _page_repo.update_thumbnail_path(db, p.id, str(thumb_path))

        doc.close()
        logger.info(
            "initialize_pages: %d pages initialised for document_id=%s",
            len(persisted), document.id,
        )

    # ── Reprocess (repair documents uploaded before page-init existed) ──────────

    async def reprocess_pages(self, db: AsyncSession, document_id: UUID) -> int:
        """
        Re-extract page metadata and thumbnails from the stored PDF for a
        document that has no page rows (e.g. uploaded before the migration ran).
        Clears any partial state first, then calls initialize_pages.
        Returns the number of pages created.
        """
        document = await _doc_repo.get_by_id(db, document_id)
        if document is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Document not found.",
            )

        pdf_path = document_path(document.stored_name, settings.STORAGE_ROOT)
        if not pdf_path.exists():
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Document file not found on disk.",
            )

        await _page_repo.delete_all_for_document(db, document_id)
        pdf_bytes = await asyncio.to_thread(pdf_path.read_bytes)
        await self.initialize_pages(db, document, pdf_bytes)

        pages = await _page_repo.get_active_pages(db, document_id)
        return len(pages)

    # ── Viewer ─────────────────────────────────────────────────────────────────

    async def get_viewer_data(self, db: AsyncSession, document_id: UUID) -> dict:
        """Return document metadata + page list for the viewer endpoint."""
        document = await _doc_repo.get_by_id(db, document_id)
        if document is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Document not found.",
            )
        pages = await _page_repo.get_active_pages(db, document_id)
        return {
            "document_id": document.id,
            "original_name": document.original_name,
            "page_count": len(pages),
            "pages": pages,
        }

    # ── Page list ──────────────────────────────────────────────────────────────

    async def list_pages(
        self, db: AsyncSession, document_id: UUID
    ) -> list[DocumentPage]:
        """Return all active pages for a document."""
        await self._require_document(db, document_id)
        return await _page_repo.get_active_pages(db, document_id)

    # ── Insert blank page ──────────────────────────────────────────────────────

    async def insert_blank_page(
        self,
        db: AsyncSession,
        document_id: UUID,
        position: Literal["before", "after"],
        target_page_number: int,
        size: str,
        orientation: str,
    ) -> list[DocumentPage]:
        """
        Insert a blank page immediately before or after target_page_number.
        Generates a white thumbnail and creates a DocumentPage with source=BLANK.
        Returns the updated ordered page list.
        """
        logger.info(
            "insert_blank_page: document_id=%s  position=%s  target=%d  size=%s  orientation=%s",
            document_id, position, target_page_number, size, orientation,
        )
        document = await self._require_document(db, document_id)
        active_pages = await _page_repo.get_active_pages(db, document_id)

        if not any(p.page_number == target_page_number for p in active_pages):
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Page {target_page_number} not found.",
            )

        w, h = PAGE_SIZES.get(size, PAGE_SIZES["A4"])
        if orientation == "landscape":
            w, h = h, w

        insert_at = target_page_number + 1 if position == "after" else target_page_number

        await _page_repo.shift_page_numbers(db, document_id, from_page=insert_at, delta=1)

        new_page = DocumentPage(
            document_id=document_id,
            original_page_index=None,
            page_number=insert_at,
            page_width=w,
            page_height=h,
            rotation=0,
            page_source=PageSource.BLANK,
        )
        new_page = await _page_repo.insert_page_record(db, new_page)

        blank_doc = PageEngine.create_blank_page(w, h)
        try:
            thumb_path = await ThumbnailEngine.generate(
                doc=blank_doc,
                page_index=0,
                storage_root=settings.STORAGE_ROOT,
                document_id=document_id,
                page_uuid=new_page.id,
            )
            await _page_repo.update_thumbnail_path(db, new_page.id, str(thumb_path))
        except ThumbnailGenerationFailureException as exc:
            logger.warning("Blank page thumbnail failed (non-fatal): %s", exc)
        finally:
            blank_doc.close()

        await _doc_repo.update_page_count(db, document_id, len(active_pages) + 1)

        logger.info("insert_blank_page: inserted at page_number=%d", insert_at)
        return await _page_repo.get_active_pages(db, document_id)

    # ── Upload source PDF (for page insertion preview) ─────────────────────────

    async def upload_source_document(
        self,
        db: AsyncSession,
        file: UploadFile,
    ) -> tuple[Document, list[DocumentPage]]:
        """
        Validate and store a PDF uploaded as a source for page insertion.
        Creates a TEMP Document record with page records and thumbnails.
        The caller uses the returned document.id as source_document_id.
        """
        logger.info("upload_source_document: filename=%s", file.filename)
        content = await read_and_validate_pdf(file)

        stored_name = generate_stored_name(file.filename or "source.pdf")
        dest = temp_document_path(stored_name, settings.STORAGE_ROOT)
        dest.parent.mkdir(parents=True, exist_ok=True)
        await asyncio.to_thread(dest.write_bytes, content)

        try:
            doc_fitz = PdfEngine.open_from_bytes(content)
        except (CorruptedPDFException, EncryptedPDFException) as exc:
            dest.unlink(missing_ok=True)
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=str(exc),
            ) from exc

        page_count = doc_fitz.page_count

        document = Document(
            original_name=file.filename or "source.pdf",
            stored_name=stored_name,
            mime_type=file.content_type or "application/pdf",
            file_size=len(content),
            page_count=page_count,
            checksum=calculate_checksum(content),
            status=DocumentStatus.TEMP,
        )
        document = await _doc_repo.create(db, document)

        # Initialize page records so the frontend can preview thumbnails.
        # Thumbnails are stored under the TEMP document's own ID prefix.
        dimensions = PdfEngine.get_page_dimensions(doc_fitz)
        pages: list[DocumentPage] = []
        for idx, (w, h) in enumerate(dimensions):
            rotation = PdfEngine.get_page_rotation(doc_fitz, idx)
            pages.append(DocumentPage(
                document_id=document.id,
                original_page_index=idx,
                page_number=idx + 1,
                page_width=w,
                page_height=h,
                rotation=rotation,
                page_source=PageSource.ORIGINAL,
            ))

        persisted = await _page_repo.bulk_create(db, pages)

        for p in persisted:
            try:
                thumb = await ThumbnailEngine.generate(
                    doc=doc_fitz,
                    page_index=p.original_page_index,
                    storage_root=settings.STORAGE_ROOT,
                    document_id=document.id,
                    page_uuid=p.id,
                )
                await _page_repo.update_thumbnail_path(db, p.id, str(thumb))
            except ThumbnailGenerationFailureException as exc:
                logger.warning("Source thumbnail failed: %s", exc)

        doc_fitz.close()
        logger.info(
            "upload_source_document: stored temp doc_id=%s  pages=%d", document.id, page_count
        )
        return document, await _page_repo.get_active_pages(db, document.id)

    # ── Insert pages from source document ─────────────────────────────────────

    async def insert_from_source(
        self,
        db: AsyncSession,
        document_id: UUID,
        source_document_id: UUID,
        source_page_numbers: list[int],
        position: Literal["before", "after"],
        target_page_number: int,
    ) -> list[DocumentPage]:
        """
        Insert selected pages from a TEMP source document into the target document.
        Creates DocumentPage records with source=IMPORTED.
        Generates thumbnails by rendering from the source PDF.
        """
        logger.info(
            "insert_from_source: document_id=%s  source=%s  pages=%s  position=%s  target=%d",
            document_id, source_document_id, source_page_numbers, position, target_page_number,
        )
        document = await self._require_document(db, document_id)
        source_doc = await _doc_repo.get_by_id(db, source_document_id)
        if source_doc is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Source document not found.",
            )

        active_pages = await _page_repo.get_active_pages(db, document_id)
        if not any(p.page_number == target_page_number for p in active_pages):
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Target page {target_page_number} not found.",
            )

        source_active = await _page_repo.get_active_pages(db, source_document_id)
        source_by_number = {p.page_number: p for p in source_active}

        selected: list[DocumentPage] = []
        for pn in source_page_numbers:
            if pn not in source_by_number:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail=f"Source page {pn} not found.",
                )
            selected.append(source_by_number[pn])

        insert_at = target_page_number + 1 if position == "after" else target_page_number
        n = len(selected)

        await _page_repo.shift_page_numbers(db, document_id, from_page=insert_at, delta=n)

        # relative path stored in DocumentPage so save_document can open it
        rel_source_path = f"temp/{source_doc.stored_name}"

        new_pages: list[DocumentPage] = []
        for i, src_page in enumerate(selected):
            new_pages.append(DocumentPage(
                document_id=document_id,
                original_page_index=None,
                page_number=insert_at + i,
                page_width=src_page.page_width,
                page_height=src_page.page_height,
                rotation=src_page.rotation,
                page_source=PageSource.IMPORTED,
                source_doc_stored_name=rel_source_path,
                source_page_index=src_page.original_page_index,
            ))

        new_pages = await _page_repo.insert_page_records(db, new_pages)

        # Render thumbnails from the source PDF
        source_pdf_path = temp_document_path(source_doc.stored_name, settings.STORAGE_ROOT)
        try:
            source_fitz = await asyncio.to_thread(PdfEngine.open_from_path, source_pdf_path)
            for p, src_page in zip(new_pages, selected):
                try:
                    thumb = await ThumbnailEngine.generate(
                        doc=source_fitz,
                        page_index=src_page.original_page_index,
                        storage_root=settings.STORAGE_ROOT,
                        document_id=document_id,
                        page_uuid=p.id,
                    )
                    await _page_repo.update_thumbnail_path(db, p.id, str(thumb))
                except ThumbnailGenerationFailureException as exc:
                    logger.warning("Imported page thumbnail failed: %s", exc)
            source_fitz.close()
        except StorageFailureException as exc:
            logger.warning("Could not open source PDF for thumbnails: %s", exc)

        await _doc_repo.update_page_count(db, document_id, len(active_pages) + n)

        logger.info("insert_from_source: inserted %d pages at position %d", n, insert_at)
        return await _page_repo.get_active_pages(db, document_id)

    # ── Duplicate page ─────────────────────────────────────────────────────────

    async def duplicate_page(
        self,
        db: AsyncSession,
        document_id: UUID,
        page_number: int,
    ) -> list[DocumentPage]:
        """
        Duplicate page_number and insert the copy immediately after it.
        The copy's source type is resolved transitively so save_document
        can always open the origin PDF.
        """
        logger.info("duplicate_page: document_id=%s  page=%d", document_id, page_number)
        document = await self._require_document(db, document_id)
        active_pages = await _page_repo.get_active_pages(db, document_id)

        source_page = next((p for p in active_pages if p.page_number == page_number), None)
        if source_page is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Page {page_number} not found.",
            )

        insert_at = page_number + 1
        await _page_repo.shift_page_numbers(db, document_id, from_page=insert_at, delta=1)

        # Resolve where the thumbnail/content will come from
        if source_page.page_source == PageSource.BLANK:
            new_page = DocumentPage(
                document_id=document_id,
                original_page_index=None,
                page_number=insert_at,
                page_width=source_page.page_width,
                page_height=source_page.page_height,
                rotation=0,
                page_source=PageSource.BLANK,
            )
            new_page = await _page_repo.insert_page_record(db, new_page)
            blank_doc = PageEngine.create_blank_page(source_page.page_width, source_page.page_height)
            try:
                thumb = await ThumbnailEngine.generate(
                    doc=blank_doc, page_index=0,
                    storage_root=settings.STORAGE_ROOT,
                    document_id=document_id, page_uuid=new_page.id,
                )
                await _page_repo.update_thumbnail_path(db, new_page.id, str(thumb))
            except ThumbnailGenerationFailureException:
                pass
            finally:
                blank_doc.close()
            await _doc_repo.update_page_count(db, document_id, len(active_pages) + 1)
            return await _page_repo.get_active_pages(db, document_id)

        # Resolve source reference (ORIGINAL, IMPORTED, or DUPLICATE all have a source PDF)
        if source_page.page_source == PageSource.ORIGINAL:
            rel_source = f"documents/{document.stored_name}"
            src_index = source_page.original_page_index
        else:
            rel_source = source_page.source_doc_stored_name
            src_index = source_page.source_page_index

        new_page = DocumentPage(
            document_id=document_id,
            original_page_index=None,
            page_number=insert_at,
            page_width=source_page.page_width,
            page_height=source_page.page_height,
            rotation=source_page.rotation,
            page_source=PageSource.DUPLICATE,
            source_doc_stored_name=rel_source,
            source_page_index=src_index,
        )
        new_page = await _page_repo.insert_page_record(db, new_page)

        # Generate thumbnail from source
        source_abs = source_path_from_relative(rel_source, settings.STORAGE_ROOT)
        try:
            src_fitz = await asyncio.to_thread(PdfEngine.open_from_path, source_abs)
            thumb = await ThumbnailEngine.generate(
                doc=src_fitz,
                page_index=src_index,
                storage_root=settings.STORAGE_ROOT,
                document_id=document_id,
                page_uuid=new_page.id,
            )
            src_fitz.close()
            await _page_repo.update_thumbnail_path(db, new_page.id, str(thumb))
        except (StorageFailureException, ThumbnailGenerationFailureException) as exc:
            logger.warning("Duplicate page thumbnail failed (non-fatal): %s", exc)

        await _doc_repo.update_page_count(db, document_id, len(active_pages) + 1)
        logger.info("duplicate_page: copy inserted at page_number=%d", insert_at)
        return await _page_repo.get_active_pages(db, document_id)

    # ── Rotate ─────────────────────────────────────────────────────────────────

    async def rotate_page(
        self,
        db: AsyncSession,
        document_id: UUID,
        page_number: int,
        degrees: int,
    ) -> DocumentPage:
        """
        Apply an additional clockwise rotation to a page.

        Updates the database record and regenerates the thumbnail.
        Does NOT write to the PDF file (that happens on /save).
        """
        logger.info(
            "rotate_page: document_id=%s  page=%d  degrees=%d°",
            document_id, page_number, degrees,
        )
        page = await self._require_page(db, document_id, page_number)

        new_rotation = (page.rotation + degrees) % 360

        # Regenerate thumbnail — source depends on page_source type
        document = await _doc_repo.get_by_id(db, document_id)
        thumb_path = await self._regenerate_thumbnail_for_page(
            page, document, new_rotation
        )

        await _page_repo.update_rotation(db, page.id, new_rotation)
        if thumb_path:
            await _page_repo.update_thumbnail_path(db, page.id, str(thumb_path))

        await db.refresh(page)
        return page

    # ── Delete ─────────────────────────────────────────────────────────────────

    async def delete_page(
        self, db: AsyncSession, document_id: UUID, page_number: int
    ) -> None:
        """
        Mark a page as deleted and renumber the remaining pages.
        """
        logger.info(
            "delete_page: document_id=%s  page=%d", document_id, page_number
        )

        active_pages = await _page_repo.get_active_pages(db, document_id)
        if len(active_pages) <= 1:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Cannot delete the only remaining page in a document.",
            )

        page = await self._require_page(db, document_id, page_number)

        if page.thumbnail_path:
            await asyncio.to_thread(
                ThumbnailEngine.delete_thumbnail, Path(page.thumbnail_path)
            )

        await _page_repo.soft_delete_page(db, page.id)

        remaining = [p for p in active_pages if p.id != page.id]
        ordered_ids = [p.id for p in remaining]
        await _page_repo.renumber_pages(db, document_id, ordered_ids)

        await _doc_repo.update_page_count(db, document_id, len(remaining))

    # ── Reorder ────────────────────────────────────────────────────────────────

    async def reorder_pages(
        self, db: AsyncSession, document_id: UUID, new_order: list[int]
    ) -> list[DocumentPage]:
        """Reorder the active pages of a document."""
        logger.info(
            "reorder_pages: document_id=%s  new_order=%s", document_id, new_order
        )
        active_pages = await _page_repo.get_active_pages(db, document_id)
        current_numbers = {p.page_number for p in active_pages}

        if set(new_order) != current_numbers:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=(
                    f"new_order must be a permutation of the current page numbers "
                    f"{sorted(current_numbers)}."
                ),
            )

        page_by_number = {p.page_number: p for p in active_pages}
        ordered_ids = [page_by_number[n].id for n in new_order]
        await _page_repo.renumber_pages(db, document_id, ordered_ids)

        return await _page_repo.get_active_pages(db, document_id)

    # ── Save ───────────────────────────────────────────────────────────────────

    async def save_document(
        self, db: AsyncSession, document_id: UUID
    ) -> Document:
        """
        Reconstruct the final PDF from the current logical page state.

        Handles mixed-source documents (ORIGINAL + BLANK + IMPORTED + DUPLICATE).
        After writing, rebuilds all DocumentPage records as ORIGINAL.
        """
        logger.info("save_document: document_id=%s", document_id)

        document = await _doc_repo.get_by_id(db, document_id)
        if document is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Document not found.",
            )

        active_pages = await _page_repo.get_active_pages(db, document_id)
        if not active_pages:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Document has no active pages.",
            )

        pdf_path = document_path(document.stored_name, settings.STORAGE_ROOT)

        has_mixed_sources = any(
            p.page_source != PageSource.ORIGINAL for p in active_pages
        )

        try:
            original_doc = await asyncio.to_thread(PdfEngine.open_from_path, pdf_path)
        except (StorageFailureException, CorruptedPDFException) as exc:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Could not open document for save: {exc}",
            ) from exc

        if has_mixed_sources:
            new_doc = await asyncio.to_thread(
                self._build_mixed_pdf, original_doc, active_pages, document
            )
        else:
            original_indices = [p.original_page_index for p in active_pages]
            rotations = [p.rotation for p in active_pages]
            new_doc = PageEngine.build_from_original(original_doc, original_indices, rotations)

        original_doc.close()

        new_bytes = await asyncio.to_thread(PdfEngine.to_bytes, new_doc)
        new_doc.close()

        try:
            await asyncio.to_thread(pdf_path.write_bytes, new_bytes)
        except OSError as exc:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Storage failure while saving PDF: {exc}",
            ) from exc

        new_checksum = calculate_checksum(new_bytes)
        document.file_size = len(new_bytes)
        document.page_count = len(active_pages)
        document.checksum = new_checksum
        await db.commit()
        await db.refresh(document)

        await _page_repo.delete_all_for_document(db, document_id)
        await self.initialize_pages(db, document, new_bytes)

        logger.info(
            "save_document: saved %d pages, size=%d bytes, document_id=%s",
            len(active_pages), len(new_bytes), document_id,
        )
        return document

    def _build_mixed_pdf(
        self,
        original_doc: fitz.Document,
        active_pages: list[DocumentPage],
        document: Document,
    ) -> fitz.Document:
        """
        Build the final PDF from pages of mixed sources.
        Runs synchronously in a thread pool (called via asyncio.to_thread).
        """
        result = fitz.open()
        _open_cache: dict[str, fitz.Document] = {}

        def _get_source(rel_path: str) -> fitz.Document:
            if rel_path not in _open_cache:
                abs_path = source_path_from_relative(rel_path, settings.STORAGE_ROOT)
                _open_cache[rel_path] = PdfEngine.open_from_path(abs_path)
            return _open_cache[rel_path]

        try:
            for page in active_pages:
                if page.page_source == PageSource.BLANK:
                    tmp = fitz.open()
                    tmp.new_page(width=page.page_width, height=page.page_height)
                    result.insert_pdf(tmp)
                    tmp.close()
                elif page.page_source == PageSource.ORIGINAL:
                    result.insert_pdf(
                        original_doc,
                        from_page=page.original_page_index,
                        to_page=page.original_page_index,
                    )
                else:  # IMPORTED or DUPLICATE
                    src = _get_source(page.source_doc_stored_name)
                    result.insert_pdf(
                        src,
                        from_page=page.source_page_index,
                        to_page=page.source_page_index,
                    )

                # Apply staged rotation to the last inserted page
                if page.rotation:
                    result[-1].set_rotation(page.rotation)

        finally:
            for src_doc in _open_cache.values():
                src_doc.close()

        return result

    # ── Private helpers ────────────────────────────────────────────────────────

    async def _require_document(self, db: AsyncSession, document_id: UUID) -> Document:
        doc = await _doc_repo.get_by_id(db, document_id)
        if doc is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Document not found.",
            )
        return doc

    async def _require_page(
        self, db: AsyncSession, document_id: UUID, page_number: int
    ) -> DocumentPage:
        await self._require_document(db, document_id)
        page = await _page_repo.get_by_page_number(db, document_id, page_number)
        if page is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Page {page_number} not found in document.",
            )
        return page

    async def _regenerate_thumbnail_for_page(
        self,
        page: DocumentPage,
        document: Document,
        apply_rotation: int,
    ) -> Path | None:
        """
        Re-render the thumbnail for any page source type.
        Returns the thumbnail path or None on failure.
        """
        try:
            if page.page_source == PageSource.BLANK:
                doc_fitz = PageEngine.create_blank_page(page.page_width, page.page_height)
            elif page.page_source == PageSource.ORIGINAL:
                pdf_path = document_path(document.stored_name, settings.STORAGE_ROOT)
                doc_fitz = await asyncio.to_thread(PdfEngine.open_from_path, pdf_path)
            else:
                src_abs = source_path_from_relative(
                    page.source_doc_stored_name, settings.STORAGE_ROOT
                )
                doc_fitz = await asyncio.to_thread(PdfEngine.open_from_path, src_abs)

            # Apply the new rotation to the fitz page before rendering
            if page.page_source == PageSource.ORIGINAL:
                page_idx = page.original_page_index
            elif page.page_source == PageSource.BLANK:
                page_idx = 0
            else:
                page_idx = page.source_page_index

            fitz_page = doc_fitz[page_idx]
            original_rot = fitz_page.rotation
            fitz_page.set_rotation((original_rot + apply_rotation) % 360)

            thumb = await ThumbnailEngine.generate(
                doc=doc_fitz,
                page_index=page_idx,
                storage_root=settings.STORAGE_ROOT,
                document_id=page.document_id,
                page_uuid=page.id,
            )
            fitz_page.set_rotation(original_rot)
            doc_fitz.close()
            return thumb

        except (StorageFailureException, ThumbnailGenerationFailureException) as exc:
            logger.warning("Could not regenerate thumbnail: %s", exc)
            return None
