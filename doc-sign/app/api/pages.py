"""
Pages API — viewer, page metadata, and all page-mutation endpoints.

Every route delegates immediately to PageService.
No business logic, no PDF manipulation, no SQL lives here.
"""

from uuid import UUID

from fastapi import APIRouter, Depends, File, UploadFile
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.db import get_db
from app.schemas.pages import (
    APIListResponse,
    APIResponse,
    InsertBlankPageRequest,
    InsertFromSourceRequest,
    PageResponse,
    ReorderPagesRequest,
    RotatePageRequest,
    UploadSourceResponse,
    ViewerResponse,
)
from app.services.page_service import PageService

router = APIRouter()
_service = PageService()


@router.get(
    "/{document_id}/viewer",
    response_model=APIResponse[ViewerResponse],
    summary="Document viewer data",
)
async def get_viewer(
    document_id: UUID,
    db: AsyncSession = Depends(get_db),
) -> APIResponse[ViewerResponse]:
    data = await _service.get_viewer_data(db, document_id)
    return APIResponse(
        success=True,
        message="Viewer data retrieved successfully.",
        data=ViewerResponse(**data),
    )


@router.get(
    "/{document_id}/pages",
    response_model=APIListResponse[PageResponse],
    summary="List pages",
)
async def list_pages(
    document_id: UUID,
    db: AsyncSession = Depends(get_db),
) -> APIListResponse[PageResponse]:
    pages = await _service.list_pages(db, document_id)
    return APIListResponse(
        success=True,
        message="Pages retrieved successfully.",
        data=[PageResponse.model_validate(p) for p in pages],
        total=len(pages),
    )


@router.get(
    "/{document_id}/preview",
    response_model=APIListResponse[PageResponse],
    summary="Preview current logical page state",
    description=(
        "Returns the current ordered page list including any unsaved insertions, "
        "deletions, and reorders. Thumbnails for inserted pages are already generated."
    ),
)
async def preview_document(
    document_id: UUID,
    db: AsyncSession = Depends(get_db),
) -> APIListResponse[PageResponse]:
    pages = await _service.list_pages(db, document_id)
    return APIListResponse(
        success=True,
        message="Preview retrieved successfully.",
        data=[PageResponse.model_validate(p) for p in pages],
        total=len(pages),
    )


@router.patch(
    "/{document_id}/pages/{page_number}/rotate",
    response_model=APIResponse[PageResponse],
    summary="Rotate a page",
)
async def rotate_page(
    document_id: UUID,
    page_number: int,
    body: RotatePageRequest,
    db: AsyncSession = Depends(get_db),
) -> APIResponse[PageResponse]:
    page = await _service.rotate_page(db, document_id, page_number, body.degrees)
    return APIResponse(
        success=True,
        message=f"Page {page_number} rotated by {body.degrees}°.",
        data=PageResponse.model_validate(page),
    )


@router.delete(
    "/{document_id}/pages/{page_number}",
    response_model=APIResponse[None],
    summary="Delete a page",
)
async def delete_page(
    document_id: UUID,
    page_number: int,
    db: AsyncSession = Depends(get_db),
) -> APIResponse[None]:
    await _service.delete_page(db, document_id, page_number)
    return APIResponse(
        success=True,
        message=f"Page {page_number} deleted.",
        data=None,
    )


@router.patch(
    "/{document_id}/pages/reorder",
    response_model=APIListResponse[PageResponse],
    summary="Reorder pages",
)
async def reorder_pages(
    document_id: UUID,
    body: ReorderPagesRequest,
    db: AsyncSession = Depends(get_db),
) -> APIListResponse[PageResponse]:
    pages = await _service.reorder_pages(db, document_id, body.pages)
    return APIListResponse(
        success=True,
        message="Pages reordered successfully.",
        data=[PageResponse.model_validate(p) for p in pages],
        total=len(pages),
    )


# ── Phase 3: page insertion ───────────────────────────────────────────────────

@router.post(
    "/{document_id}/pages/blank",
    response_model=APIListResponse[PageResponse],
    status_code=201,
    summary="Insert a blank page",
    description="Insert a blank A4 or Letter page before or after the specified page number.",
)
async def insert_blank_page(
    document_id: UUID,
    body: InsertBlankPageRequest,
    db: AsyncSession = Depends(get_db),
) -> APIListResponse[PageResponse]:
    pages = await _service.insert_blank_page(
        db, document_id,
        position=body.position,
        target_page_number=body.page,
        size=body.size.value,
        orientation=body.orientation.value,
    )
    return APIListResponse(
        success=True,
        message=f"Blank {body.size.value} page inserted {body.position} page {body.page}.",
        data=[PageResponse.model_validate(p) for p in pages],
        total=len(pages),
    )


@router.post(
    "/{document_id}/pages/upload-source",
    response_model=APIResponse[UploadSourceResponse],
    status_code=201,
    summary="Upload a source PDF for page insertion",
    description=(
        "Upload a PDF whose pages will be selected and inserted. "
        "Returns page thumbnails for preview. Use the returned source_document_id "
        "in the /insert-from-source endpoint."
    ),
)
async def upload_source_document(
    document_id: UUID,
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
) -> APIResponse[UploadSourceResponse]:
    doc, pages = await _service.upload_source_document(db, file)
    return APIResponse(
        success=True,
        message="Source document uploaded. Select pages to insert.",
        data=UploadSourceResponse(
            source_document_id=doc.id,
            original_name=doc.original_name,
            page_count=doc.page_count,
            pages=[PageResponse.model_validate(p) for p in pages],
        ),
    )


@router.post(
    "/{document_id}/pages/insert-from-source",
    response_model=APIListResponse[PageResponse],
    status_code=201,
    summary="Insert pages from a source document",
    description=(
        "Insert selected pages from a previously uploaded source document "
        "(obtained via /upload-source) into the target document."
    ),
)
async def insert_from_source(
    document_id: UUID,
    body: InsertFromSourceRequest,
    db: AsyncSession = Depends(get_db),
) -> APIListResponse[PageResponse]:
    pages = await _service.insert_from_source(
        db, document_id,
        source_document_id=body.source_document_id,
        source_page_numbers=body.pages,
        position=body.position,
        target_page_number=body.target_page,
    )
    return APIListResponse(
        success=True,
        message=f"{len(body.pages)} page(s) inserted {body.position} page {body.target_page}.",
        data=[PageResponse.model_validate(p) for p in pages],
        total=len(pages),
    )


@router.post(
    "/{document_id}/pages/{page_number}/duplicate",
    response_model=APIListResponse[PageResponse],
    status_code=201,
    summary="Duplicate a page",
    description="Create a copy of the specified page and insert it immediately after.",
)
async def duplicate_page(
    document_id: UUID,
    page_number: int,
    db: AsyncSession = Depends(get_db),
) -> APIListResponse[PageResponse]:
    pages = await _service.duplicate_page(db, document_id, page_number)
    return APIListResponse(
        success=True,
        message=f"Page {page_number} duplicated.",
        data=[PageResponse.model_validate(p) for p in pages],
        total=len(pages),
    )


@router.post(
    "/{document_id}/reprocess",
    response_model=APIResponse[None],
    summary="Reprocess pages",
    description=(
        "Re-extract page metadata and thumbnails from the stored PDF. "
        "Use this to repair documents that were uploaded before page initialisation was in place."
    ),
)
async def reprocess_pages(
    document_id: UUID,
    db: AsyncSession = Depends(get_db),
) -> APIResponse[None]:
    count = await _service.reprocess_pages(db, document_id)
    return APIResponse(
        success=True,
        message=f"Reprocessed {count} pages successfully.",
        data=None,
    )


@router.post(
    "/{document_id}/save",
    response_model=APIResponse[None],
    summary="Save all pending changes",
    description=(
        "Reconstruct the PDF on disk from the current logical page state "
        "(applies all staged insertions, rotations, deletions, and reorders). "
        "Updates document metadata (file size, page count, checksum)."
    ),
)
async def save_document(
    document_id: UUID,
    db: AsyncSession = Depends(get_db),
) -> APIResponse[None]:
    await _service.save_document(db, document_id)
    return APIResponse(
        success=True,
        message="Document saved successfully.",
        data=None,
    )
