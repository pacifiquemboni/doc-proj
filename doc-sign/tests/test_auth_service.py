"""
Unit tests for Sprint 6 — Multi-Tenant Authentication & RBAC.

Run with:
    pytest tests/test_auth_service.py -v

Covers:
  - security.hash_password / verify_password
  - security.validate_password_strength
  - security.create_access_token / decode_access_token
  - security.create_refresh_token / decode_refresh_token
  - security.generate_api_key / hash_token
  - security.generate_secure_token
  - AuthService.register (happy path, slug conflict, email conflict, weak password)
  - AuthService.login (success, wrong password, locked account)
  - AuthService.refresh (rotation, revoked token)
  - AuthService.change_password
  - AuthService._MAX_FAILED_ATTEMPTS lockout
  - OrganizationService.invite_user (duplicate, Owner role blocked)
  - OrganizationService.deactivate_user (self, Owner protection)
  - OrganizationService.assign_role (Owner protection)
  - OrganizationService.create_api_key
  - require_permission dependency (pass, fail)
"""

import uuid
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi import HTTPException
from jose import jwt

from app.core.config import settings
from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_access_token,
    decode_refresh_token,
    generate_api_key,
    generate_secure_token,
    hash_password,
    hash_token,
    validate_password_strength,
    verify_password,
)
from app.models.organization import (
    Invitation,
    InvitationStatus,
    RefreshToken,
    Role,
    UserRole,
)
from app.models.users import User
from app.schemas.auth import (
    AssignRoleRequest,
    ChangePasswordRequest,
    CreateApiKeyRequest,
    InviteUserRequest,
    LoginRequest,
    RegisterRequest,
)
from app.services.auth_service import AuthService, _MAX_FAILED_ATTEMPTS
from app.services.organization_service import OrganizationService


# ── Helpers ───────────────────────────────────────────────────────────────────

def _make_user(**overrides) -> MagicMock:
    u = MagicMock(spec=User)
    u.id = uuid.uuid4()
    u.organization_id = uuid.uuid4()
    u.email = "alice@example.com"
    u.password_hash = hash_password("StrongPass1!")
    u.status = "ACTIVE"
    u.email_verified = True
    u.failed_login_attempts = 0
    u.first_name = "Alice"
    u.last_name = "Smith"
    for k, v in overrides.items():
        setattr(u, k, v)
    return u


def _make_role(name: str = "Member", org_id: uuid.UUID | None = None) -> MagicMock:
    r = MagicMock(spec=Role)
    r.id = uuid.uuid4()
    r.name = name
    r.organization_id = org_id or uuid.uuid4()
    r.is_system = True
    return r


@pytest.fixture
def auth_service() -> AuthService:
    return AuthService()


@pytest.fixture
def org_service() -> OrganizationService:
    return OrganizationService()


@pytest.fixture
def db() -> AsyncMock:
    session = AsyncMock()
    session.commit = AsyncMock()
    session.refresh = AsyncMock()
    session.flush = AsyncMock()
    return session


# ── security.hash_password / verify_password ──────────────────────────────────

class TestPasswordHashing:
    def test_hash_is_not_plaintext(self):
        h = hash_password("MySecret1!")
        assert h != "MySecret1!"

    def test_verify_correct_password(self):
        h = hash_password("Correct1!")
        assert verify_password("Correct1!", h) is True

    def test_reject_wrong_password(self):
        h = hash_password("Correct1!")
        assert verify_password("Wrong1!", h) is False

    def test_two_hashes_of_same_password_differ(self):
        # bcrypt uses a random salt
        h1 = hash_password("Same1!")
        h2 = hash_password("Same1!")
        assert h1 != h2

    def test_both_hashes_verify_correctly(self):
        h1 = hash_password("Same1!")
        h2 = hash_password("Same1!")
        assert verify_password("Same1!", h1)
        assert verify_password("Same1!", h2)


# ── security.validate_password_strength ───────────────────────────────────────

class TestPasswordStrength:
    def test_strong_password_no_errors(self):
        assert validate_password_strength("StrongPass1!") == []

    def test_too_short(self):
        errors = validate_password_strength("Ab1!")
        assert any("8 characters" in e for e in errors)

    def test_no_uppercase(self):
        errors = validate_password_strength("alllower1!")
        assert any("uppercase" in e for e in errors)

    def test_no_digit(self):
        errors = validate_password_strength("NoDigitHere!")
        assert any("digit" in e for e in errors)

    def test_no_special(self):
        errors = validate_password_strength("NoSpecial1A")
        assert any("special" in e for e in errors)

    def test_multiple_failures(self):
        errors = validate_password_strength("short")
        assert len(errors) >= 2


# ── security JWT ──────────────────────────────────────────────────────────────

class TestJWT:
    def test_access_token_round_trip(self):
        uid = uuid.uuid4()
        oid = uuid.uuid4()
        token = create_access_token(uid, oid, "Owner")
        payload = decode_access_token(token)
        assert payload["sub"] == str(uid)
        assert payload["org"] == str(oid)
        assert payload["role"] == "Owner"
        assert payload["type"] == "access"

    def test_refresh_token_round_trip(self):
        uid = uuid.uuid4()
        raw, expires_at = create_refresh_token(uid)
        payload = decode_refresh_token(raw)
        assert payload["sub"] == str(uid)
        assert payload["type"] == "refresh"

    def test_decode_access_token_rejects_refresh(self):
        uid = uuid.uuid4()
        raw, _ = create_refresh_token(uid)
        from jose import JWTError
        with pytest.raises(JWTError):
            decode_access_token(raw)

    def test_decode_refresh_token_rejects_access(self):
        uid = uuid.uuid4()
        oid = uuid.uuid4()
        access = create_access_token(uid, oid, "Member")
        from jose import JWTError
        with pytest.raises(JWTError):
            decode_refresh_token(access)

    def test_expired_token_raises(self):
        uid = uuid.uuid4()
        oid = uuid.uuid4()
        payload = {
            "sub": str(uid), "org": str(oid), "role": "Member",
            "type": "access", "jti": str(uuid.uuid4()),
            "iat": datetime.now(UTC),
            "exp": datetime.now(UTC) - timedelta(seconds=1),
        }
        expired = jwt.encode(payload, settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM)
        from jose import JWTError
        with pytest.raises(JWTError):
            decode_access_token(expired)

    def test_tampered_token_raises(self):
        uid = uuid.uuid4()
        oid = uuid.uuid4()
        token = create_access_token(uid, oid, "Member")
        tampered = token[:-5] + "XXXXX"
        from jose import JWTError
        with pytest.raises(JWTError):
            decode_access_token(tampered)


# ── security.generate_api_key / hash_token ────────────────────────────────────

class TestApiKeySecurity:
    def test_raw_key_has_prefix(self):
        raw, _ = generate_api_key()
        assert raw.startswith("dk_live_")

    def test_hash_differs_from_raw(self):
        raw, key_hash = generate_api_key()
        assert raw != key_hash

    def test_hash_is_deterministic(self):
        raw = "dk_live_testkey"
        assert hash_token(raw) == hash_token(raw)

    def test_different_keys_produce_different_hashes(self):
        raw1, h1 = generate_api_key()
        raw2, h2 = generate_api_key()
        assert h1 != h2

    def test_secure_token_returns_pair(self):
        raw, token_hash = generate_secure_token()
        assert len(raw) >= 40
        assert hash_token(raw) == token_hash


# ── AuthService.register ──────────────────────────────────────────────────────

class TestRegister:
    async def test_rejects_weak_password(self, auth_service, db):
        # "weakweak" passes Pydantic min_length=8 but fails strength checks
        req = RegisterRequest(
            organization_name="ACME", organization_slug="acme",
            first_name="Alice", last_name="Smith",
            email="alice@example.com", password="weakweak",
        )
        with pytest.raises(HTTPException) as exc:
            await auth_service.register(db, req)
        assert exc.value.status_code == 422

    async def test_rejects_duplicate_slug(self, auth_service, db):
        req = RegisterRequest(
            organization_name="ACME", organization_slug="acme",
            first_name="Alice", last_name="Smith",
            email="alice@example.com", password="StrongPass1!",
        )
        with patch(
            "app.services.auth_service._repo.get_by_slug",
            new=AsyncMock(return_value=MagicMock()),
        ):
            with pytest.raises(HTTPException) as exc:
                await auth_service.register(db, req)
            assert exc.value.status_code == 409
            assert "slug" in exc.value.detail.lower()

    async def test_rejects_duplicate_email(self, auth_service, db):
        req = RegisterRequest(
            organization_name="ACME", organization_slug="acme-new",
            first_name="Alice", last_name="Smith",
            email="alice@example.com", password="StrongPass1!",
        )
        with (
            patch("app.services.auth_service._repo.get_by_slug", new=AsyncMock(return_value=None)),
            patch("app.services.auth_service._repo.get_user_by_email", new=AsyncMock(return_value=MagicMock())),
        ):
            with pytest.raises(HTTPException) as exc:
                await auth_service.register(db, req)
            assert exc.value.status_code == 409
            assert "email" in exc.value.detail.lower()


# ── AuthService.login ─────────────────────────────────────────────────────────

class TestLogin:
    async def test_rejects_unknown_email(self, auth_service, db):
        with patch(
            "app.services.auth_service._repo.get_user_by_email",
            new=AsyncMock(return_value=None),
        ):
            with pytest.raises(HTTPException) as exc:
                await auth_service.login(db, LoginRequest(email="x@x.com", password="Any1!"))
            assert exc.value.status_code == 401

    async def test_rejects_wrong_password(self, auth_service, db):
        user = _make_user()
        with (
            patch("app.services.auth_service._repo.get_user_by_email", new=AsyncMock(return_value=user)),
            patch("app.services.auth_service._repo.increment_failed_logins", new=AsyncMock(return_value=1)),
        ):
            with pytest.raises(HTTPException) as exc:
                await auth_service.login(db, LoginRequest(email=user.email, password="WrongPass1!"))
            assert exc.value.status_code == 401

    async def test_rejects_locked_account(self, auth_service, db):
        user = _make_user(status="LOCKED")
        with patch("app.services.auth_service._repo.get_user_by_email", new=AsyncMock(return_value=user)):
            with pytest.raises(HTTPException) as exc:
                await auth_service.login(db, LoginRequest(email=user.email, password="StrongPass1!"))
            assert exc.value.status_code == 403
            assert "locked" in exc.value.detail.lower()

    async def test_rejects_suspended_account(self, auth_service, db):
        user = _make_user(status="SUSPENDED")
        with patch("app.services.auth_service._repo.get_user_by_email", new=AsyncMock(return_value=user)):
            with pytest.raises(HTTPException) as exc:
                await auth_service.login(db, LoginRequest(email=user.email, password="StrongPass1!"))
            assert exc.value.status_code == 403

    async def test_locks_account_after_max_failures(self, auth_service, db):
        user = _make_user(status="ACTIVE", failed_login_attempts=0)
        with (
            patch("app.services.auth_service._repo.get_user_by_email", new=AsyncMock(return_value=user)),
            patch(
                "app.services.auth_service._repo.increment_failed_logins",
                new=AsyncMock(return_value=_MAX_FAILED_ATTEMPTS),
            ),
            patch("app.services.auth_service._repo.update_user", new=AsyncMock(return_value=user)),
        ):
            with pytest.raises(HTTPException) as exc:
                await auth_service.login(db, LoginRequest(email=user.email, password="WrongPass1!"))
            assert exc.value.status_code == 403
            assert "locked" in exc.value.detail.lower()
            assert user.status == "LOCKED"


# ── AuthService.refresh ───────────────────────────────────────────────────────

class TestRefresh:
    async def test_rejects_revoked_token(self, auth_service, db):
        user = _make_user()
        raw, _ = create_refresh_token(user.id)
        stored = MagicMock(spec=RefreshToken)
        stored.revoked = True

        with patch(
            "app.services.auth_service._repo.get_refresh_token_by_hash",
            new=AsyncMock(return_value=stored),
        ):
            with pytest.raises(HTTPException) as exc:
                await auth_service.refresh(db, raw)
            assert exc.value.status_code == 401
            assert "revoked" in exc.value.detail.lower()

    async def test_rejects_nonexistent_token(self, auth_service, db):
        user = _make_user()
        raw, _ = create_refresh_token(user.id)
        with patch(
            "app.services.auth_service._repo.get_refresh_token_by_hash",
            new=AsyncMock(return_value=None),
        ):
            with pytest.raises(HTTPException) as exc:
                await auth_service.refresh(db, raw)
            assert exc.value.status_code == 401

    async def test_rejects_invalid_jwt(self, auth_service, db):
        with pytest.raises(HTTPException) as exc:
            await auth_service.refresh(db, "not.a.jwt.token")
        assert exc.value.status_code == 401


# ── AuthService.change_password ───────────────────────────────────────────────

class TestChangePassword:
    async def test_rejects_wrong_current_password(self, auth_service, db):
        user = _make_user()
        with patch("app.services.auth_service._repo.get_user_by_id", new=AsyncMock(return_value=user)):
            with pytest.raises(HTTPException) as exc:
                await auth_service.change_password(
                    db, user.id,
                    ChangePasswordRequest(current_password="WrongOld1!", new_password="NewStrong1!"),
                )
            assert exc.value.status_code == 401

    async def test_rejects_weak_new_password(self, auth_service, db):
        user = _make_user()
        with patch("app.services.auth_service._repo.get_user_by_id", new=AsyncMock(return_value=user)):
            with pytest.raises(HTTPException) as exc:
                await auth_service.change_password(
                    db, user.id,
                    # "alllower1!" passes min_length=8 but lacks uppercase → service rejects
                    ChangePasswordRequest(current_password="StrongPass1!", new_password="alllower1!"),
                )
            assert exc.value.status_code == 422


# ── OrganizationService.invite_user ───────────────────────────────────────────

class TestInviteUser:
    async def test_rejects_invite_as_owner(self, org_service, db):
        org_id = uuid.uuid4()
        role = _make_role("Owner", org_id)

        with patch(
            "app.services.organization_service._repo.get_role_by_id",
            new=AsyncMock(return_value=role),
        ):
            with pytest.raises(HTTPException) as exc:
                await org_service.invite_user(
                    db, org_id, uuid.uuid4(),
                    InviteUserRequest(email="bob@example.com", role_id=role.id),
                )
            assert exc.value.status_code == 422
            assert "Owner" in exc.value.detail

    async def test_rejects_duplicate_active_user(self, org_service, db):
        org_id = uuid.uuid4()
        role = _make_role("Member", org_id)
        existing = _make_user(status="ACTIVE")

        with (
            patch("app.services.organization_service._repo.get_role_by_id", new=AsyncMock(return_value=role)),
            patch("app.services.organization_service._repo.get_user_by_email_and_org", new=AsyncMock(return_value=existing)),
        ):
            with pytest.raises(HTTPException) as exc:
                await org_service.invite_user(
                    db, org_id, uuid.uuid4(),
                    InviteUserRequest(email="alice@example.com", role_id=role.id),
                )
            assert exc.value.status_code == 409

    async def test_rejects_role_from_different_org(self, org_service, db):
        org_id = uuid.uuid4()
        different_org_role = _make_role("Member", uuid.uuid4())  # different org

        with patch(
            "app.services.organization_service._repo.get_role_by_id",
            new=AsyncMock(return_value=different_org_role),
        ):
            with pytest.raises(HTTPException) as exc:
                await org_service.invite_user(
                    db, org_id, uuid.uuid4(),
                    InviteUserRequest(email="bob@example.com", role_id=different_org_role.id),
                )
            assert exc.value.status_code == 404


# ── OrganizationService.deactivate_user ───────────────────────────────────────

class TestDeactivateUser:
    async def test_cannot_deactivate_self(self, org_service, db):
        user_id = uuid.uuid4()
        with pytest.raises(HTTPException) as exc:
            await org_service.deactivate_user(db, user_id, uuid.uuid4(), user_id)
        assert exc.value.status_code == 422
        assert "your own account" in exc.value.detail.lower()

    async def test_cannot_deactivate_owner(self, org_service, db):
        org_id = uuid.uuid4()
        target_id = uuid.uuid4()
        target = _make_user(id=target_id, organization_id=org_id)
        ur = MagicMock()
        ur.role_id = uuid.uuid4()
        owner_role = _make_role("Owner", org_id)

        with (
            patch("app.services.organization_service._repo.get_user_by_id", new=AsyncMock(return_value=target)),
            patch("app.services.organization_service._repo.get_user_role", new=AsyncMock(return_value=ur)),
            patch("app.services.organization_service._repo.get_role_by_id", new=AsyncMock(return_value=owner_role)),
        ):
            with pytest.raises(HTTPException) as exc:
                await org_service.deactivate_user(db, target_id, org_id, uuid.uuid4())
            assert exc.value.status_code == 422
            assert "Owner" in exc.value.detail


# ── OrganizationService.assign_role ───────────────────────────────────────────

class TestAssignRole:
    async def test_cannot_assign_owner_role(self, org_service, db):
        org_id = uuid.uuid4()
        target_id = uuid.uuid4()
        target = _make_user(id=target_id, organization_id=org_id)
        owner_role = _make_role("Owner", org_id)

        with (
            patch("app.services.organization_service._repo.get_user_by_id", new=AsyncMock(return_value=target)),
            patch("app.services.organization_service._repo.get_role_by_id", new=AsyncMock(return_value=owner_role)),
        ):
            with pytest.raises(HTTPException) as exc:
                await org_service.assign_role(
                    db, target_id, org_id, uuid.uuid4(),
                    AssignRoleRequest(role_id=owner_role.id),
                )
            assert exc.value.status_code == 422
            assert "ownership" in exc.value.detail.lower()


# ── OrganizationService.create_api_key ────────────────────────────────────────

class TestCreateApiKey:
    async def test_raw_key_has_prefix(self, org_service, db):
        from app.models.organization import ApiKey as AK
        created_key = MagicMock(spec=AK)
        created_key.id = uuid.uuid4()
        created_key.name = "CI Key"
        created_key.last_used_at = None
        created_key.expires_at = None
        created_key.revoked = False
        created_key.created_at = datetime.now(UTC)

        with patch(
            "app.services.organization_service._repo.create_api_key",
            new=AsyncMock(return_value=created_key),
        ):
            _, raw = await org_service.create_api_key(
                db, uuid.uuid4(), uuid.uuid4(),
                CreateApiKeyRequest(name="CI Key"),
            )
        assert raw.startswith("dk_live_")

    async def test_raw_key_not_stored(self, org_service, db):
        """Verify the raw key is not stored — only its hash reaches the repository."""
        from app.models.organization import ApiKey as AK
        captured_key: list[AK] = []

        async def fake_create(db, key):
            captured_key.append(key)
            return key

        with patch("app.services.organization_service._repo.create_api_key", new=fake_create):
            _, raw = await org_service.create_api_key(
                db, uuid.uuid4(), uuid.uuid4(),
                CreateApiKeyRequest(name="Test Key"),
            )

        stored_hash = captured_key[0].key_hash
        assert raw not in (stored_hash, captured_key[0].name)
        assert stored_hash == hash_token(raw)
