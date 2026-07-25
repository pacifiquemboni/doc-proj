from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, Query, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.db import get_db
from app.dependencies.auth import CurrentUser, get_current_user
from app.schemas.documents import APIListResponse, APIResponse, DocumentResponse
from app.services.document_service import DocumentService

router = APIRouter()
_service = DocumentService()


@router.post(
    "/upload",
    response_model=APIResponse[DocumentResponse],
    status_code=201,
    summary="Upload a PDF document",
    description=(
        "Upload a PDF file (max 50 MB). Validates MIME type and magic bytes, "
        "extracts page count, calculates SHA-256 checksum, and persists metadata "
        "scoped to the calling organization (and optionally a property/unit)."
    ),
)
async def upload_document(
    file: UploadFile = File(...),
    property_id: Optional[UUID] = Form(default=None),
    unit_id: Optional[UUID] = Form(default=None),
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> APIResponse[DocumentResponse]:
    document = await _service.upload(
        db,
        file,
        organization_id=current_user.organization_id,
        uploaded_by_id=current_user.user_id,
        property_id=property_id,
        unit_id=unit_id,
    )
    return APIResponse(
        success=True,
        message="Document uploaded successfully.",
        data=DocumentResponse.model_validate(document),
    )


@router.get(
    "/",
    response_model=APIListResponse[DocumentResponse],
    summary="List documents",
    description="Return a paginated list of the calling organization's non-deleted documents.",
)
async def list_documents(
    skip: int = Query(default=0, ge=0, description="Number of records to skip"),
    limit: int = Query(default=20, ge=1, le=100, description="Maximum records to return"),
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> APIListResponse[DocumentResponse]:
    documents, total = await _service.list(
        db, current_user.organization_id, skip=skip, limit=limit
    )
    return APIListResponse(
        success=True,
        message="Documents retrieved successfully.",
        data=[DocumentResponse.model_validate(d) for d in documents],
        total=total,
    )


@router.get(
    "/{document_id}",
    response_model=APIResponse[DocumentResponse],
    summary="Get document details",
)
async def get_document(
    document_id: UUID,
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> APIResponse[DocumentResponse]:
    document = await _service.get(db, document_id, current_user.organization_id)
    return APIResponse(
        success=True,
        message="Document retrieved successfully.",
        data=DocumentResponse.model_validate(document),
    )


@router.get(
    "/{document_id}/download",
    summary="Download a document",
    description="Stream the original PDF file to the client.",
)
async def download_document(
    document_id: UUID,
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> FileResponse:
    document, file_path = await _service.resolve_file(
        db, document_id, current_user.organization_id
    )
    return FileResponse(
        path=str(file_path),
        filename=document.original_name,
        media_type="application/pdf",
    )


@router.delete(
    "/{document_id}",
    response_model=APIResponse[DocumentResponse],
    summary="Soft-delete a document",
    description="Marks the document as DELETED. The file remains on disk.",
)
async def delete_document(
    document_id: UUID,
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> APIResponse[DocumentResponse]:
    document = await _service.delete(db, document_id, current_user.organization_id)
    return APIResponse(
        success=True,
        message="Document deleted successfully.",
        data=DocumentResponse.model_validate(document),
    )
