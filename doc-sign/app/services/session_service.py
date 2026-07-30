"""
SessionService — orchestrates the complete signing session lifecycle.

Interaction map:
    API route
        → SessionService            (this file)
            → SessionRepository     (session/recipient/link/audit SQL)
            → DocumentRepository    (document existence checks)
            → FieldRepository       (field validation for assignment)
            → SignatureRepository   (check fields signed on complete)
            → TokenService          (generate tokens + signing URLs)
            → EmailService          (send invitations, reminders, notices)
            → SignatureService      (generate signed PDF on completion)

Business rules enforced here:
  - Session must be DRAFT to add recipients or assign fields
  - Session must be DRAFT to send
  - Completed/Cancelled/Declined sessions are immutable
  - Expired sessions cannot be signed
  - Duplicate recipient emails rejected within the same session
  - Each field assigned to exactly one recipient
  - Sequential: only current-turn recipient can complete signing
  - All required fields must be signed before completing
"""

import logging
import uuid
from datetime import UTC, datetime
from typing import Optional

from fastapi import HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.kafka_producer import publish_session_completed
from app.models.session import (
    AuditEvent,
    AuditEventType,
    Recipient,
    RecipientField,
    RecipientStatus,
    SessionStatus,
    SigningLink,
    SigningOrderMode,
    SigningSession,
)
from app.repositories.document_repository import DocumentRepository
from app.repositories.field_repository import FieldRepository
from app.repositories.session_repository import SessionRepository
from app.repositories.signature_repository import SignatureRepository
from app.schemas.sessions import (
    AddRecipientRequest,
    AssignFieldsRequest,
    CreateSessionRequest,
    RecipientFieldResponse,
    SessionDetailResponse,
    SessionProgressResponse,
    SigningContextResponse,
    UpdateRecipientRequest,
    UpdateSessionRequest,
)
from app.services.email_service import _email_service
from app.services.token_service import TokenService

logger = logging.getLogger(__name__)

_repo = SessionRepository()
_doc_repo = DocumentRepository()
_field_repo = FieldRepository()
_sig_repo = SignatureRepository()
_token_svc = TokenService()

# ── Terminal states ───────────────────────────────────────────────────────────
_IMMUTABLE_STATUSES = frozenset({
    SessionStatus.COMPLETED,
    SessionStatus.CANCELLED,
    SessionStatus.DECLINED,
    SessionStatus.EXPIRED,
})
_SIGNABLE_STATUSES = frozenset({SessionStatus.SENT, SessionStatus.IN_PROGRESS})


class SessionService:

    # ── Session CRUD ──────────────────────────────────────────────────────────

    async def create_session(
        self,
        db: AsyncSession,
        document_id: uuid.UUID,
        req: CreateSessionRequest,
    ) -> SigningSession:
        await self._require_document(db, document_id)

        expires_at = None
        if req.expires_in_days:
            expires_at = _token_svc.session_expiry(req.expires_in_days)
        elif settings.SESSION_TTL_DAYS > 0:
            expires_at = _token_svc.session_expiry()

        session = SigningSession(
            document_id=document_id,
            title=req.title,
            message=req.message,
            signing_order=req.signing_order.value,
            status=SessionStatus.DRAFT.value,
            expires_at=expires_at,
        )
        created = await _repo.create_session(db, session)

        await _repo.append_event(db, AuditEvent(
            session_id=created.id,
            event_type=AuditEventType.SESSION_CREATED.value,
            event_metadata={"title": req.title, "signing_order": req.signing_order.value},
        ))
        await db.commit()
        await db.refresh(created)

        logger.info("Session created: id=%s  doc=%s", created.id, document_id)
        return created

    async def get_session(
        self, db: AsyncSession, session_id: uuid.UUID
    ) -> SessionDetailResponse:
        session = await self._require_session(db, session_id)
        recipients = await _repo.list_recipients(db, session_id)
        events = await _repo.list_events(db, session_id, limit=20)

        progress = self._compute_progress(recipients)

        return SessionDetailResponse(
            id=session.id,
            document_id=session.document_id,
            title=session.title,
            message=session.message,
            status=session.status,
            signing_order=session.signing_order,
            expires_at=session.expires_at,
            completed_at=session.completed_at,
            created_at=session.created_at,
            recipients=recipients,
            progress=progress,
            recent_events=events,
        )

    async def update_session(
        self,
        db: AsyncSession,
        session_id: uuid.UUID,
        req: UpdateSessionRequest,
    ) -> SigningSession:
        session = await self._require_session(db, session_id)
        self._guard_mutable(session)
        if session.status != SessionStatus.DRAFT.value:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="Only DRAFT sessions can be edited.",
            )
        if req.title is not None:    session.title = req.title
        if req.message is not None:  session.message = req.message
        updated = await _repo.update_session(db, session)
        await db.commit()
        await db.refresh(updated)
        return updated

    async def cancel_session(
        self, db: AsyncSession, session_id: uuid.UUID
    ) -> SigningSession:
        session = await self._require_session(db, session_id)
        if session.status in _IMMUTABLE_STATUSES:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=f"Cannot cancel a session in {session.status} status.",
            )
        session.status = SessionStatus.CANCELLED.value
        updated = await _repo.update_session(db, session)

        await _repo.append_event(db, AuditEvent(
            session_id=session_id,
            event_type=AuditEventType.SESSION_CANCELLED.value,
        ))
        await db.commit()
        await db.refresh(updated)

        logger.info("Session cancelled: id=%s", session_id)
        return updated

    # ── Recipients ────────────────────────────────────────────────────────────

    async def add_recipient(
        self,
        db: AsyncSession,
        session_id: uuid.UUID,
        req: AddRecipientRequest,
    ) -> Recipient:
        session = await self._require_session(db, session_id)
        self._guard_draft(session)

        normalised_email = req.email.lower()
        existing = await _repo.get_recipient_by_email(db, session_id, normalised_email)
        if existing is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Recipient with email '{req.email}' is already in this session.",
            )

        recipient = Recipient(
            session_id=session_id,
            full_name=req.full_name,
            email=normalised_email,
            color=req.color,
            signing_order=req.signing_order,
            status=RecipientStatus.PENDING.value,
        )
        created = await _repo.create_recipient(db, recipient)

        await _repo.append_event(db, AuditEvent(
            session_id=session_id,
            recipient_id=created.id,
            event_type=AuditEventType.RECIPIENT_ADDED.value,
            event_metadata={"email": normalised_email, "name": req.full_name},
        ))
        await db.commit()
        await db.refresh(created)

        logger.info("Recipient added: id=%s  session=%s", created.id, session_id)
        return created

    async def update_recipient(
        self,
        db: AsyncSession,
        recipient_id: uuid.UUID,
        req: UpdateRecipientRequest,
    ) -> Recipient:
        recipient = await self._require_recipient(db, recipient_id)
        session = await self._require_session(db, recipient.session_id)
        self._guard_draft(session)

        if req.full_name is not None:   recipient.full_name = req.full_name
        if req.color is not None:       recipient.color = req.color
        if req.signing_order is not None: recipient.signing_order = req.signing_order
        if req.email is not None:
            new_email = req.email.lower()
            clash = await _repo.get_recipient_by_email(db, recipient.session_id, new_email)
            if clash and clash.id != recipient_id:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=f"Email '{req.email}' is already used by another recipient.",
                )
            recipient.email = new_email

        updated = await _repo.update_recipient(db, recipient)
        await db.commit()
        await db.refresh(updated)
        return updated

    async def remove_recipient(
        self, db: AsyncSession, recipient_id: uuid.UUID
    ) -> None:
        recipient = await self._require_recipient(db, recipient_id)
        session = await self._require_session(db, recipient.session_id)
        self._guard_draft(session)

        await _repo.delete_recipient(db, recipient)
        await db.commit()
        logger.info("Recipient removed: id=%s", recipient_id)

    # ── Field assignment ──────────────────────────────────────────────────────

    async def assign_fields(
        self,
        db: AsyncSession,
        recipient_id: uuid.UUID,
        req: AssignFieldsRequest,
    ) -> list[RecipientField]:
        recipient = await self._require_recipient(db, recipient_id)
        session = await self._require_session(db, recipient.session_id)
        self._guard_draft(session)

        # Validate all field_ids belong to the same document
        for fid in req.field_ids:
            field = await _field_repo.get_by_id(db, fid)
            if field is None:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail=f"Field {fid} not found.",
                )
            if field.document_id != session.document_id:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                    detail=f"Field {fid} does not belong to this session's document.",
                )
            # Check not already assigned to a DIFFERENT recipient
            existing = await _repo.get_field_assignment(db, fid)
            if existing and existing.recipient_id != recipient_id:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=f"Field {fid} is already assigned to another recipient.",
                )

        # Replace existing assignments for this recipient
        await _repo.clear_recipient_fields(db, recipient_id)

        new_assignments: list[RecipientField] = []
        for fid in req.field_ids:
            rf = RecipientField(recipient_id=recipient_id, field_id=fid)
            assigned = await _repo.assign_field(db, rf)
            new_assignments.append(assigned)

        await _repo.append_event(db, AuditEvent(
            session_id=session.id,
            recipient_id=recipient_id,
            event_type=AuditEventType.FIELD_ASSIGNED.value,
            event_metadata={"field_ids": [str(f) for f in req.field_ids]},
        ))
        await db.commit()
        logger.info(
            "Fields assigned: recipient=%s  count=%d", recipient_id, len(req.field_ids)
        )
        return new_assignments

    # ── Send / invite ─────────────────────────────────────────────────────────

    async def send_session(
        self, db: AsyncSession, session_id: uuid.UUID
    ) -> SigningSession:
        """
        Transition session from DRAFT → SENT and email the appropriate recipients.

        Parallel: all recipients receive links simultaneously.
        Sequential: only the first recipient (lowest signing_order) receives a link.
        """
        session = await self._require_session(db, session_id)
        if session.status != SessionStatus.DRAFT.value:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="Only DRAFT sessions can be sent.",
            )

        recipients = await _repo.list_recipients(db, session_id)
        if not recipients:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="Add at least one recipient before sending.",
            )

        session.status = SessionStatus.SENT.value
        await _repo.update_session(db, session)

        is_sequential = session.signing_order == SigningOrderMode.SEQUENTIAL.value
        targets = (
            [min(recipients, key=lambda r: r.signing_order)]
            if is_sequential
            else recipients
        )

        for recipient in targets:
            link = await self._issue_link(db, recipient)
            await _email_service.send_invitation(
                recipient_name=recipient.full_name,
                recipient_email=recipient.email,
                signing_url=_token_svc.signing_url(link.token),
                session_title=session.title,
                session_message=session.message,
                expires_at=link.expires_at,
            )
            await _repo.append_event(db, AuditEvent(
                session_id=session_id,
                recipient_id=recipient.id,
                event_type=AuditEventType.EMAIL_SENT.value,
                event_metadata={"to": recipient.email, "type": "invitation"},
            ))

        await db.commit()
        await db.refresh(session)
        logger.info(
            "Session sent: id=%s  mode=%s  recipients_notified=%d",
            session_id, session.signing_order, len(targets),
        )
        return session

    # ── Signing link generation ───────────────────────────────────────────────

    async def generate_link(
        self, db: AsyncSession, recipient_id: uuid.UUID
    ) -> tuple[SigningLink, str]:
        """
        Generate (or re-generate) a signing link for a recipient.
        Previous active links are revoked first.
        Returns (link, signing_url).
        """
        recipient = await self._require_recipient(db, recipient_id)
        session = await self._require_session(db, recipient.session_id)

        if session.status not in (*_SIGNABLE_STATUSES, SessionStatus.SENT.value):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=f"Cannot generate a link for a session in {session.status} status.",
            )

        link = await self._issue_link(db, recipient)
        await db.commit()
        return link, _token_svc.signing_url(link.token)

    # ── Open signing link ─────────────────────────────────────────────────────

    async def open_signing_link(
        self,
        db: AsyncSession,
        token: str,
        ip_address: Optional[str],
        user_agent: Optional[str],
    ) -> SigningContextResponse:
        """
        Validate a signing token and return the signing context for the recipient.

        On first open: marks recipient as VIEWED, session as IN_PROGRESS.
        On subsequent opens: updates last_accessed_at only.
        """
        link, recipient, session = await self._resolve_token(db, token)

        now = datetime.now(UTC)

        # Record access time on the link
        await _repo.touch_link(db, link, now)

        if recipient.status == RecipientStatus.PENDING.value:
            recipient.status = RecipientStatus.VIEWED.value
            recipient.viewed_at = now
            await _repo.update_recipient(db, recipient)

            if session.status == SessionStatus.SENT.value:
                session.status = SessionStatus.IN_PROGRESS.value
                await _repo.update_session(db, session)

            await _repo.append_event(db, AuditEvent(
                session_id=session.id,
                recipient_id=recipient.id,
                event_type=AuditEventType.LINK_OPENED.value,
                ip_address=ip_address,
                user_agent=user_agent,
                event_metadata={"first_open": True},
            ))
        else:
            await _repo.append_event(db, AuditEvent(
                session_id=session.id,
                recipient_id=recipient.id,
                event_type=AuditEventType.DOCUMENT_VIEWED.value,
                ip_address=ip_address,
                user_agent=user_agent,
            ))

        await db.commit()

        # Build signing context
        recipient_fields = await _repo.get_recipient_fields(db, recipient.id)

        return SigningContextResponse(
            session_title=session.title,
            session_message=session.message,
            session_expires_at=session.expires_at,
            recipient_name=recipient.full_name,
            recipient_email=recipient.email,
            recipient_color=recipient.color,
            document_id=session.document_id,
            assigned_fields=[
                RecipientFieldResponse.model_validate(rf) for rf in recipient_fields
            ],
            already_signed=recipient.status == RecipientStatus.SIGNED.value,
        )

    # ── Complete signing ──────────────────────────────────────────────────────

    async def complete_signing(
        self,
        db: AsyncSession,
        token: str,
        ip_address: Optional[str],
        user_agent: Optional[str],
    ) -> Recipient:
        """
        Mark a recipient as having completed their signing.

        Validates:
          - Token is valid and session is signable
          - Sequential: it is this recipient's turn
          - All required fields assigned to this recipient have been signed

        After completing:
          - Checks if all recipients are done → COMPLETED + PDF generation
          - Sequential: sends link to next recipient
        """
        link, recipient, session = await self._resolve_token(db, token)

        if recipient.status == RecipientStatus.SIGNED.value:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="You have already completed signing this document.",
            )

        # Sequential guard: only the active recipient may sign
        if session.signing_order == SigningOrderMode.SEQUENTIAL.value:
            recipients = await _repo.list_recipients(db, session.id)
            active_order = self._active_signing_order(recipients)
            if recipient.signing_order != active_order:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                    detail="It is not yet your turn to sign. Please wait for the previous signer.",
                )

        # Validate all required fields are signed
        await self._assert_required_fields_complete(db, recipient.id)

        now = datetime.now(UTC)
        recipient.status = RecipientStatus.SIGNED.value
        recipient.signed_at = now
        await _repo.update_recipient(db, recipient)

        await _repo.append_event(db, AuditEvent(
            session_id=session.id,
            recipient_id=recipient.id,
            event_type=AuditEventType.SIGNING_COMPLETED.value,
            ip_address=ip_address,
            user_agent=user_agent,
        ))

        await db.commit()
        await db.refresh(recipient)

        # Check if the entire session is now complete
        all_recipients = await _repo.list_recipients(db, session.id)
        await self._maybe_complete_session(db, session, all_recipients)

        # Sequential: activate next recipient
        if (
            session.status != SessionStatus.COMPLETED.value
            and session.signing_order == SigningOrderMode.SEQUENTIAL.value
        ):
            await self._activate_next_sequential(db, session, all_recipients, recipient)

        logger.info("Recipient signed: id=%s  session=%s", recipient.id, session.id)
        return recipient

    # ── Decline signing ───────────────────────────────────────────────────────

    async def decline_signing(
        self,
        db: AsyncSession,
        token: str,
        reason: Optional[str],
        ip_address: Optional[str],
        user_agent: Optional[str],
    ) -> None:
        link, recipient, session = await self._resolve_token(db, token)

        if recipient.status == RecipientStatus.SIGNED.value:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Cannot decline after signing.",
            )

        recipient.status = RecipientStatus.DECLINED.value
        await _repo.update_recipient(db, recipient)

        session.status = SessionStatus.DECLINED.value
        await _repo.update_session(db, session)

        await _repo.append_event(db, AuditEvent(
            session_id=session.id,
            recipient_id=recipient.id,
            event_type=AuditEventType.SESSION_DECLINED.value,
            ip_address=ip_address,
            user_agent=user_agent,
            event_metadata={"reason": reason} if reason else None,
        ))
        await db.commit()

        logger.info("Session declined: session=%s  by=%s", session.id, recipient.id)

    # ── Resend / reminder ─────────────────────────────────────────────────────

    async def resend_invitation(
        self, db: AsyncSession, recipient_id: uuid.UUID
    ) -> tuple[SigningLink, str]:
        recipient = await self._require_recipient(db, recipient_id)
        session = await self._require_session(db, recipient.session_id)

        if session.status not in _SIGNABLE_STATUSES | {SessionStatus.SENT.value}:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=f"Cannot resend for a session in {session.status} status.",
            )
        if recipient.status == RecipientStatus.SIGNED.value:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Recipient has already signed.",
            )

        link = await self._issue_link(db, recipient)
        signing_url = _token_svc.signing_url(link.token)

        await _email_service.send_reminder(
            recipient_name=recipient.full_name,
            recipient_email=recipient.email,
            signing_url=signing_url,
            session_title=session.title,
        )
        await _repo.append_event(db, AuditEvent(
            session_id=session.id,
            recipient_id=recipient_id,
            event_type=AuditEventType.REMINDER_SENT.value,
            event_metadata={"to": recipient.email},
        ))
        await db.commit()

        logger.info("Reminder sent: recipient=%s", recipient_id)
        return link, signing_url

    # ── Private: link helpers ─────────────────────────────────────────────────

    async def _issue_link(
        self, db: AsyncSession, recipient: Recipient, ttl_days: Optional[int] = None
    ) -> SigningLink:
        """Revoke existing active links for this recipient, then create a fresh one."""
        await _repo.revoke_active_links(db, recipient.id)
        link = SigningLink(
            recipient_id=recipient.id,
            token=_token_svc.generate_token(),
            expires_at=_token_svc.link_expiry(ttl_days),
        )
        return await _repo.create_signing_link(db, link)

    async def _resolve_token(
        self, db: AsyncSession, token: str
    ) -> tuple[SigningLink, Recipient, SigningSession]:
        """
        Validate a signing token and return (link, recipient, session).

        Checks (in order):
          1. Token exists in DB
          2. Link is not revoked
          3. Link has not expired
          4. Recipient's session is in a signable state
          5. Session has not expired
        """
        link = await _repo.get_link_by_token(db, token)
        if link is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Invalid signing link.",
            )
        if link.revoked:
            raise HTTPException(
                status_code=status.HTTP_410_GONE,
                detail="This signing link has been revoked. Request a new one.",
            )
        now = datetime.now(UTC)
        if link.expires_at.tzinfo is None:
            from datetime import timezone
            link_expires = link.expires_at.replace(tzinfo=timezone.utc)
        else:
            link_expires = link.expires_at
        if now > link_expires:
            raise HTTPException(
                status_code=status.HTTP_410_GONE,
                detail="This signing link has expired. Request a new one.",
            )

        recipient = await self._require_recipient(db, link.recipient_id)
        session = await self._require_session(db, recipient.session_id)

        if session.status in _IMMUTABLE_STATUSES:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=f"This signing session is {session.status} and can no longer be signed.",
            )

        if session.expires_at:
            sess_exp = session.expires_at
            if sess_exp.tzinfo is None:
                from datetime import timezone
                sess_exp = sess_exp.replace(tzinfo=timezone.utc)
            if now > sess_exp:
                session.status = SessionStatus.EXPIRED.value
                await _repo.update_session(db, session)
                await _repo.append_event(db, AuditEvent(
                    session_id=session.id,
                    event_type=AuditEventType.SESSION_EXPIRED.value,
                ))
                await db.commit()
                raise HTTPException(
                    status_code=status.HTTP_410_GONE,
                    detail="This signing session has expired.",
                )

        return link, recipient, session

    async def _assert_required_fields_complete(
        self, db: AsyncSession, recipient_id: uuid.UUID
    ) -> None:
        """Raise 422 if any required field assigned to this recipient has no signature."""
        recipient_fields = await _repo.get_recipient_fields(db, recipient_id)
        for rf in recipient_fields:
            field = await _field_repo.get_by_id(db, rf.field_id)
            if field and field.required:
                ds = await _sig_repo.get_document_signature_by_field(db, rf.field_id)
                if ds is None:
                    raise HTTPException(
                        status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                        detail=(
                            f"Required field '{field.label or field.field_type}' "
                            "has not been signed yet."
                        ),
                    )

    async def _maybe_complete_session(
        self,
        db: AsyncSession,
        session: SigningSession,
        all_recipients: list[Recipient],
    ) -> None:
        """If all recipients have signed, mark session COMPLETED and generate the PDF."""
        if all(r.status == RecipientStatus.SIGNED.value for r in all_recipients):
            now = datetime.now(UTC)
            session.status = SessionStatus.COMPLETED.value
            session.completed_at = now
            await _repo.update_session(db, session)

            await _repo.append_event(db, AuditEvent(
                session_id=session.id,
                event_type=AuditEventType.SIGNING_COMPLETED.value,
                event_metadata={"signers": len(all_recipients)},
            ))

            # Generate the final signed PDF via Sprint 4's SignatureService
            try:
                from app.services.signature_service import SignatureService
                await SignatureService().generate_signed_document(db, session.document_id)
            except Exception as exc:
                logger.error(
                    "PDF generation failed after session %s completed: %s", session.id, exc
                )
                # Non-fatal — the session is still marked COMPLETED

            # Notify all signers
            for r in all_recipients:
                await _email_service.send_completion_notice(
                    recipient_name=r.full_name,
                    recipient_email=r.email,
                    session_title=session.title,
                )
            await db.commit()
            logger.info("Session completed: id=%s", session.id)

            # Notify prop-backend so it can activate the lease this document
            # belongs to. Best-effort: the session is already durably COMPLETED
            # in our own database regardless of whether this publish succeeds.
            await publish_session_completed(
                document_id=str(session.document_id),
                session_id=str(session.id),
                completed_at=now.isoformat(),
            )

    async def _activate_next_sequential(
        self,
        db: AsyncSession,
        session: SigningSession,
        all_recipients: list[Recipient],
        just_signed: Recipient,
    ) -> None:
        """In sequential mode, send the link to the next recipient after one signs."""
        next_order = just_signed.signing_order + 1
        next_recipient = next(
            (r for r in all_recipients if r.signing_order == next_order
             and r.status == RecipientStatus.PENDING.value),
            None,
        )
        if next_recipient is None:
            return  # no more recipients in sequence

        link = await self._issue_link(db, next_recipient)
        await _email_service.send_invitation(
            recipient_name=next_recipient.full_name,
            recipient_email=next_recipient.email,
            signing_url=_token_svc.signing_url(link.token),
            session_title=session.title,
            session_message=session.message,
            expires_at=link.expires_at,
        )
        await _repo.append_event(db, AuditEvent(
            session_id=session.id,
            recipient_id=next_recipient.id,
            event_type=AuditEventType.EMAIL_SENT.value,
            event_metadata={"to": next_recipient.email, "type": "sequential_invitation"},
        ))
        await db.commit()
        logger.info(
            "Sequential: next recipient activated id=%s  order=%d",
            next_recipient.id, next_order,
        )

    # ── Private: require helpers ──────────────────────────────────────────────

    async def _require_document(self, db: AsyncSession, document_id: uuid.UUID):
        doc = await _doc_repo.get_by_id(db, document_id)
        if doc is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Document not found.",
            )
        return doc

    async def _require_session(
        self, db: AsyncSession, session_id: uuid.UUID
    ) -> SigningSession:
        session = await _repo.get_session_by_id(db, session_id)
        if session is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Signing session not found.",
            )
        return session

    async def _require_recipient(
        self, db: AsyncSession, recipient_id: uuid.UUID
    ) -> Recipient:
        recipient = await _repo.get_recipient_by_id(db, recipient_id)
        if recipient is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Recipient not found.",
            )
        return recipient

    @staticmethod
    def _guard_mutable(session: SigningSession) -> None:
        if session.status in _IMMUTABLE_STATUSES:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=f"Session is {session.status} and cannot be modified.",
            )

    @staticmethod
    def _guard_draft(session: SigningSession) -> None:
        if session.status != SessionStatus.DRAFT.value:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="This operation is only allowed on DRAFT sessions.",
            )

    @staticmethod
    def _active_signing_order(recipients: list[Recipient]) -> int:
        """
        In sequential mode, return the signing_order of the next unsigned recipient.
        This is the minimum signing_order among PENDING/VIEWED recipients.
        """
        unsigned = [
            r for r in recipients
            if r.status in (RecipientStatus.PENDING.value, RecipientStatus.VIEWED.value)
        ]
        if not unsigned:
            return 0
        return min(r.signing_order for r in unsigned)

    @staticmethod
    def _compute_progress(recipients: list[Recipient]) -> SessionProgressResponse:
        from collections import Counter
        counts = Counter(r.status for r in recipients)
        return SessionProgressResponse(
            total=len(recipients),
            pending=counts.get(RecipientStatus.PENDING.value, 0),
            viewed=counts.get(RecipientStatus.VIEWED.value, 0),
            signed=counts.get(RecipientStatus.SIGNED.value, 0),
            declined=counts.get(RecipientStatus.DECLINED.value, 0),
        )
