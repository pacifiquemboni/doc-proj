"""
Unit tests for Sprint 3 — Signature Field Designer.

Run with:
    pytest tests/test_field_service.py -v

Covers:
  - FieldService._validate_bounds   (pure, no DB)
  - FieldService.create_field
  - FieldService.move_field
  - FieldService.resize_field
  - FieldService.delete_field
  - FieldService.duplicate_field
  - Lock / unlock business rules
  - Boundary and coordinate validation
"""

from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

import pytest
from fastapi import HTTPException
from pydantic import ValidationError

from app.models.document_page import DocumentPage
from app.models.signature_field import FieldType, SignatureField
from app.schemas.fields import CreateFieldRequest, MoveFieldRequest, ResizeFieldRequest
from app.services.field_service import FieldService


# ── Helpers ───────────────────────────────────────────────────────────────────

def _make_page(width: float = 612.0, height: float = 792.0) -> MagicMock:
    p = MagicMock(spec=DocumentPage)
    p.page_width = width
    p.page_height = height
    p.page_number = 1
    p.is_deleted = False
    return p


def _make_field(**overrides) -> MagicMock:
    f = MagicMock(spec=SignatureField)
    f.id = uuid4()
    f.document_id = uuid4()
    f.page_number = 1
    f.field_type = FieldType.SIGNATURE.value
    f.x = 100.0
    f.y = 100.0
    f.width = 180.0
    f.height = 60.0
    f.rotation = 0.0
    f.label = "Signature"
    f.placeholder = None
    f.required = True
    f.locked = False
    f.visible = True
    f.z_index = 0
    f.recipient_id = None
    for k, v in overrides.items():
        setattr(f, k, v)
    return f


@pytest.fixture
def service() -> FieldService:
    return FieldService()


@pytest.fixture
def db() -> AsyncMock:
    session = AsyncMock()
    session.commit = AsyncMock()
    session.refresh = AsyncMock()
    return session


# ── _validate_bounds (pure, synchronous) ─────────────────────────────────────

class TestValidateBounds:
    def test_valid_field_passes(self, service):
        service._validate_bounds(
            x=100, y=100, width=180, height=60,
            page_width=612, page_height=792,
        )

    def test_field_at_exact_page_boundary_passes(self, service):
        # x=0, width=612 fills the full page width — must be accepted
        service._validate_bounds(
            x=0, y=0, width=612, height=792,
            page_width=612, page_height=792,
        )

    def test_negative_x_rejected(self, service):
        with pytest.raises(HTTPException) as exc:
            service._validate_bounds(
                x=-1, y=0, width=100, height=50,
                page_width=612, page_height=792,
            )
        assert exc.value.status_code == 422
        assert "x" in str(exc.value.detail)

    def test_negative_y_rejected(self, service):
        with pytest.raises(HTTPException) as exc:
            service._validate_bounds(
                x=0, y=-5, width=100, height=50,
                page_width=612, page_height=792,
            )
        assert exc.value.status_code == 422
        assert "y" in str(exc.value.detail)

    def test_zero_width_rejected(self, service):
        with pytest.raises(HTTPException) as exc:
            service._validate_bounds(
                x=0, y=0, width=0, height=50,
                page_width=612, page_height=792,
            )
        assert exc.value.status_code == 422
        assert "width" in str(exc.value.detail)

    def test_zero_height_rejected(self, service):
        with pytest.raises(HTTPException) as exc:
            service._validate_bounds(
                x=0, y=0, width=100, height=0,
                page_width=612, page_height=792,
            )
        assert exc.value.status_code == 422
        assert "height" in str(exc.value.detail)

    def test_overflow_right_edge_rejected(self, service):
        with pytest.raises(HTTPException) as exc:
            service._validate_bounds(
                x=500, y=0, width=200, height=50,  # 500+200=700 > 612
                page_width=612, page_height=792,
            )
        assert exc.value.status_code == 422
        assert "right edge" in str(exc.value.detail)

    def test_overflow_top_edge_rejected(self, service):
        with pytest.raises(HTTPException) as exc:
            service._validate_bounds(
                x=0, y=750, width=100, height=100,  # 750+100=850 > 792
                page_width=612, page_height=792,
            )
        assert exc.value.status_code == 422
        assert "top edge" in str(exc.value.detail)

    def test_multiple_violations_returns_list(self, service):
        with pytest.raises(HTTPException) as exc:
            service._validate_bounds(
                x=-1, y=-1, width=100, height=50,
                page_width=612, page_height=792,
            )
        assert exc.value.status_code == 422
        # Multiple errors → detail is a list
        assert isinstance(exc.value.detail, list)
        assert len(exc.value.detail) == 2


# ── Pydantic request validation ───────────────────────────────────────────────

class TestCreateFieldRequestSchema:
    def test_valid_request_accepted(self):
        req = CreateFieldRequest(
            field_type=FieldType.SIGNATURE,
            page_number=1,
            x=100, y=100, width=180, height=60,
        )
        assert req.field_type == FieldType.SIGNATURE

    def test_negative_x_rejected_by_pydantic(self):
        with pytest.raises(ValidationError):
            CreateFieldRequest(
                field_type=FieldType.SIGNATURE,
                page_number=1,
                x=-10, y=100, width=180, height=60,
            )

    def test_zero_width_rejected_by_pydantic(self):
        with pytest.raises(ValidationError):
            CreateFieldRequest(
                field_type=FieldType.SIGNATURE,
                page_number=1,
                x=100, y=100, width=0, height=60,
            )

    def test_zero_height_rejected_by_pydantic(self):
        with pytest.raises(ValidationError):
            CreateFieldRequest(
                field_type=FieldType.SIGNATURE,
                page_number=1,
                x=100, y=100, width=180, height=0,
            )

    def test_page_number_zero_rejected_by_pydantic(self):
        with pytest.raises(ValidationError):
            CreateFieldRequest(
                field_type=FieldType.SIGNATURE,
                page_number=0,
                x=100, y=100, width=180, height=60,
            )

    def test_all_field_types_accepted(self):
        for ft in FieldType:
            req = CreateFieldRequest(
                field_type=ft,
                page_number=1,
                x=10, y=10, width=50, height=20,
            )
            assert req.field_type == ft


# ── create_field ──────────────────────────────────────────────────────────────

class TestCreateField:
    async def test_creates_field_within_bounds(self, service, db):
        doc_id = uuid4()
        req = CreateFieldRequest(
            field_type=FieldType.SIGNATURE,
            page_number=1,
            x=100, y=100, width=180, height=60,
            label="Client Signature",
            required=True,
        )
        mock_field = _make_field()
        with (
            patch.object(service, "_require_document", new=AsyncMock(return_value=MagicMock())),
            patch.object(service, "_require_page", new=AsyncMock(return_value=_make_page())),
            patch("app.services.field_service._field_repo.create", new=AsyncMock(return_value=mock_field)),
        ):
            result = await service.create_field(db, doc_id, req)
            assert result is mock_field
            db.commit.assert_called_once()

    async def test_rejects_field_outside_right_edge(self, service, db):
        doc_id = uuid4()
        req = CreateFieldRequest(
            field_type=FieldType.SIGNATURE,
            page_number=1,
            x=500, y=100, width=200, height=60,  # 500+200=700 > 612
        )
        with (
            patch.object(service, "_require_document", new=AsyncMock(return_value=MagicMock())),
            patch.object(service, "_require_page", new=AsyncMock(return_value=_make_page(width=612))),
        ):
            with pytest.raises(HTTPException) as exc:
                await service.create_field(db, doc_id, req)
            assert exc.value.status_code == 422

    async def test_rejects_field_outside_top_edge(self, service, db):
        doc_id = uuid4()
        req = CreateFieldRequest(
            field_type=FieldType.SIGNATURE,
            page_number=1,
            x=100, y=750, width=180, height=100,  # 750+100=850 > 792
        )
        with (
            patch.object(service, "_require_document", new=AsyncMock(return_value=MagicMock())),
            patch.object(service, "_require_page", new=AsyncMock(return_value=_make_page(height=792))),
        ):
            with pytest.raises(HTTPException) as exc:
                await service.create_field(db, doc_id, req)
            assert exc.value.status_code == 422

    async def test_404_when_document_not_found(self, service, db):
        with patch.object(
            service, "_require_document",
            new=AsyncMock(side_effect=HTTPException(status_code=404, detail="Document not found.")),
        ):
            req = CreateFieldRequest(
                field_type=FieldType.TEXT, page_number=1,
                x=0, y=0, width=100, height=30,
            )
            with pytest.raises(HTTPException) as exc:
                await service.create_field(db, uuid4(), req)
            assert exc.value.status_code == 404

    async def test_404_when_page_not_found(self, service, db):
        with (
            patch.object(service, "_require_document", new=AsyncMock(return_value=MagicMock())),
            patch.object(
                service, "_require_page",
                new=AsyncMock(side_effect=HTTPException(status_code=404, detail="Page not found.")),
            ),
        ):
            req = CreateFieldRequest(
                field_type=FieldType.TEXT, page_number=99,
                x=0, y=0, width=100, height=30,
            )
            with pytest.raises(HTTPException) as exc:
                await service.create_field(db, uuid4(), req)
            assert exc.value.status_code == 404


# ── move_field ────────────────────────────────────────────────────────────────

class TestMoveField:
    async def test_moves_field_to_valid_position(self, service, db):
        field = _make_field(x=100, y=100, width=180, height=60)
        with (
            patch.object(service, "_require_field", new=AsyncMock(return_value=field)),
            patch.object(service, "_require_page", new=AsyncMock(return_value=_make_page())),
            patch("app.services.field_service._field_repo.update", new=AsyncMock(return_value=field)),
        ):
            await service.move_field(db, field.id, MoveFieldRequest(x=200, y=300))

        assert field.x == 200.0
        assert field.y == 300.0
        db.commit.assert_called_once()

    async def test_rejects_move_of_locked_field(self, service, db):
        field = _make_field(locked=True)
        with patch.object(service, "_require_field", new=AsyncMock(return_value=field)):
            with pytest.raises(HTTPException) as exc:
                await service.move_field(db, field.id, MoveFieldRequest(x=200, y=300))
            assert exc.value.status_code == 422
            assert "locked" in exc.value.detail.lower()

    async def test_rejects_move_outside_page(self, service, db):
        field = _make_field(x=100, y=100, width=180, height=60)
        with (
            patch.object(service, "_require_field", new=AsyncMock(return_value=field)),
            patch.object(service, "_require_page", new=AsyncMock(return_value=_make_page(width=612, height=792))),
        ):
            with pytest.raises(HTTPException) as exc:
                # x=500 + width=180 = 680 > 612
                await service.move_field(db, field.id, MoveFieldRequest(x=500, y=100))
            assert exc.value.status_code == 422


# ── resize_field ──────────────────────────────────────────────────────────────

class TestResizeField:
    async def test_resizes_field_within_page(self, service, db):
        field = _make_field(x=100, y=100, width=180, height=60)
        with (
            patch.object(service, "_require_field", new=AsyncMock(return_value=field)),
            patch.object(service, "_require_page", new=AsyncMock(return_value=_make_page())),
            patch("app.services.field_service._field_repo.update", new=AsyncMock(return_value=field)),
        ):
            await service.resize_field(db, field.id, ResizeFieldRequest(width=200, height=80))

        assert field.width == 200.0
        assert field.height == 80.0
        db.commit.assert_called_once()

    async def test_rejects_resize_of_locked_field(self, service, db):
        field = _make_field(locked=True)
        with patch.object(service, "_require_field", new=AsyncMock(return_value=field)):
            with pytest.raises(HTTPException) as exc:
                await service.resize_field(db, field.id, ResizeFieldRequest(width=200, height=80))
            assert exc.value.status_code == 422
            assert "locked" in exc.value.detail.lower()

    async def test_rejects_resize_that_overflows_page(self, service, db):
        field = _make_field(x=100, y=100, width=180, height=60)
        with (
            patch.object(service, "_require_field", new=AsyncMock(return_value=field)),
            patch.object(service, "_require_page", new=AsyncMock(return_value=_make_page(width=612, height=792))),
        ):
            with pytest.raises(HTTPException) as exc:
                # x=100 + width=600 = 700 > 612
                await service.resize_field(db, field.id, ResizeFieldRequest(width=600, height=60))
            assert exc.value.status_code == 422


# ── delete_field ──────────────────────────────────────────────────────────────

class TestDeleteField:
    async def test_deletes_unlocked_field(self, service, db):
        field = _make_field(locked=False)
        with (
            patch.object(service, "_require_field", new=AsyncMock(return_value=field)),
            patch("app.services.field_service._field_repo.delete", new=AsyncMock()) as mock_delete,
        ):
            await service.delete_field(db, field.id)
            mock_delete.assert_called_once_with(db, field)
            db.commit.assert_called_once()

    async def test_rejects_delete_of_locked_field(self, service, db):
        field = _make_field(locked=True)
        with patch.object(service, "_require_field", new=AsyncMock(return_value=field)):
            with pytest.raises(HTTPException) as exc:
                await service.delete_field(db, field.id)
            assert exc.value.status_code == 422
            assert "locked" in exc.value.detail.lower()


# ── duplicate_field ───────────────────────────────────────────────────────────

class TestDuplicateField:
    async def test_duplicate_offsets_by_10_points(self, service, db):
        field = _make_field(x=100.0, y=100.0, width=180.0, height=60.0, z_index=0)
        page = _make_page(width=612, height=792)
        created_copy = _make_field(x=110.0, y=110.0, locked=False, z_index=1)

        with (
            patch.object(service, "_require_field", new=AsyncMock(return_value=field)),
            patch.object(service, "_require_page", new=AsyncMock(return_value=page)),
            patch("app.services.field_service._field_repo.create", new=AsyncMock(return_value=created_copy)) as mock_create,
        ):
            result = await service.duplicate_field(db, field.id)

        call_field: SignatureField = mock_create.call_args[0][1]
        assert call_field.x == 110.0   # 100 + 10
        assert call_field.y == 110.0   # 100 + 10
        assert call_field.locked is False
        assert call_field.z_index == 1  # source z_index + 1

    async def test_duplicate_clamps_x_when_near_right_edge(self, service, db):
        # 440 + 180 = 620 > 612, so offset right would push outside
        field = _make_field(x=440.0, y=100.0, width=180.0, height=60.0)
        page = _make_page(width=612, height=792)
        created_copy = _make_field()

        with (
            patch.object(service, "_require_field", new=AsyncMock(return_value=field)),
            patch.object(service, "_require_page", new=AsyncMock(return_value=page)),
            patch("app.services.field_service._field_repo.create", new=AsyncMock(return_value=created_copy)) as mock_create,
        ):
            await service.duplicate_field(db, field.id)

        call_field: SignatureField = mock_create.call_args[0][1]
        # (440 + 10) + 180 = 630 > 612 → fall back to 440 - 10 = 430
        assert call_field.x == 430.0

    async def test_duplicate_clamps_y_when_near_top_edge(self, service, db):
        # 740 + 60 = 800 > 792, so offset up would push outside
        field = _make_field(x=100.0, y=740.0, width=180.0, height=60.0)
        page = _make_page(width=612, height=792)
        created_copy = _make_field()

        with (
            patch.object(service, "_require_field", new=AsyncMock(return_value=field)),
            patch.object(service, "_require_page", new=AsyncMock(return_value=page)),
            patch("app.services.field_service._field_repo.create", new=AsyncMock(return_value=created_copy)) as mock_create,
        ):
            await service.duplicate_field(db, field.id)

        call_field: SignatureField = mock_create.call_args[0][1]
        # (740 + 10) + 60 = 810 > 792 → fall back to 740 - 10 = 730
        assert call_field.y == 730.0

    async def test_duplicate_copies_all_appearance_fields(self, service, db):
        source_id = uuid4()
        field = _make_field(
            label="Sign here", placeholder="Signature",
            required=True, visible=True, rotation=45.0,
            field_type=FieldType.INITIAL.value,
        )
        page = _make_page()
        created_copy = _make_field()

        with (
            patch.object(service, "_require_field", new=AsyncMock(return_value=field)),
            patch.object(service, "_require_page", new=AsyncMock(return_value=page)),
            patch("app.services.field_service._field_repo.create", new=AsyncMock(return_value=created_copy)) as mock_create,
        ):
            await service.duplicate_field(db, source_id)

        call_field: SignatureField = mock_create.call_args[0][1]
        assert call_field.label == "Sign here"
        assert call_field.placeholder == "Signature"
        assert call_field.required is True
        assert call_field.visible is True
        assert call_field.rotation == 45.0
        assert call_field.field_type == FieldType.INITIAL.value
        assert call_field.locked is False  # never copied from source


# ── lock / unlock ─────────────────────────────────────────────────────────────

class TestLockUnlock:
    async def test_lock_sets_locked_true(self, service, db):
        field = _make_field(locked=False)
        with (
            patch.object(service, "_require_field", new=AsyncMock(return_value=field)),
            patch("app.services.field_service._field_repo.update", new=AsyncMock(return_value=field)),
        ):
            await service.lock_field(db, field.id)
        assert field.locked is True

    async def test_unlock_sets_locked_false(self, service, db):
        field = _make_field(locked=True)
        with (
            patch.object(service, "_require_field", new=AsyncMock(return_value=field)),
            patch("app.services.field_service._field_repo.update", new=AsyncMock(return_value=field)),
        ):
            await service.unlock_field(db, field.id)
        assert field.locked is False

    async def test_locked_field_can_be_unlocked(self, service, db):
        field = _make_field(locked=True)
        with (
            patch.object(service, "_require_field", new=AsyncMock(return_value=field)),
            patch("app.services.field_service._field_repo.update", new=AsyncMock(return_value=field)),
        ):
            # unlock should NOT raise even though the field is locked
            await service.unlock_field(db, field.id)
        assert field.locked is False

    async def test_locked_field_cannot_be_moved(self, service, db):
        field = _make_field(locked=True)
        with patch.object(service, "_require_field", new=AsyncMock(return_value=field)):
            with pytest.raises(HTTPException) as exc:
                await service.move_field(db, field.id, MoveFieldRequest(x=0, y=0))
            assert exc.value.status_code == 422

    async def test_locked_field_cannot_be_resized(self, service, db):
        field = _make_field(locked=True)
        with patch.object(service, "_require_field", new=AsyncMock(return_value=field)):
            with pytest.raises(HTTPException) as exc:
                await service.resize_field(db, field.id, ResizeFieldRequest(width=100, height=50))
            assert exc.value.status_code == 422

    async def test_locked_field_cannot_be_deleted(self, service, db):
        field = _make_field(locked=True)
        with patch.object(service, "_require_field", new=AsyncMock(return_value=field)):
            with pytest.raises(HTTPException) as exc:
                await service.delete_field(db, field.id)
            assert exc.value.status_code == 422
