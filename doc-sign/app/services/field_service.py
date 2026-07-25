"""
FieldService — all business logic for the Signature Field Designer.

Interaction map:
    API route
        → FieldService          (this file)
            → FieldRepository   (SQL reads / writes)
            → PageRepository    (page dimension lookups for coordinate validation)
            → DocumentRepository (document existence checks)

No SQL, no PDF manipulation, and no coordinate conversion belongs here.
The frontend always sends PDF-space coordinates.
"""

import logging
import uuid

from fastapi import HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.document import Document
from app.models.document_page import DocumentPage
from app.models.signature_field import FieldType, SignatureField
from app.repositories.document_repository import DocumentRepository
from app.repositories.field_repository import FieldRepository
from app.repositories.page_repository import PageRepository
from app.schemas.fields import (
    CreateFieldRequest,
    MoveFieldRequest,
    PageFieldGroup,
    ResizeFieldRequest,
    UpdateFieldRequest,
)

logger = logging.getLogger(__name__)

_field_repo = FieldRepository()
_doc_repo = DocumentRepository()
_page_repo = PageRepository()


class FieldService:
    """Business logic for creating, modifying, and deleting signature fields."""

    # ── Create ────────────────────────────────────────────────────────────────

    async def create_field(
        self,
        db: AsyncSession,
        document_id: uuid.UUID,
        req: CreateFieldRequest,
    ) -> SignatureField:
        await self._require_document(db, document_id)
        page = await self._require_page(db, document_id, req.page_number)

        self._validate_bounds(
            x=req.x, y=req.y,
            width=req.width, height=req.height,
            page_width=page.page_width,
            page_height=page.page_height,
        )

        field = SignatureField(
            document_id=document_id,
            page_number=req.page_number,
            field_type=req.field_type.value,
            recipient_id=req.recipient_id,
            x=req.x,
            y=req.y,
            width=req.width,
            height=req.height,
            rotation=req.rotation,
            label=req.label,
            placeholder=req.placeholder,
            required=req.required,
            locked=req.locked,
            visible=req.visible,
            z_index=req.z_index,
        )
        created = await _field_repo.create(db, field)
        await db.commit()
        await db.refresh(created)

        logger.info(
            "Field created: id=%s  type=%s  document=%s  page=%d  "
            "x=%.2f  y=%.2f  w=%.2f  h=%.2f",
            created.id, created.field_type, document_id, req.page_number,
            req.x, req.y, req.width, req.height,
        )
        return created

    # ── List (grouped by page) ────────────────────────────────────────────────

    async def list_fields(
        self, db: AsyncSession, document_id: uuid.UUID
    ) -> list[PageFieldGroup]:
        await self._require_document(db, document_id)
        fields = await _field_repo.get_by_document(db, document_id)

        page_map: dict[int, list[SignatureField]] = {}
        for f in fields:
            page_map.setdefault(f.page_number, []).append(f)

        return [
            PageFieldGroup(page_number=pn, fields=page_map[pn])
            for pn in sorted(page_map)
        ]

    # ── Get single ────────────────────────────────────────────────────────────

    async def get_field(
        self, db: AsyncSession, field_id: uuid.UUID
    ) -> SignatureField:
        return await self._require_field(db, field_id)

    # ── Update (partial) ──────────────────────────────────────────────────────

    async def update_field(
        self,
        db: AsyncSession,
        field_id: uuid.UUID,
        req: UpdateFieldRequest,
    ) -> SignatureField:
        field = await self._require_field(db, field_id)

        # If any geometry changed, re-validate against page boundaries
        if any(v is not None for v in [req.x, req.y, req.width, req.height]):
            page = await self._require_page(db, field.document_id, field.page_number)
            self._validate_bounds(
                x=req.x if req.x is not None else field.x,
                y=req.y if req.y is not None else field.y,
                width=req.width if req.width is not None else field.width,
                height=req.height if req.height is not None else field.height,
                page_width=page.page_width,
                page_height=page.page_height,
            )

        if req.x is not None:           field.x = req.x
        if req.y is not None:           field.y = req.y
        if req.width is not None:       field.width = req.width
        if req.height is not None:      field.height = req.height
        if req.rotation is not None:    field.rotation = req.rotation
        if req.label is not None:       field.label = req.label
        if req.placeholder is not None: field.placeholder = req.placeholder
        if req.required is not None:    field.required = req.required
        if req.locked is not None:      field.locked = req.locked
        if req.visible is not None:     field.visible = req.visible
        if req.z_index is not None:     field.z_index = req.z_index
        if req.recipient_id is not None: field.recipient_id = req.recipient_id

        updated = await _field_repo.update(db, field)
        await db.commit()
        await db.refresh(updated)

        logger.info("Field updated: id=%s", field_id)
        return updated

    # ── Move ──────────────────────────────────────────────────────────────────

    async def move_field(
        self,
        db: AsyncSession,
        field_id: uuid.UUID,
        req: MoveFieldRequest,
    ) -> SignatureField:
        field = await self._require_field(db, field_id)
        self._reject_if_locked(field, "move")

        page = await self._require_page(db, field.document_id, field.page_number)
        self._validate_bounds(
            x=req.x, y=req.y,
            width=field.width, height=field.height,
            page_width=page.page_width,
            page_height=page.page_height,
        )

        field.x = req.x
        field.y = req.y
        updated = await _field_repo.update(db, field)
        await db.commit()
        await db.refresh(updated)

        logger.info("Field moved: id=%s  x=%.2f  y=%.2f", field_id, req.x, req.y)
        return updated

    # ── Resize ────────────────────────────────────────────────────────────────

    async def resize_field(
        self,
        db: AsyncSession,
        field_id: uuid.UUID,
        req: ResizeFieldRequest,
    ) -> SignatureField:
        field = await self._require_field(db, field_id)
        self._reject_if_locked(field, "resize")

        page = await self._require_page(db, field.document_id, field.page_number)
        self._validate_bounds(
            x=field.x, y=field.y,
            width=req.width, height=req.height,
            page_width=page.page_width,
            page_height=page.page_height,
        )

        field.width = req.width
        field.height = req.height
        updated = await _field_repo.update(db, field)
        await db.commit()
        await db.refresh(updated)

        logger.info(
            "Field resized: id=%s  w=%.2f  h=%.2f", field_id, req.width, req.height
        )
        return updated

    # ── Duplicate ─────────────────────────────────────────────────────────────

    async def duplicate_field(
        self, db: AsyncSession, field_id: uuid.UUID
    ) -> SignatureField:
        source = await self._require_field(db, field_id)
        page = await self._require_page(db, source.document_id, source.page_number)

        # Offset the copy by 10pt so it's visually distinct; clamp to page boundary
        offset = 10.0
        new_x = source.x + offset
        new_y = source.y + offset

        if new_x + source.width > page.page_width:
            new_x = max(0.0, source.x - offset)
        if new_y + source.height > page.page_height:
            new_y = max(0.0, source.y - offset)

        copy = SignatureField(
            document_id=source.document_id,
            page_number=source.page_number,
            field_type=source.field_type,
            recipient_id=source.recipient_id,
            x=new_x,
            y=new_y,
            width=source.width,
            height=source.height,
            rotation=source.rotation,
            label=source.label,
            placeholder=source.placeholder,
            required=source.required,
            locked=False,  # copies start unlocked so they can be positioned immediately
            visible=source.visible,
            z_index=source.z_index + 1,
        )
        created = await _field_repo.create(db, copy)
        await db.commit()
        await db.refresh(created)

        logger.info("Field duplicated: source=%s  copy=%s", field_id, created.id)
        return created

    # ── Delete ────────────────────────────────────────────────────────────────

    async def delete_field(
        self, db: AsyncSession, field_id: uuid.UUID
    ) -> None:
        field = await self._require_field(db, field_id)
        self._reject_if_locked(field, "delete")

        await _field_repo.delete(db, field)
        await db.commit()

        logger.info("Field deleted: id=%s", field_id)

    # ── Lock / Unlock ─────────────────────────────────────────────────────────

    async def lock_field(
        self, db: AsyncSession, field_id: uuid.UUID
    ) -> SignatureField:
        field = await self._require_field(db, field_id)
        field.locked = True
        updated = await _field_repo.update(db, field)
        await db.commit()
        await db.refresh(updated)

        logger.info("Field locked: id=%s", field_id)
        return updated

    async def unlock_field(
        self, db: AsyncSession, field_id: uuid.UUID
    ) -> SignatureField:
        field = await self._require_field(db, field_id)
        field.locked = False
        updated = await _field_repo.update(db, field)
        await db.commit()
        await db.refresh(updated)

        logger.info("Field unlocked: id=%s", field_id)
        return updated

    # ── Private helpers ───────────────────────────────────────────────────────

    async def _require_document(
        self, db: AsyncSession, document_id: uuid.UUID
    ) -> Document:
        doc = await _doc_repo.get_by_id(db, document_id)
        if doc is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Document not found.",
            )
        return doc

    async def _require_page(
        self, db: AsyncSession, document_id: uuid.UUID, page_number: int
    ) -> DocumentPage:
        page = await _page_repo.get_by_page_number(db, document_id, page_number)
        if page is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Page {page_number} not found in document.",
            )
        return page

    async def _require_field(
        self, db: AsyncSession, field_id: uuid.UUID
    ) -> SignatureField:
        field = await _field_repo.get_by_id(db, field_id)
        if field is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Field not found.",
            )
        return field

    @staticmethod
    def _reject_if_locked(field: SignatureField, action: str) -> None:
        if field.locked:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=f"Cannot {action} a locked field. Unlock it first.",
            )

    @staticmethod
    def _validate_bounds(
        *,
        x: float,
        y: float,
        width: float,
        height: float,
        page_width: float,
        page_height: float,
    ) -> None:
        """
        Enforce that the field sits entirely within the page.

        PDF coordinate origin is bottom-left. x increases right, y increases up.
        x + width  must not exceed page_width.
        y + height must not exceed page_height.
        """
        errors: list[str] = []

        if x < 0:
            errors.append(f"x ({x:.4g}) must be >= 0.")
        if y < 0:
            errors.append(f"y ({y:.4g}) must be >= 0.")
        if width <= 0:
            errors.append(f"width ({width:.4g}) must be > 0.")
        if height <= 0:
            errors.append(f"height ({height:.4g}) must be > 0.")
        if x + width > page_width:
            errors.append(
                f"Field exceeds page right edge "
                f"(x={x:.4g} + width={width:.4g} = {x + width:.4g}, "
                f"page_width={page_width:.4g})."
            )
        if y + height > page_height:
            errors.append(
                f"Field exceeds page top edge "
                f"(y={y:.4g} + height={height:.4g} = {y + height:.4g}, "
                f"page_height={page_height:.4g})."
            )

        if errors:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=errors if len(errors) > 1 else errors[0],
            )
