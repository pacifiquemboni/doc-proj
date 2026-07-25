"""
SessionRepository — all database access for Sprint 5 session tables.

Covers:
  - signing_sessions
  - recipients
  - recipient_fields
  - signing_links
  - audit_events  (append-only — no update/delete methods provided)
"""

import logging
from uuid import UUID

from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.session import (
    AuditEvent,
    Recipient,
    RecipientField,
    SigningLink,
    SigningSession,
)

logger = logging.getLogger(__name__)


class SessionRepository:

    # ── SigningSession ─────────────────────────────────────────────────────────

    async def create_session(
        self, db: AsyncSession, session: SigningSession
    ) -> SigningSession:
        db.add(session)
        await db.flush()
        await db.refresh(session)
        return session

    async def get_session_by_id(
        self, db: AsyncSession, session_id: UUID
    ) -> SigningSession | None:
        result = await db.execute(
            select(SigningSession)
            .where(SigningSession.id == session_id)
            .options(
                selectinload(SigningSession.recipients).selectinload(Recipient.fields)  # type: ignore[attr-defined]
            )
        )
        return result.scalar_one_or_none()

    async def list_sessions_for_document(
        self, db: AsyncSession, document_id: UUID
    ) -> list[SigningSession]:
        result = await db.execute(
            select(SigningSession)
            .where(SigningSession.document_id == document_id)
            .order_by(SigningSession.created_at.desc())
        )
        return list(result.scalars().all())

    async def update_session(
        self, db: AsyncSession, session: SigningSession
    ) -> SigningSession:
        await db.flush()
        await db.refresh(session)
        return session

    # ── Recipient ─────────────────────────────────────────────────────────────

    async def create_recipient(
        self, db: AsyncSession, recipient: Recipient
    ) -> Recipient:
        db.add(recipient)
        await db.flush()
        await db.refresh(recipient)
        return recipient

    async def get_recipient_by_id(
        self, db: AsyncSession, recipient_id: UUID
    ) -> Recipient | None:
        result = await db.execute(
            select(Recipient).where(Recipient.id == recipient_id)
        )
        return result.scalar_one_or_none()

    async def get_recipient_by_email(
        self, db: AsyncSession, session_id: UUID, email: str
    ) -> Recipient | None:
        result = await db.execute(
            select(Recipient).where(
                Recipient.session_id == session_id,
                Recipient.email == email.lower(),
            )
        )
        return result.scalar_one_or_none()

    async def list_recipients(
        self, db: AsyncSession, session_id: UUID
    ) -> list[Recipient]:
        result = await db.execute(
            select(Recipient)
            .where(Recipient.session_id == session_id)
            .order_by(Recipient.signing_order, Recipient.created_at)
        )
        return list(result.scalars().all())

    async def update_recipient(
        self, db: AsyncSession, recipient: Recipient
    ) -> Recipient:
        await db.flush()
        await db.refresh(recipient)
        return recipient

    async def delete_recipient(self, db: AsyncSession, recipient: Recipient) -> None:
        await db.delete(recipient)
        await db.flush()

    # ── RecipientField ────────────────────────────────────────────────────────

    async def assign_field(
        self, db: AsyncSession, rf: RecipientField
    ) -> RecipientField:
        db.add(rf)
        await db.flush()
        await db.refresh(rf)
        return rf

    async def get_recipient_fields(
        self, db: AsyncSession, recipient_id: UUID
    ) -> list[RecipientField]:
        result = await db.execute(
            select(RecipientField).where(RecipientField.recipient_id == recipient_id)
        )
        return list(result.scalars().all())

    async def get_field_assignment(
        self, db: AsyncSession, field_id: UUID
    ) -> RecipientField | None:
        """Return the RecipientField record for a given field_id, or None."""
        result = await db.execute(
            select(RecipientField).where(RecipientField.field_id == field_id)
        )
        return result.scalar_one_or_none()

    async def clear_recipient_fields(
        self, db: AsyncSession, recipient_id: UUID
    ) -> None:
        """Remove all field assignments for a recipient (used before re-assigning)."""
        await db.execute(
            delete(RecipientField).where(RecipientField.recipient_id == recipient_id)
        )
        await db.flush()

    # ── SigningLink ───────────────────────────────────────────────────────────

    async def create_signing_link(
        self, db: AsyncSession, link: SigningLink
    ) -> SigningLink:
        db.add(link)
        await db.flush()
        await db.refresh(link)
        return link

    async def get_link_by_token(
        self, db: AsyncSession, token: str
    ) -> SigningLink | None:
        result = await db.execute(
            select(SigningLink)
            .where(SigningLink.token == token)
            .options(selectinload(SigningLink.recipient))  # type: ignore[attr-defined]
        )
        return result.scalar_one_or_none()

    async def revoke_active_links(
        self, db: AsyncSession, recipient_id: UUID
    ) -> None:
        """Revoke all non-revoked links for a recipient (e.g. before issuing a new one)."""
        await db.execute(
            update(SigningLink)
            .where(
                SigningLink.recipient_id == recipient_id,
                SigningLink.revoked.is_(False),
            )
            .values(revoked=True)
        )
        await db.flush()

    async def touch_link(
        self, db: AsyncSession, link: SigningLink, accessed_at
    ) -> None:
        """Record that a link was accessed (non-critical, best-effort)."""
        link.last_accessed_at = accessed_at
        await db.flush()

    # ── AuditEvent (append-only) ──────────────────────────────────────────────

    async def append_event(
        self, db: AsyncSession, event: AuditEvent
    ) -> AuditEvent:
        """
        Append a new audit event. This is the ONLY write method for audit_events.
        No update or delete methods exist by design.
        """
        db.add(event)
        await db.flush()
        await db.refresh(event)
        logger.debug(
            "audit: session=%s  type=%s  recipient=%s",
            event.session_id, event.event_type, event.recipient_id,
        )
        return event

    async def list_events(
        self,
        db: AsyncSession,
        session_id: UUID,
        limit: int = 50,
    ) -> list[AuditEvent]:
        result = await db.execute(
            select(AuditEvent)
            .where(AuditEvent.session_id == session_id)
            .order_by(AuditEvent.created_at.desc())
            .limit(limit)
        )
        return list(result.scalars().all())
