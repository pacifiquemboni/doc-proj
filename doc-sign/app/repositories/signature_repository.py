"""
SignatureRepository — all database access for Sprint 4 signature tables.

Covers:
  - signatures           (reusable signature images)
  - document_signatures  (applied signatures on fields)
  - signed_documents     (generated signed PDFs)
"""

import logging
from uuid import UUID

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.signature import DocumentSignature, SignedDocument, Signature

logger = logging.getLogger(__name__)


class SignatureRepository:

    # ── Signature ─────────────────────────────────────────────────────────────

    async def create_signature(
        self, db: AsyncSession, signature: Signature
    ) -> Signature:
        db.add(signature)
        await db.flush()
        await db.refresh(signature)
        return signature

    async def get_signature_by_id(
        self, db: AsyncSession, signature_id: UUID
    ) -> Signature | None:
        result = await db.execute(
            select(Signature).where(Signature.id == signature_id)
        )
        return result.scalar_one_or_none()

    async def list_signatures(self, db: AsyncSession) -> list[Signature]:
        result = await db.execute(
            select(Signature).order_by(Signature.created_at.desc())
        )
        return list(result.scalars().all())

    async def delete_signature(self, db: AsyncSession, signature: Signature) -> None:
        await db.delete(signature)
        await db.flush()
        logger.debug("delete_signature: id=%s", signature.id)

    # ── DocumentSignature ─────────────────────────────────────────────────────

    async def create_document_signature(
        self, db: AsyncSession, ds: DocumentSignature
    ) -> DocumentSignature:
        db.add(ds)
        await db.flush()
        await db.refresh(ds)
        return ds

    async def get_document_signature_by_field(
        self, db: AsyncSession, field_id: UUID
    ) -> DocumentSignature | None:
        result = await db.execute(
            select(DocumentSignature).where(DocumentSignature.field_id == field_id)
        )
        return result.scalar_one_or_none()

    async def get_applied_for_document(
        self, db: AsyncSession, document_id: UUID
    ) -> list[DocumentSignature]:
        """
        Return all DocumentSignature records for a document with their
        Signature eagerly loaded (needed by SignatureEngine.stamp_all).
        Ordered by page_number ascending for deterministic PDF stamping.
        """
        result = await db.execute(
            select(DocumentSignature)
            .where(DocumentSignature.document_id == document_id)
            .options(selectinload(DocumentSignature.signature))  # type: ignore[attr-defined]
            .order_by(DocumentSignature.page_number)
        )
        return list(result.scalars().all())

    async def delete_document_signature(
        self, db: AsyncSession, ds: DocumentSignature
    ) -> None:
        await db.delete(ds)
        await db.flush()

    # ── SignedDocument ────────────────────────────────────────────────────────

    async def create_signed_document(
        self, db: AsyncSession, sd: SignedDocument
    ) -> SignedDocument:
        db.add(sd)
        await db.flush()
        await db.refresh(sd)
        return sd

    async def get_signed_document_by_id(
        self, db: AsyncSession, signed_doc_id: UUID
    ) -> SignedDocument | None:
        result = await db.execute(
            select(SignedDocument).where(SignedDocument.id == signed_doc_id)
        )
        return result.scalar_one_or_none()

    async def list_signed_documents_for_original(
        self, db: AsyncSession, original_document_id: UUID
    ) -> list[SignedDocument]:
        result = await db.execute(
            select(SignedDocument)
            .where(SignedDocument.original_document_id == original_document_id)
            .order_by(SignedDocument.signed_at.desc())
        )
        return list(result.scalars().all())
