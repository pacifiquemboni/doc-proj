"""
Unit tests for Sprint 5 — Signing Sessions.

Run with:
    pytest tests/test_session_service.py -v

Covers:
  - TokenService.generate_token (entropy, uniqueness, URL-safety)
  - TokenService.signing_url
  - EmailService._invitation_email (template rendering)
  - SessionService.create_session
  - SessionService.add_recipient (happy path + duplicate email rejection)
  - SessionService.assign_fields (validation + duplicate field rejection)
  - SessionService.send_session (DRAFT guard, parallel vs sequential routing)
  - SessionService.open_signing_link (token validation, VIEWED state transition)
  - SessionService.complete_signing (required fields guard, sequential order guard)
  - SessionService.cancel_session (state transition + immutable states)
  - SessionService.decline_signing
  - Audit helpers (_active_signing_order, _compute_progress)
  - Business rules: expired token, revoked token, wrong turn in sequential
"""

import uuid
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi import HTTPException

from app.models.session import (
    AuditEventType,
    Recipient,
    RecipientField,
    RecipientStatus,
    SessionStatus,
    SigningLink,
    SigningOrderMode,
    SigningSession,
)
from app.schemas.sessions import (
    AddRecipientRequest,
    AssignFieldsRequest,
    CreateSessionRequest,
    UpdateRecipientRequest,
)
from app.services.session_service import SessionService
from app.services.token_service import TokenService


# ── Helpers ───────────────────────────────────────────────────────────────────

def _make_session(**overrides) -> MagicMock:
    s = MagicMock(spec=SigningSession)
    s.id = uuid.uuid4()
    s.document_id = uuid.uuid4()
    s.title = "Contract 2026"
    s.message = None
    s.status = SessionStatus.DRAFT.value
    s.signing_order = SigningOrderMode.PARALLEL.value
    s.expires_at = None
    s.completed_at = None
    s.created_at = datetime.now(UTC)
    for k, v in overrides.items():
        setattr(s, k, v)
    return s


def _make_recipient(**overrides) -> MagicMock:
    r = MagicMock(spec=Recipient)
    r.id = uuid.uuid4()
    r.session_id = uuid.uuid4()
    r.full_name = "Alice Smith"
    r.email = "alice@example.com"
    r.color = "#3B82F6"
    r.signing_order = 1
    r.status = RecipientStatus.PENDING.value
    r.viewed_at = None
    r.signed_at = None
    r.created_at = datetime.now(UTC)
    for k, v in overrides.items():
        setattr(s, k, v) if False else setattr(r, k, v)
    return r


def _make_link(**overrides) -> MagicMock:
    lnk = MagicMock(spec=SigningLink)
    lnk.id = uuid.uuid4()
    lnk.recipient_id = uuid.uuid4()
    lnk.token = TokenService.generate_token()
    lnk.expires_at = datetime.now(UTC) + timedelta(days=7)
    lnk.last_accessed_at = None
    lnk.revoked = False
    lnk.created_at = datetime.now(UTC)
    for k, v in overrides.items():
        setattr(lnk, k, v)
    return lnk


@pytest.fixture
def service() -> SessionService:
    return SessionService()


@pytest.fixture
def db() -> AsyncMock:
    session = AsyncMock()
    session.commit = AsyncMock()
    session.refresh = AsyncMock()
    return session


# ── TokenService ──────────────────────────────────────────────────────────────

class TestTokenService:
    def test_generate_token_returns_string(self):
        token = TokenService.generate_token()
        assert isinstance(token, str)

    def test_generate_token_min_length(self):
        # token_urlsafe(32) produces at least 42 characters
        token = TokenService.generate_token()
        assert len(token) >= 42

    def test_generate_token_is_url_safe(self):
        for _ in range(100):
            token = TokenService.generate_token()
            assert all(c in "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_=" for c in token)

    def test_generate_token_uniqueness(self):
        tokens = {TokenService.generate_token() for _ in range(200)}
        assert len(tokens) == 200

    def test_signing_url_format(self):
        url = TokenService.signing_url("abc123")
        assert "abc123" in url
        assert url.startswith("http")

    def test_link_expiry_is_future(self):
        expiry = TokenService.link_expiry(7)
        assert expiry > datetime.now(UTC)

    def test_session_expiry_returns_none_for_zero(self):
        expiry = TokenService.session_expiry(0)
        assert expiry is None

    def test_session_expiry_returns_future(self):
        expiry = TokenService.session_expiry(30)
        assert expiry > datetime.now(UTC)


# ── EmailService ──────────────────────────────────────────────────────────────

class TestEmailService:
    def test_invitation_email_contains_recipient_name(self):
        from app.services.email_service import EmailService
        msg = EmailService._invitation_email(
            "Bob Jones", "bob@example.com",
            "http://sign.example.com/abc", "My Contract", None, None,
        )
        assert "Bob Jones" in msg.html_body
        assert "Bob Jones" in msg.text_body

    def test_invitation_email_contains_signing_url(self):
        from app.services.email_service import EmailService
        url = "http://sign.example.com/xyztoken"
        msg = EmailService._invitation_email(
            "Alice", "alice@example.com", url, "My Contract", None, None
        )
        assert url in msg.html_body
        assert url in msg.text_body

    def test_invitation_email_includes_custom_message(self):
        from app.services.email_service import EmailService
        msg = EmailService._invitation_email(
            "Carol", "carol@example.com", "http://sign.example.com/t",
            "NDA", "Please sign this NDA before Monday.", None,
        )
        assert "Please sign this NDA before Monday." in msg.html_body

    def test_completion_email_contains_session_title(self):
        from app.services.email_service import EmailService
        msg = EmailService._completion_email("Dave", "dave@example.com", "Service Agreement")
        assert "Service Agreement" in msg.html_body


# ── SessionService.create_session ─────────────────────────────────────────────

class TestCreateSession:
    async def test_creates_draft_session(self, service, db):
        doc_id = uuid.uuid4()
        req = CreateSessionRequest(title="My Contract")
        created = _make_session(document_id=doc_id, title="My Contract")

        with (
            patch.object(service, "_require_document", new=AsyncMock(return_value=MagicMock())),
            patch("app.services.session_service._repo.create_session", new=AsyncMock(return_value=created)),
            patch("app.services.session_service._repo.append_event", new=AsyncMock()),
        ):
            result = await service.create_session(db, doc_id, req)
            assert result.title == "My Contract"
            db.commit.assert_called_once()

    async def test_404_when_document_not_found(self, service, db):
        with patch.object(
            service, "_require_document",
            new=AsyncMock(side_effect=HTTPException(404, "Document not found.")),
        ):
            with pytest.raises(HTTPException) as exc:
                await service.create_session(db, uuid.uuid4(), CreateSessionRequest(title="X"))
            assert exc.value.status_code == 404


# ── SessionService.add_recipient ──────────────────────────────────────────────

class TestAddRecipient:
    async def test_adds_recipient_to_draft_session(self, service, db):
        session = _make_session(status=SessionStatus.DRAFT.value)
        recipient = _make_recipient(session_id=session.id)
        req = AddRecipientRequest(full_name="Alice", email="alice@example.com")

        with (
            patch.object(service, "_require_session", new=AsyncMock(return_value=session)),
            patch("app.services.session_service._repo.get_recipient_by_email", new=AsyncMock(return_value=None)),
            patch("app.services.session_service._repo.create_recipient", new=AsyncMock(return_value=recipient)),
            patch("app.services.session_service._repo.append_event", new=AsyncMock()),
        ):
            result = await service.add_recipient(db, session.id, req)
            assert result is recipient
            db.commit.assert_called_once()

    async def test_rejects_duplicate_email(self, service, db):
        session = _make_session(status=SessionStatus.DRAFT.value)
        existing = _make_recipient(email="alice@example.com")
        req = AddRecipientRequest(full_name="Alice", email="alice@example.com")

        with (
            patch.object(service, "_require_session", new=AsyncMock(return_value=session)),
            patch("app.services.session_service._repo.get_recipient_by_email", new=AsyncMock(return_value=existing)),
        ):
            with pytest.raises(HTTPException) as exc:
                await service.add_recipient(db, session.id, req)
            assert exc.value.status_code == 409

    async def test_rejects_add_to_sent_session(self, service, db):
        session = _make_session(status=SessionStatus.SENT.value)
        req = AddRecipientRequest(full_name="Bob", email="bob@example.com")

        with patch.object(service, "_require_session", new=AsyncMock(return_value=session)):
            with pytest.raises(HTTPException) as exc:
                await service.add_recipient(db, session.id, req)
            assert exc.value.status_code == 422
            assert "DRAFT" in exc.value.detail

    async def test_email_normalised_to_lowercase(self, service, db):
        session = _make_session(status=SessionStatus.DRAFT.value)
        recipient = _make_recipient(email="bob@example.com")
        req = AddRecipientRequest(full_name="Bob", email="BOB@Example.COM")

        with (
            patch.object(service, "_require_session", new=AsyncMock(return_value=session)),
            patch("app.services.session_service._repo.get_recipient_by_email", new=AsyncMock(return_value=None)),
            patch("app.services.session_service._repo.create_recipient", new=AsyncMock(return_value=recipient)) as mock_create,
            patch("app.services.session_service._repo.append_event", new=AsyncMock()),
        ):
            await service.add_recipient(db, session.id, req)
            # The Recipient object passed to create should have lowercase email
            created_obj: Recipient = mock_create.call_args[0][1]
            assert created_obj.email == "bob@example.com"


# ── SessionService.assign_fields ──────────────────────────────────────────────

class TestAssignFields:
    async def test_assigns_fields_to_recipient(self, service, db):
        session = _make_session(status=SessionStatus.DRAFT.value)
        recipient = _make_recipient(session_id=session.id)
        field_id = uuid.uuid4()

        mock_field = MagicMock()
        mock_field.document_id = session.document_id
        rf = MagicMock(spec=RecipientField)
        rf.id = uuid.uuid4()
        rf.recipient_id = recipient.id
        rf.field_id = field_id

        with (
            patch.object(service, "_require_recipient", new=AsyncMock(return_value=recipient)),
            patch.object(service, "_require_session", new=AsyncMock(return_value=session)),
            patch("app.services.session_service._field_repo.get_by_id", new=AsyncMock(return_value=mock_field)),
            patch("app.services.session_service._repo.get_field_assignment", new=AsyncMock(return_value=None)),
            patch("app.services.session_service._repo.clear_recipient_fields", new=AsyncMock()),
            patch("app.services.session_service._repo.assign_field", new=AsyncMock(return_value=rf)),
            patch("app.services.session_service._repo.append_event", new=AsyncMock()),
        ):
            result = await service.assign_fields(
                db, recipient.id, AssignFieldsRequest(field_ids=[field_id])
            )
            assert len(result) == 1

    async def test_rejects_field_from_different_document(self, service, db):
        session = _make_session(status=SessionStatus.DRAFT.value)
        recipient = _make_recipient(session_id=session.id)
        field_id = uuid.uuid4()

        mock_field = MagicMock()
        mock_field.document_id = uuid.uuid4()  # different document

        with (
            patch.object(service, "_require_recipient", new=AsyncMock(return_value=recipient)),
            patch.object(service, "_require_session", new=AsyncMock(return_value=session)),
            patch("app.services.session_service._field_repo.get_by_id", new=AsyncMock(return_value=mock_field)),
        ):
            with pytest.raises(HTTPException) as exc:
                await service.assign_fields(
                    db, recipient.id, AssignFieldsRequest(field_ids=[field_id])
                )
            assert exc.value.status_code == 422

    async def test_rejects_field_already_assigned_to_other_recipient(self, service, db):
        session = _make_session(status=SessionStatus.DRAFT.value)
        recipient = _make_recipient(session_id=session.id)
        field_id = uuid.uuid4()

        mock_field = MagicMock()
        mock_field.document_id = session.document_id

        # Existing assignment belongs to DIFFERENT recipient
        existing = MagicMock(spec=RecipientField)
        existing.recipient_id = uuid.uuid4()

        with (
            patch.object(service, "_require_recipient", new=AsyncMock(return_value=recipient)),
            patch.object(service, "_require_session", new=AsyncMock(return_value=session)),
            patch("app.services.session_service._field_repo.get_by_id", new=AsyncMock(return_value=mock_field)),
            patch("app.services.session_service._repo.get_field_assignment", new=AsyncMock(return_value=existing)),
        ):
            with pytest.raises(HTTPException) as exc:
                await service.assign_fields(
                    db, recipient.id, AssignFieldsRequest(field_ids=[field_id])
                )
            assert exc.value.status_code == 409


# ── SessionService.send_session ───────────────────────────────────────────────

class TestSendSession:
    async def test_rejects_send_on_non_draft(self, service, db):
        session = _make_session(status=SessionStatus.SENT.value)
        with patch.object(service, "_require_session", new=AsyncMock(return_value=session)):
            with pytest.raises(HTTPException) as exc:
                await service.send_session(db, session.id)
            assert exc.value.status_code == 422

    async def test_rejects_send_with_no_recipients(self, service, db):
        session = _make_session(status=SessionStatus.DRAFT.value)
        with (
            patch.object(service, "_require_session", new=AsyncMock(return_value=session)),
            patch("app.services.session_service._repo.list_recipients", new=AsyncMock(return_value=[])),
            patch("app.services.session_service._repo.update_session", new=AsyncMock(return_value=session)),
        ):
            with pytest.raises(HTTPException) as exc:
                await service.send_session(db, session.id)
            assert exc.value.status_code == 422

    async def test_parallel_sends_to_all_recipients(self, service, db):
        session = _make_session(status=SessionStatus.DRAFT.value, signing_order=SigningOrderMode.PARALLEL.value)
        r1 = _make_recipient(email="alice@example.com", signing_order=1)
        r2 = _make_recipient(email="bob@example.com", signing_order=1)
        link = _make_link()

        with (
            patch.object(service, "_require_session", new=AsyncMock(return_value=session)),
            patch("app.services.session_service._repo.list_recipients", new=AsyncMock(return_value=[r1, r2])),
            patch("app.services.session_service._repo.update_session", new=AsyncMock(return_value=session)),
            patch.object(service, "_issue_link", new=AsyncMock(return_value=link)),
            patch("app.services.session_service._email_service.send_invitation", new=AsyncMock(return_value=True)) as mock_email,
            patch("app.services.session_service._repo.append_event", new=AsyncMock()),
        ):
            await service.send_session(db, session.id)
            # Both recipients should receive invitations
            assert mock_email.call_count == 2

    async def test_sequential_sends_only_to_first_recipient(self, service, db):
        session = _make_session(
            status=SessionStatus.DRAFT.value, signing_order=SigningOrderMode.SEQUENTIAL.value
        )
        r1 = _make_recipient(email="alice@example.com", signing_order=1)
        r2 = _make_recipient(email="bob@example.com", signing_order=2)
        link = _make_link()

        with (
            patch.object(service, "_require_session", new=AsyncMock(return_value=session)),
            patch("app.services.session_service._repo.list_recipients", new=AsyncMock(return_value=[r1, r2])),
            patch("app.services.session_service._repo.update_session", new=AsyncMock(return_value=session)),
            patch.object(service, "_issue_link", new=AsyncMock(return_value=link)),
            patch("app.services.session_service._email_service.send_invitation", new=AsyncMock(return_value=True)) as mock_email,
            patch("app.services.session_service._repo.append_event", new=AsyncMock()),
        ):
            await service.send_session(db, session.id)
            # Only first recipient (order=1) gets an invitation
            assert mock_email.call_count == 1
            call_kwargs = mock_email.call_args.kwargs
            assert call_kwargs["recipient_email"] == r1.email


# ── SessionService.open_signing_link ──────────────────────────────────────────

class TestOpenSigningLink:
    async def test_404_for_unknown_token(self, service, db):
        with patch("app.services.session_service._repo.get_link_by_token", new=AsyncMock(return_value=None)):
            with pytest.raises(HTTPException) as exc:
                await service.open_signing_link(db, "bad_token", None, None)
            assert exc.value.status_code == 404

    async def test_410_for_revoked_token(self, service, db):
        link = _make_link(revoked=True)
        with patch("app.services.session_service._repo.get_link_by_token", new=AsyncMock(return_value=link)):
            with pytest.raises(HTTPException) as exc:
                await service.open_signing_link(db, link.token, None, None)
            assert exc.value.status_code == 410
            assert "revoked" in exc.value.detail.lower()

    async def test_410_for_expired_token(self, service, db):
        link = _make_link(expires_at=datetime.now(UTC) - timedelta(hours=1))
        with patch("app.services.session_service._repo.get_link_by_token", new=AsyncMock(return_value=link)):
            with pytest.raises(HTTPException) as exc:
                await service.open_signing_link(db, link.token, None, None)
            assert exc.value.status_code == 410
            assert "expired" in exc.value.detail.lower()

    async def test_transitions_recipient_to_viewed(self, service, db):
        recipient = _make_recipient(status=RecipientStatus.PENDING.value)
        session = _make_session(status=SessionStatus.SENT.value)
        link = _make_link(recipient_id=recipient.id)
        link.recipient = recipient
        session.document_id = uuid.uuid4()

        with (
            patch("app.services.session_service._repo.get_link_by_token", new=AsyncMock(return_value=link)),
            patch.object(service, "_require_recipient", new=AsyncMock(return_value=recipient)),
            patch.object(service, "_require_session", new=AsyncMock(return_value=session)),
            patch("app.services.session_service._repo.touch_link", new=AsyncMock()),
            patch("app.services.session_service._repo.update_recipient", new=AsyncMock(return_value=recipient)),
            patch("app.services.session_service._repo.update_session", new=AsyncMock(return_value=session)),
            patch("app.services.session_service._repo.append_event", new=AsyncMock()),
            patch("app.services.session_service._repo.get_recipient_fields", new=AsyncMock(return_value=[])),
        ):
            await service.open_signing_link(db, link.token, "1.2.3.4", "Mozilla/5.0")

        # Recipient status should have been changed
        assert recipient.status == RecipientStatus.VIEWED.value
        assert recipient.viewed_at is not None


# ── SessionService.complete_signing ───────────────────────────────────────────

class TestCompleteSigning:
    async def test_raises_if_already_signed(self, service, db):
        recipient = _make_recipient(status=RecipientStatus.SIGNED.value)
        session = _make_session(status=SessionStatus.IN_PROGRESS.value)
        link = _make_link()

        with patch.object(service, "_resolve_token", new=AsyncMock(return_value=(link, recipient, session))):
            with pytest.raises(HTTPException) as exc:
                await service.complete_signing(db, link.token, None, None)
            assert exc.value.status_code == 409

    async def test_sequential_rejects_wrong_turn(self, service, db):
        session = _make_session(
            status=SessionStatus.IN_PROGRESS.value,
            signing_order=SigningOrderMode.SEQUENTIAL.value,
        )
        # This recipient is order=2, but order=1 hasn't signed yet
        recipient = _make_recipient(status=RecipientStatus.VIEWED.value, signing_order=2)
        link = _make_link()

        r1 = _make_recipient(status=RecipientStatus.PENDING.value, signing_order=1)
        r2 = recipient

        with (
            patch.object(service, "_resolve_token", new=AsyncMock(return_value=(link, recipient, session))),
            patch("app.services.session_service._repo.list_recipients", new=AsyncMock(return_value=[r1, r2])),
        ):
            with pytest.raises(HTTPException) as exc:
                await service.complete_signing(db, link.token, None, None)
            assert exc.value.status_code == 422
            assert "not yet your turn" in exc.value.detail.lower()

    async def test_rejects_if_required_field_unsigned(self, service, db):
        session = _make_session(status=SessionStatus.IN_PROGRESS.value)
        recipient = _make_recipient(status=RecipientStatus.VIEWED.value)
        link = _make_link()

        with (
            patch.object(service, "_resolve_token", new=AsyncMock(return_value=(link, recipient, session))),
            patch.object(
                service, "_assert_required_fields_complete",
                new=AsyncMock(side_effect=HTTPException(422, "Required field not signed.")),
            ),
        ):
            with pytest.raises(HTTPException) as exc:
                await service.complete_signing(db, link.token, None, None)
            assert exc.value.status_code == 422

    async def test_marks_recipient_signed_on_success(self, service, db):
        session = _make_session(status=SessionStatus.IN_PROGRESS.value)
        recipient = _make_recipient(status=RecipientStatus.VIEWED.value)
        link = _make_link()
        recipient.session_id = session.id

        with (
            patch.object(service, "_resolve_token", new=AsyncMock(return_value=(link, recipient, session))),
            patch.object(service, "_assert_required_fields_complete", new=AsyncMock()),
            patch("app.services.session_service._repo.update_recipient", new=AsyncMock(return_value=recipient)),
            patch("app.services.session_service._repo.append_event", new=AsyncMock()),
            patch("app.services.session_service._repo.list_recipients", new=AsyncMock(return_value=[recipient])),
            patch.object(service, "_maybe_complete_session", new=AsyncMock()),
            patch.object(service, "_activate_next_sequential", new=AsyncMock()),
        ):
            await service.complete_signing(db, link.token, None, None)

        assert recipient.status == RecipientStatus.SIGNED.value
        assert recipient.signed_at is not None


# ── SessionService.cancel_session ─────────────────────────────────────────────

class TestCancelSession:
    async def test_cancels_draft_session(self, service, db):
        session = _make_session(status=SessionStatus.DRAFT.value)
        with (
            patch.object(service, "_require_session", new=AsyncMock(return_value=session)),
            patch("app.services.session_service._repo.update_session", new=AsyncMock(return_value=session)),
            patch("app.services.session_service._repo.append_event", new=AsyncMock()),
        ):
            await service.cancel_session(db, session.id)
        assert session.status == SessionStatus.CANCELLED.value

    async def test_cannot_cancel_completed_session(self, service, db):
        session = _make_session(status=SessionStatus.COMPLETED.value)
        with patch.object(service, "_require_session", new=AsyncMock(return_value=session)):
            with pytest.raises(HTTPException) as exc:
                await service.cancel_session(db, session.id)
            assert exc.value.status_code == 422

    async def test_cannot_cancel_already_cancelled(self, service, db):
        session = _make_session(status=SessionStatus.CANCELLED.value)
        with patch.object(service, "_require_session", new=AsyncMock(return_value=session)):
            with pytest.raises(HTTPException) as exc:
                await service.cancel_session(db, session.id)
            assert exc.value.status_code == 422


# ── SessionService.decline_signing ────────────────────────────────────────────

class TestDeclineSigning:
    async def test_decline_marks_session_declined(self, service, db):
        recipient = _make_recipient(status=RecipientStatus.VIEWED.value)
        session = _make_session(status=SessionStatus.IN_PROGRESS.value)
        link = _make_link()

        with (
            patch.object(service, "_resolve_token", new=AsyncMock(return_value=(link, recipient, session))),
            patch("app.services.session_service._repo.update_recipient", new=AsyncMock(return_value=recipient)),
            patch("app.services.session_service._repo.update_session", new=AsyncMock(return_value=session)),
            patch("app.services.session_service._repo.append_event", new=AsyncMock()),
        ):
            await service.decline_signing(db, link.token, "Not interested", None, None)

        assert recipient.status == RecipientStatus.DECLINED.value
        assert session.status == SessionStatus.DECLINED.value

    async def test_cannot_decline_after_signing(self, service, db):
        recipient = _make_recipient(status=RecipientStatus.SIGNED.value)
        session = _make_session(status=SessionStatus.IN_PROGRESS.value)
        link = _make_link()

        with patch.object(service, "_resolve_token", new=AsyncMock(return_value=(link, recipient, session))):
            with pytest.raises(HTTPException) as exc:
                await service.decline_signing(db, link.token, None, None, None)
            assert exc.value.status_code == 409


# ── Signing order helpers ─────────────────────────────────────────────────────

class TestSigningOrderHelpers:
    def test_active_signing_order_returns_lowest_unsigned(self):
        r1 = _make_recipient(status=RecipientStatus.SIGNED.value, signing_order=1)
        r2 = _make_recipient(status=RecipientStatus.PENDING.value, signing_order=2)
        r3 = _make_recipient(status=RecipientStatus.PENDING.value, signing_order=3)
        assert SessionService._active_signing_order([r1, r2, r3]) == 2

    def test_active_signing_order_returns_zero_when_all_signed(self):
        r1 = _make_recipient(status=RecipientStatus.SIGNED.value, signing_order=1)
        r2 = _make_recipient(status=RecipientStatus.SIGNED.value, signing_order=2)
        assert SessionService._active_signing_order([r1, r2]) == 0

    def test_active_signing_order_includes_viewed(self):
        r1 = _make_recipient(status=RecipientStatus.VIEWED.value, signing_order=1)
        assert SessionService._active_signing_order([r1]) == 1

    def test_compute_progress_counts_correctly(self):
        recipients = [
            _make_recipient(status=RecipientStatus.SIGNED.value),
            _make_recipient(status=RecipientStatus.SIGNED.value),
            _make_recipient(status=RecipientStatus.VIEWED.value),
            _make_recipient(status=RecipientStatus.PENDING.value),
            _make_recipient(status=RecipientStatus.DECLINED.value),
        ]
        progress = SessionService._compute_progress(recipients)
        assert progress.total == 5
        assert progress.signed == 2
        assert progress.viewed == 1
        assert progress.pending == 1
        assert progress.declined == 1

    def test_compute_progress_all_signed(self):
        recipients = [
            _make_recipient(status=RecipientStatus.SIGNED.value),
            _make_recipient(status=RecipientStatus.SIGNED.value),
        ]
        progress = SessionService._compute_progress(recipients)
        assert progress.total == 2
        assert progress.signed == 2
        assert progress.pending == 0
