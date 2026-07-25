"""
Fields API — Signature Field Designer endpoints.

Route layout:
  Document-scoped  POST   /documents/{document_id}/fields
                   GET    /documents/{document_id}/fields
  Field-scoped     GET    /fields/{field_id}
                   PATCH  /fields/{field_id}
                   PATCH  /fields/{field_id}/move
                   PATCH  /fields/{field_id}/resize
                   POST   /fields/{field_id}/duplicate
                   DELETE /fields/{field_id}
                   PATCH  /fields/{field_id}/lock
                   PATCH  /fields/{field_id}/unlock

Every route delegates immediately to FieldService.
No business logic, no SQL, and no coordinate math lives here.
"""

from uuid import UUID

from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.db import get_db
from app.schemas.fields import (
    APIResponse,
    CreateFieldRequest,
    FieldResponse,
    MoveFieldRequest,
    PageFieldGroup,
    ResizeFieldRequest,
    UpdateFieldRequest,
)
from app.services.field_service import FieldService

router = APIRouter()
_service = FieldService()


# ── Document-scoped ────────────────────────────────────────────────────────────

@router.post(
    "/documents/{document_id}/fields",
    response_model=APIResponse[FieldResponse],
    status_code=status.HTTP_201_CREATED,
    summary="Create a signature field",
    tags=["Fields"],
)
async def create_field(
    document_id: UUID,
    body: CreateFieldRequest,
    db: AsyncSession = Depends(get_db),
) -> APIResponse[FieldResponse]:
    field = await _service.create_field(db, document_id, body)
    return APIResponse(
        success=True,
        message="Field created successfully.",
        data=FieldResponse.model_validate(field),
    )


@router.get(
    "/documents/{document_id}/fields",
    response_model=APIResponse[list[PageFieldGroup]],
    summary="List fields grouped by page",
    tags=["Fields"],
)
async def list_fields(
    document_id: UUID,
    db: AsyncSession = Depends(get_db),
) -> APIResponse[list[PageFieldGroup]]:
    groups = await _service.list_fields(db, document_id)
    return APIResponse(
        success=True,
        message="Fields retrieved successfully.",
        data=groups,
    )


# ── Field-scoped ───────────────────────────────────────────────────────────────

@router.get(
    "/fields/{field_id}",
    response_model=APIResponse[FieldResponse],
    summary="Get a single field",
    tags=["Fields"],
)
async def get_field(
    field_id: UUID,
    db: AsyncSession = Depends(get_db),
) -> APIResponse[FieldResponse]:
    field = await _service.get_field(db, field_id)
    return APIResponse(
        success=True,
        message="Field retrieved successfully.",
        data=FieldResponse.model_validate(field),
    )


@router.patch(
    "/fields/{field_id}",
    response_model=APIResponse[FieldResponse],
    summary="Update field metadata or geometry",
    tags=["Fields"],
)
async def update_field(
    field_id: UUID,
    body: UpdateFieldRequest,
    db: AsyncSession = Depends(get_db),
) -> APIResponse[FieldResponse]:
    field = await _service.update_field(db, field_id, body)
    return APIResponse(
        success=True,
        message="Field updated successfully.",
        data=FieldResponse.model_validate(field),
    )


@router.patch(
    "/fields/{field_id}/move",
    response_model=APIResponse[FieldResponse],
    summary="Move a field to a new position",
    tags=["Fields"],
)
async def move_field(
    field_id: UUID,
    body: MoveFieldRequest,
    db: AsyncSession = Depends(get_db),
) -> APIResponse[FieldResponse]:
    field = await _service.move_field(db, field_id, body)
    return APIResponse(
        success=True,
        message="Field moved successfully.",
        data=FieldResponse.model_validate(field),
    )


@router.patch(
    "/fields/{field_id}/resize",
    response_model=APIResponse[FieldResponse],
    summary="Resize a field",
    tags=["Fields"],
)
async def resize_field(
    field_id: UUID,
    body: ResizeFieldRequest,
    db: AsyncSession = Depends(get_db),
) -> APIResponse[FieldResponse]:
    field = await _service.resize_field(db, field_id, body)
    return APIResponse(
        success=True,
        message="Field resized successfully.",
        data=FieldResponse.model_validate(field),
    )


@router.post(
    "/fields/{field_id}/duplicate",
    response_model=APIResponse[FieldResponse],
    status_code=status.HTTP_201_CREATED,
    summary="Duplicate a field",
    tags=["Fields"],
)
async def duplicate_field(
    field_id: UUID,
    db: AsyncSession = Depends(get_db),
) -> APIResponse[FieldResponse]:
    field = await _service.duplicate_field(db, field_id)
    return APIResponse(
        success=True,
        message="Field duplicated successfully.",
        data=FieldResponse.model_validate(field),
    )


@router.delete(
    "/fields/{field_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a field",
    tags=["Fields"],
)
async def delete_field(
    field_id: UUID,
    db: AsyncSession = Depends(get_db),
) -> None:
    await _service.delete_field(db, field_id)


@router.patch(
    "/fields/{field_id}/lock",
    response_model=APIResponse[FieldResponse],
    summary="Lock a field (prevents move, resize, delete)",
    tags=["Fields"],
)
async def lock_field(
    field_id: UUID,
    db: AsyncSession = Depends(get_db),
) -> APIResponse[FieldResponse]:
    field = await _service.lock_field(db, field_id)
    return APIResponse(
        success=True,
        message="Field locked.",
        data=FieldResponse.model_validate(field),
    )


@router.patch(
    "/fields/{field_id}/unlock",
    response_model=APIResponse[FieldResponse],
    summary="Unlock a field",
    tags=["Fields"],
)
async def unlock_field(
    field_id: UUID,
    db: AsyncSession = Depends(get_db),
) -> APIResponse[FieldResponse]:
    field = await _service.unlock_field(db, field_id)
    return APIResponse(
        success=True,
        message="Field unlocked.",
        data=FieldResponse.model_validate(field),
    )
