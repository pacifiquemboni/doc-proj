"""
Sessions API — Sprint 5 Signing Session endpoints.

Route layout:
  POST   /documents/{id}/sessions               — create session
  GET    /documents/{id}/sessions               — list sessions for document
  GET    /sessions/{id}                         — session detail + progress + audit
  PATCH  /sessions/{id}                         — update title/message
  POST   /sessions/{id}/send                    — send invitations
  POST   /sessions/{id}/cancel                  — cancel session

  POST   /sessions/{id}/recipients              — add recipient
  PATCH  /recipients/{id}                       — update recipient
  DELETE /recipients/{id}                       — remove recipient
  POST   /recipients/{id}/fields                — assign fields to recipient
  POST   /recipients/{id}/link                  — generate / regenerate signing link
  POST   /recipients/{id}/resend                — resend invitation

  GET    /sign/{token}                          — open signing link (returns context)
  POST   /sign/{token}/complete                 — complete signing
  POST   /sign/{token}/decline                  — decline signing
"""

from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.db import get_db
from app.schemas.sessions import (
    APIResponse,
    AddRecipientRequest,
    AssignFieldsRequest,
    CreateSessionRequest,
    RecipientFieldResponse,
    RecipientResponse,
    SessionDetailResponse,
    SessionResponse,
    SigningContextResponse,
    SigningLinkResponse,
    UpdateRecipientRequest,
    UpdateSessionRequest,
)
from app.services.session_service import SessionService

router = APIRouter()
_service = SessionService()


# ── Session lifecycle ──────────────────────────────────────────────────────────

@router.post(
    "/documents/{document_id}/sessions",
    response_model=APIResponse[SessionResponse],
    status_code=status.HTTP_201_CREATED,
    summary="Create a signing session",
    tags=["Sessions"],
)
async def create_session(
    document_id: UUID,
    body: CreateSessionRequest,
    db: AsyncSession = Depends(get_db),
) -> APIResponse[SessionResponse]:
    session = await _service.create_session(db, document_id, body)
    return APIResponse(
        success=True,
        message="Signing session created.",
        data=SessionResponse.model_validate(session),
    )


@router.get(
    "/documents/{document_id}/sessions",
    response_model=APIResponse[list[SessionResponse]],
    summary="List signing sessions for a document",
    tags=["Sessions"],
)
async def list_sessions(
    document_id: UUID,
    db: AsyncSession = Depends(get_db),
) -> APIResponse[list[SessionResponse]]:
    from app.repositories.session_repository import SessionRepository
    sessions = await SessionRepository().list_sessions_for_document(db, document_id)
    return APIResponse(
        success=True,
        message="Sessions retrieved.",
        data=[SessionResponse.model_validate(s) for s in sessions],
    )


@router.get(
    "/sessions/{session_id}",
    response_model=APIResponse[SessionDetailResponse],
    summary="Get session detail with progress and audit trail",
    tags=["Sessions"],
)
async def get_session(
    session_id: UUID,
    db: AsyncSession = Depends(get_db),
) -> APIResponse[SessionDetailResponse]:
    detail = await _service.get_session(db, session_id)
    return APIResponse(
        success=True,
        message="Session retrieved.",
        data=detail,
    )


@router.patch(
    "/sessions/{session_id}",
    response_model=APIResponse[SessionResponse],
    summary="Update session title or message (DRAFT only)",
    tags=["Sessions"],
)
async def update_session(
    session_id: UUID,
    body: UpdateSessionRequest,
    db: AsyncSession = Depends(get_db),
) -> APIResponse[SessionResponse]:
    session = await _service.update_session(db, session_id, body)
    return APIResponse(
        success=True,
        message="Session updated.",
        data=SessionResponse.model_validate(session),
    )


@router.post(
    "/sessions/{session_id}/send",
    response_model=APIResponse[SessionResponse],
    summary="Send signing invitations to recipients",
    tags=["Sessions"],
)
async def send_session(
    session_id: UUID,
    db: AsyncSession = Depends(get_db),
) -> APIResponse[SessionResponse]:
    session = await _service.send_session(db, session_id)
    return APIResponse(
        success=True,
        message="Invitations sent.",
        data=SessionResponse.model_validate(session),
    )


@router.post(
    "/sessions/{session_id}/cancel",
    response_model=APIResponse[SessionResponse],
    summary="Cancel a signing session",
    tags=["Sessions"],
)
async def cancel_session(
    session_id: UUID,
    db: AsyncSession = Depends(get_db),
) -> APIResponse[SessionResponse]:
    session = await _service.cancel_session(db, session_id)
    return APIResponse(
        success=True,
        message="Session cancelled.",
        data=SessionResponse.model_validate(session),
    )


# ── Recipients ─────────────────────────────────────────────────────────────────

@router.post(
    "/sessions/{session_id}/recipients",
    response_model=APIResponse[RecipientResponse],
    status_code=status.HTTP_201_CREATED,
    summary="Add a recipient to a DRAFT session",
    tags=["Recipients"],
)
async def add_recipient(
    session_id: UUID,
    body: AddRecipientRequest,
    db: AsyncSession = Depends(get_db),
) -> APIResponse[RecipientResponse]:
    recipient = await _service.add_recipient(db, session_id, body)
    return APIResponse(
        success=True,
        message="Recipient added.",
        data=RecipientResponse.model_validate(recipient),
    )


@router.patch(
    "/recipients/{recipient_id}",
    response_model=APIResponse[RecipientResponse],
    summary="Update a recipient (DRAFT session only)",
    tags=["Recipients"],
)
async def update_recipient(
    recipient_id: UUID,
    body: UpdateRecipientRequest,
    db: AsyncSession = Depends(get_db),
) -> APIResponse[RecipientResponse]:
    recipient = await _service.update_recipient(db, recipient_id, body)
    return APIResponse(
        success=True,
        message="Recipient updated.",
        data=RecipientResponse.model_validate(recipient),
    )


@router.delete(
    "/recipients/{recipient_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Remove a recipient (DRAFT session only)",
    tags=["Recipients"],
)
async def remove_recipient(
    recipient_id: UUID,
    db: AsyncSession = Depends(get_db),
) -> None:
    await _service.remove_recipient(db, recipient_id)


@router.post(
    "/recipients/{recipient_id}/fields",
    response_model=APIResponse[list[RecipientFieldResponse]],
    summary="Assign signature fields to a recipient",
    tags=["Recipients"],
)
async def assign_fields(
    recipient_id: UUID,
    body: AssignFieldsRequest,
    db: AsyncSession = Depends(get_db),
) -> APIResponse[list[RecipientFieldResponse]]:
    fields = await _service.assign_fields(db, recipient_id, body)
    return APIResponse(
        success=True,
        message=f"{len(fields)} field(s) assigned.",
        data=[RecipientFieldResponse.model_validate(f) for f in fields],
    )


@router.post(
    "/recipients/{recipient_id}/link",
    response_model=APIResponse[SigningLinkResponse],
    status_code=status.HTTP_201_CREATED,
    summary="Generate (or regenerate) a signing link for a recipient",
    tags=["Recipients"],
)
async def generate_link(
    recipient_id: UUID,
    db: AsyncSession = Depends(get_db),
) -> APIResponse[SigningLinkResponse]:
    link, signing_url = await _service.generate_link(db, recipient_id)
    return APIResponse(
        success=True,
        message="Signing link generated.",
        data=SigningLinkResponse(
            id=link.id,
            recipient_id=link.recipient_id,
            signing_url=signing_url,
            expires_at=link.expires_at,
            created_at=link.created_at,
        ),
    )


@router.post(
    "/recipients/{recipient_id}/resend",
    response_model=APIResponse[SigningLinkResponse],
    status_code=status.HTTP_201_CREATED,
    summary="Resend the signing invitation email",
    tags=["Recipients"],
)
async def resend_invitation(
    recipient_id: UUID,
    db: AsyncSession = Depends(get_db),
) -> APIResponse[SigningLinkResponse]:
    link, signing_url = await _service.resend_invitation(db, recipient_id)
    return APIResponse(
        success=True,
        message="Reminder sent.",
        data=SigningLinkResponse(
            id=link.id,
            recipient_id=link.recipient_id,
            signing_url=signing_url,
            expires_at=link.expires_at,
            created_at=link.created_at,
        ),
    )


# ── Public signing interface ───────────────────────────────────────────────────

@router.get(
    "/sign/{token}",
    response_model=APIResponse[SigningContextResponse],
    summary="Open a signing link — returns signing context",
    tags=["Signing"],
)
async def open_signing_link(
    token: str,
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> APIResponse[SigningContextResponse]:
    ip = request.client.host if request.client else None
    ua = request.headers.get("user-agent")
    ctx = await _service.open_signing_link(db, token, ip, ua)
    return APIResponse(
        success=True,
        message="Signing context loaded.",
        data=ctx,
    )


@router.post(
    "/sign/{token}/complete",
    response_model=APIResponse[RecipientResponse],
    summary="Mark signing as complete for this recipient",
    tags=["Signing"],
)
async def complete_signing(
    token: str,
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> APIResponse[RecipientResponse]:
    ip = request.client.host if request.client else None
    ua = request.headers.get("user-agent")
    recipient = await _service.complete_signing(db, token, ip, ua)
    return APIResponse(
        success=True,
        message="Signing completed successfully.",
        data=RecipientResponse.model_validate(recipient),
    )


@router.post(
    "/sign/{token}/decline",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Decline to sign this document",
    tags=["Signing"],
)
async def decline_signing(
    token: str,
    request: Request,
    reason: Optional[str] = None,
    db: AsyncSession = Depends(get_db),
) -> None:
    ip = request.client.host if request.client else None
    ua = request.headers.get("user-agent")
    await _service.decline_signing(db, token, reason, ip, ua)
