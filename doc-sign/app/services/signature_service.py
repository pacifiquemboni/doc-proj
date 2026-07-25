"""
SignatureService — all business logic for the Sprint 4 Electronic Signature Engine.

Interaction map:
    API route
        → SignatureService           (this file)
            → SignatureRepository    (SQL reads / writes)
            → FieldRepository        (field validation)
            → DocumentRepository     (document existence / path)
            → SignatureEngine        (PDF stamping)
            → image_utils            (image processing)
            → PdfEngine              (open / serialise PDF)
            → file system            (via asyncio.to_thread)

No SQL, no PDF bytes, and no image bytes belong in API routes.
"""

import asyncio
import logging
import uuid
from pathlib import Path

from fastapi import HTTPException, UploadFile, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.constants import (
    ALLOWED_IMAGE_MIME_TYPES,
    MAX_SIGNATURE_IMAGE_BYTES,
    SIG_DRAWN_DIR,
    SIG_TYPED_DIR,
    SIG_UPLOADED_DIR,
)
from app.core.exceptions import (
    FieldAlreadySignedException,
    InvalidImageException,
    SignatureStampingException,
    StorageFailureException,
)
from app.engines.pdf.pdf_engine import PdfEngine
from app.engines.pdf.signature_engine import SignatureEngine
from app.models.signature import DocumentSignature, SignedDocument, Signature, SignatureType
from app.repositories.document_repository import DocumentRepository
from app.repositories.field_repository import FieldRepository
from app.repositories.signature_repository import SignatureRepository
from app.schemas.signatures import ApplySignatureRequest, TypeSignatureRequest
from app.utils.file_utils import calculate_checksum, document_path
from app.utils.image_utils import (
    normalise_to_rgba_png,
    render_typed_signature,
    secure_filename,
    validate_image_bytes,
)

logger = logging.getLogger(__name__)

_sig_repo = SignatureRepository()
_field_repo = FieldRepository()
_doc_repo = DocumentRepository()

_MAX_IMAGE_BYTES = MAX_SIGNATURE_IMAGE_BYTES
_ALLOWED_MIME = ALLOWED_IMAGE_MIME_TYPES


class SignatureService:

    # ── Create signatures ─────────────────────────────────────────────────────

    async def create_drawn_signature(
        self, db: AsyncSession, file: UploadFile
    ) -> Signature:
        """
        Accept a PNG drawn signature, normalise it, and store it.
        """
        raw = await self._read_image_upload(file)
        png_bytes, w, h = await asyncio.to_thread(
            normalise_to_rgba_png, raw, False
        )
        rel_path = secure_filename(SIG_DRAWN_DIR)
        await self._write_image(png_bytes, rel_path)

        sig = Signature(
            signature_type=SignatureType.DRAWN.value,
            image_path=rel_path,
            width=w,
            height=h,
        )
        created = await _sig_repo.create_signature(db, sig)
        await db.commit()
        await db.refresh(created)

        logger.info("Drawn signature created: id=%s  size=%dx%d", created.id, w, h)
        return created

    async def create_uploaded_signature(
        self, db: AsyncSession, file: UploadFile
    ) -> Signature:
        """
        Accept a PNG or JPEG upload, remove white background when possible,
        normalise to transparent RGBA PNG, and store.
        """
        raw = await self._read_image_upload(file)
        png_bytes, w, h = await asyncio.to_thread(
            normalise_to_rgba_png, raw, True   # remove_background=True
        )
        rel_path = secure_filename(SIG_UPLOADED_DIR)
        await self._write_image(png_bytes, rel_path)

        sig = Signature(
            signature_type=SignatureType.UPLOADED.value,
            image_path=rel_path,
            width=w,
            height=h,
        )
        created = await _sig_repo.create_signature(db, sig)
        await db.commit()
        await db.refresh(created)

        logger.info("Uploaded signature created: id=%s  size=%dx%d", created.id, w, h)
        return created

    async def create_typed_signature(
        self, db: AsyncSession, req: TypeSignatureRequest
    ) -> Signature:
        """
        Render `req.text` in `req.font` as a transparent PNG and store it.
        """
        try:
            png_bytes = await asyncio.to_thread(
                render_typed_signature, req.text, req.font
            )
        except InvalidImageException as exc:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=str(exc),
            ) from exc

        from PIL import Image
        import io
        img = Image.open(io.BytesIO(png_bytes))
        w, h = img.size

        rel_path = secure_filename(SIG_TYPED_DIR)
        await self._write_image(png_bytes, rel_path)

        sig = Signature(
            signature_type=SignatureType.TYPED.value,
            image_path=rel_path,
            font_name=req.font,
            signature_text=req.text,
            width=w,
            height=h,
        )
        created = await _sig_repo.create_signature(db, sig)
        await db.commit()
        await db.refresh(created)

        logger.info(
            "Typed signature created: id=%s  text='%s'  font='%s'",
            created.id, req.text, req.font,
        )
        return created

    # ── Read signatures ───────────────────────────────────────────────────────

    async def list_signatures(self, db: AsyncSession) -> list[Signature]:
        return await _sig_repo.list_signatures(db)

    async def get_signature_image(
        self, db: AsyncSession, signature_id: uuid.UUID
    ) -> tuple[bytes, str]:
        """
        Return the raw PNG bytes and content-type for a signature image.
        Uses the DB record to resolve the path — never exposes storage paths to clients.
        """
        sig = await self._require_signature(db, signature_id)
        abs_path = settings.STORAGE_ROOT / sig.image_path
        if not abs_path.exists():
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Signature image file not found on disk.",
            )
        try:
            data = await asyncio.to_thread(abs_path.read_bytes)
        except OSError as exc:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Could not read signature image: {exc}",
            ) from exc
        return data, "image/png"

    async def delete_signature(
        self, db: AsyncSession, signature_id: uuid.UUID
    ) -> None:
        sig = await self._require_signature(db, signature_id)

        # Remove image file (non-fatal if missing)
        abs_path = settings.STORAGE_ROOT / sig.image_path
        await asyncio.to_thread(self._unlink_safe, abs_path)

        await _sig_repo.delete_signature(db, sig)
        await db.commit()
        logger.info("Signature deleted: id=%s", signature_id)

    # ── Apply signature to field ──────────────────────────────────────────────

    async def apply_signature(
        self,
        db: AsyncSession,
        document_id: uuid.UUID,
        field_id: uuid.UUID,
        req: ApplySignatureRequest,
    ) -> DocumentSignature:
        """
        Apply a Signature to a SignatureField.

        Validates:
          - document exists
          - field belongs to document
          - signature exists
          - field is not already signed
          - field type accepts image signatures (SIGNATURE or INITIAL)
        """
        await self._require_document(db, document_id)
        field = await self._require_field(db, field_id, document_id)
        sig = await self._require_signature(db, req.signature_id)

        from app.models.signature_field import FieldType
        if field.field_type not in (FieldType.SIGNATURE.value, FieldType.INITIAL.value):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=(
                    f"Field type '{field.field_type}' does not accept image signatures. "
                    "Only SIGNATURE and INITIAL fields can be signed with a Signature record."
                ),
            )

        existing = await _sig_repo.get_document_signature_by_field(db, field_id)
        if existing is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="This field has already been signed. Remove the existing signature first.",
            )

        ds = DocumentSignature(
            document_id=document_id,
            field_id=field_id,
            signature_id=sig.id,
            page_number=field.page_number,
            x=field.x,
            y=field.y,
            width=field.width,
            height=field.height,
        )
        created = await _sig_repo.create_document_signature(db, ds)
        await db.commit()
        await db.refresh(created)

        logger.info(
            "Signature applied: doc=%s  field=%s  sig=%s  page=%d",
            document_id, field_id, sig.id, field.page_number,
        )
        return created

    # ── Generate signed PDF ───────────────────────────────────────────────────

    async def generate_signed_document(
        self, db: AsyncSession, document_id: uuid.UUID
    ) -> SignedDocument:
        """
        Stamp all applied signatures onto a copy of the original PDF and persist
        the result to storage/signed/.

        The original PDF is NEVER modified. Each call creates a new SignedDocument.

        Flow:
          1. Verify document exists.
          2. Load all DocumentSignature records (with Signature eagerly loaded).
          3. Open original PDF (read-only).
          4. Deep-copy + stamp in a thread pool (CPU-bound, no async DB calls inside).
          5. Serialise the stamped PDF to bytes.
          6. Write bytes to disk.
          7. Persist a SignedDocument record.
        """
        document = await self._require_document(db, document_id)
        applied = await _sig_repo.get_applied_for_document(db, document_id)

        if not applied:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="No signatures have been applied to this document yet.",
            )

        pdf_path = document_path(document.stored_name, settings.STORAGE_ROOT)

        try:
            original_doc = await asyncio.to_thread(PdfEngine.open_from_path, pdf_path)
        except StorageFailureException as exc:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Could not open original PDF: {exc}",
            ) from exc

        try:
            signed_fitz_doc = await asyncio.to_thread(
                SignatureEngine.stamp_all,
                original_doc,
                applied,
                settings.STORAGE_ROOT,
            )
        except SignatureStampingException as exc:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Signature stamping failed: {exc}",
            ) from exc
        finally:
            original_doc.close()

        signed_bytes = await asyncio.to_thread(PdfEngine.to_bytes, signed_fitz_doc)
        signed_fitz_doc.close()

        # Write to storage/signed/<uuid>.pdf
        signed_stored_name = f"{uuid.uuid4()}.pdf"
        rel_path = f"signed/{signed_stored_name}"
        abs_path = settings.STORAGE_ROOT / rel_path
        abs_path.parent.mkdir(parents=True, exist_ok=True)
        try:
            await asyncio.to_thread(abs_path.write_bytes, signed_bytes)
        except OSError as exc:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Could not write signed PDF to disk: {exc}",
            ) from exc

        checksum = calculate_checksum(signed_bytes)
        sd = SignedDocument(
            original_document_id=document_id,
            signed_document_path=rel_path,
            checksum=checksum,
            file_size=len(signed_bytes),
        )
        created = await _sig_repo.create_signed_document(db, sd)
        await db.commit()
        await db.refresh(created)

        logger.info(
            "Signed document generated: id=%s  doc=%s  size=%d bytes  sigs=%d",
            created.id, document_id, len(signed_bytes), len(applied),
        )
        return created

    # ── Download signed document ──────────────────────────────────────────────

    async def get_signed_document_bytes(
        self, db: AsyncSession, signed_doc_id: uuid.UUID
    ) -> tuple[bytes, str]:
        """
        Return (pdf_bytes, suggested_filename) for a signed document download.
        """
        sd = await _sig_repo.get_signed_document_by_id(db, signed_doc_id)
        if sd is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Signed document not found.",
            )

        abs_path = settings.STORAGE_ROOT / sd.signed_document_path
        if not abs_path.exists():
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Signed PDF file not found on disk.",
            )

        try:
            data = await asyncio.to_thread(abs_path.read_bytes)
        except OSError as exc:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Could not read signed PDF: {exc}",
            ) from exc

        filename = f"signed_{sd.original_document_id}_{sd.id}.pdf"
        logger.info("Signed document downloaded: id=%s", signed_doc_id)
        return data, filename

    # ── Private helpers ───────────────────────────────────────────────────────

    async def _read_image_upload(self, file: UploadFile) -> bytes:
        """Read and basic-validate an uploaded image file."""
        if file.content_type not in _ALLOWED_MIME:
            raise HTTPException(
                status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
                detail=f"Unsupported image type '{file.content_type}'. "
                       f"Accepted: {sorted(_ALLOWED_MIME)}",
            )
        raw = await file.read()
        try:
            await asyncio.to_thread(validate_image_bytes, raw, _MAX_IMAGE_BYTES)
        except InvalidImageException as exc:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=str(exc),
            ) from exc
        return raw

    async def _write_image(self, png_bytes: bytes, rel_path: str) -> None:
        """Write PNG bytes to STORAGE_ROOT / rel_path, creating parent dirs."""
        abs_path = settings.STORAGE_ROOT / rel_path
        abs_path.parent.mkdir(parents=True, exist_ok=True)
        try:
            await asyncio.to_thread(abs_path.write_bytes, png_bytes)
        except OSError as exc:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Could not write signature image: {exc}",
            ) from exc

    async def _require_document(self, db: AsyncSession, document_id: uuid.UUID):
        doc = await _doc_repo.get_by_id(db, document_id)
        if doc is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Document not found.",
            )
        return doc

    async def _require_field(
        self, db: AsyncSession, field_id: uuid.UUID, document_id: uuid.UUID
    ):
        from app.models.signature_field import SignatureField
        from sqlalchemy import select

        result = await db.execute(
            select(SignatureField).where(
                SignatureField.id == field_id,
                SignatureField.document_id == document_id,
            )
        )
        field = result.scalar_one_or_none()
        if field is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Field not found in this document.",
            )
        if field.locked:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="Cannot sign a locked field.",
            )
        return field

    async def _require_signature(
        self, db: AsyncSession, signature_id: uuid.UUID
    ) -> Signature:
        sig = await _sig_repo.get_signature_by_id(db, signature_id)
        if sig is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Signature not found.",
            )
        return sig

    @staticmethod
    def _unlink_safe(path: Path) -> None:
        try:
            if path.exists():
                path.unlink()
        except OSError as exc:
            logger.warning("Could not delete signature image %s: %s", path, exc)
