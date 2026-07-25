"""
Signatures API — Electronic Signature Engine endpoints.

Route layout:
  POST   /signatures/draw                           — upload drawn signature PNG
  POST   /signatures/upload                         — upload PNG/JPEG signature
  POST   /signatures/type                           — render typed signature
  GET    /signatures                                — list all signatures
  GET    /signatures/{id}/image                     — serve signature image (PNG)
  DELETE /signatures/{id}                           — delete signature

  POST   /documents/{id}/fields/{field_id}/sign     — apply signature to field
  POST   /documents/{id}/generate                   — generate signed PDF
  GET    /signed-documents/{id}                     — download signed PDF

Every route delegates immediately to SignatureService.
"""

from uuid import UUID

from fastapi import APIRouter, Depends, File, Response, UploadFile, status
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.db import get_db
from app.schemas.signatures import (
    APIResponse,
    ApplySignatureRequest,
    DocumentSignatureResponse,
    SignatureResponse,
    SignedDocumentResponse,
    TypeSignatureRequest,
)
from app.services.signature_service import SignatureService

router = APIRouter()
_service = SignatureService()


# ── Signature creation ─────────────────────────────────────────────────────────

@router.post(
    "/signatures/draw",
    response_model=APIResponse[SignatureResponse],
    status_code=status.HTTP_201_CREATED,
    summary="Save a drawn signature",
    tags=["Signatures"],
)
async def draw_signature(
    file: UploadFile = File(..., description="PNG image of the drawn signature"),
    db: AsyncSession = Depends(get_db),
) -> APIResponse[SignatureResponse]:
    sig = await _service.create_drawn_signature(db, file)
    return APIResponse(
        success=True,
        message="Drawn signature saved.",
        data=SignatureResponse.model_validate(sig),
    )


@router.post(
    "/signatures/upload",
    response_model=APIResponse[SignatureResponse],
    status_code=status.HTTP_201_CREATED,
    summary="Upload a signature image (PNG or JPEG)",
    tags=["Signatures"],
)
async def upload_signature(
    file: UploadFile = File(..., description="PNG or JPEG signature image"),
    db: AsyncSession = Depends(get_db),
) -> APIResponse[SignatureResponse]:
    sig = await _service.create_uploaded_signature(db, file)
    return APIResponse(
        success=True,
        message="Signature uploaded and normalised.",
        data=SignatureResponse.model_validate(sig),
    )


@router.post(
    "/signatures/type",
    response_model=APIResponse[SignatureResponse],
    status_code=status.HTTP_201_CREATED,
    summary="Render a typed signature",
    tags=["Signatures"],
)
async def type_signature(
    body: TypeSignatureRequest,
    db: AsyncSession = Depends(get_db),
) -> APIResponse[SignatureResponse]:
    sig = await _service.create_typed_signature(db, body)
    return APIResponse(
        success=True,
        message="Typed signature rendered.",
        data=SignatureResponse.model_validate(sig),
    )


# ── Signature retrieval ────────────────────────────────────────────────────────

@router.get(
    "/signatures",
    response_model=APIResponse[list[SignatureResponse]],
    summary="List all signatures",
    tags=["Signatures"],
)
async def list_signatures(
    db: AsyncSession = Depends(get_db),
) -> APIResponse[list[SignatureResponse]]:
    sigs = await _service.list_signatures(db)
    return APIResponse(
        success=True,
        message="Signatures retrieved.",
        data=[SignatureResponse.model_validate(s) for s in sigs],
    )


@router.get(
    "/signatures/{signature_id}/image",
    summary="Serve signature image as PNG",
    tags=["Signatures"],
    responses={200: {"content": {"image/png": {}}}},
)
async def get_signature_image(
    signature_id: UUID,
    db: AsyncSession = Depends(get_db),
) -> Response:
    data, content_type = await _service.get_signature_image(db, signature_id)
    return Response(
        content=data,
        media_type=content_type,
        headers={"Cache-Control": "private, max-age=86400"},
    )


@router.delete(
    "/signatures/{signature_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a signature",
    tags=["Signatures"],
)
async def delete_signature(
    signature_id: UUID,
    db: AsyncSession = Depends(get_db),
) -> None:
    await _service.delete_signature(db, signature_id)


# ── Signing operations ─────────────────────────────────────────────────────────

@router.post(
    "/documents/{document_id}/fields/{field_id}/sign",
    response_model=APIResponse[DocumentSignatureResponse],
    status_code=status.HTTP_201_CREATED,
    summary="Apply a signature to a field",
    tags=["Signing"],
)
async def apply_signature(
    document_id: UUID,
    field_id: UUID,
    body: ApplySignatureRequest,
    db: AsyncSession = Depends(get_db),
) -> APIResponse[DocumentSignatureResponse]:
    ds = await _service.apply_signature(db, document_id, field_id, body)
    return APIResponse(
        success=True,
        message="Signature applied to field.",
        data=DocumentSignatureResponse.model_validate(ds),
    )


@router.get(
    "/documents/{document_id}/signed-documents",
    response_model=APIResponse[list[SignedDocumentResponse]],
    summary="List all signed PDF versions generated for a document",
    tags=["Signing"],
)
async def list_signed_documents(
    document_id: UUID,
    db: AsyncSession = Depends(get_db),
) -> APIResponse[list[SignedDocumentResponse]]:
    from app.repositories.signature_repository import SignatureRepository
    sds = await SignatureRepository().list_signed_documents_for_original(db, document_id)
    return APIResponse(
        success=True,
        message="Signed documents retrieved.",
        data=[SignedDocumentResponse.model_validate(sd) for sd in sds],
    )


@router.post(
    "/documents/{document_id}/generate",
    response_model=APIResponse[SignedDocumentResponse],
    status_code=status.HTTP_201_CREATED,
    summary="Generate a signed PDF from all applied signatures",
    tags=["Signing"],
)
async def generate_signed_document(
    document_id: UUID,
    db: AsyncSession = Depends(get_db),
) -> APIResponse[SignedDocumentResponse]:
    sd = await _service.generate_signed_document(db, document_id)
    return APIResponse(
        success=True,
        message="Signed PDF generated successfully.",
        data=SignedDocumentResponse.model_validate(sd),
    )


@router.get(
    "/signed-documents/{signed_doc_id}",
    summary="Download a signed PDF",
    tags=["Signing"],
    responses={200: {"content": {"application/pdf": {}}}},
)
async def download_signed_document(
    signed_doc_id: UUID,
    db: AsyncSession = Depends(get_db),
) -> StreamingResponse:
    data, filename = await _service.get_signed_document_bytes(db, signed_doc_id)
    return StreamingResponse(
        iter([data]),
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Content-Length": str(len(data)),
        },
    )
