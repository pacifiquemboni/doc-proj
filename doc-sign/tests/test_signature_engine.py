"""
Unit tests for Sprint 4 — Electronic Signature Engine.

Run with:
    pytest tests/test_signature_engine.py -v

Covers:
  - image_utils.validate_image_bytes
  - image_utils.remove_white_background
  - image_utils.render_typed_signature
  - image_utils.normalise_to_rgba_png
  - image_utils.secure_filename
  - SignatureEngine.pdf_rect_to_fitz (coordinate transform)
  - SignatureEngine.stamp_page (PDF stamping)
  - SignatureService business rules (apply_signature validation)
  - SignatureService.generate_signed_document (happy path + no-signatures guard)
"""

import io
import uuid
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import fitz
import pytest
from fastapi import HTTPException
from PIL import Image

from app.core.constants import WHITE_REMOVAL_THRESHOLD
from app.core.exceptions import InvalidImageException, SignatureStampingException
from app.engines.pdf.signature_engine import SignatureEngine
from app.models.signature import DocumentSignature, Signature, SignedDocument, SignatureType
from app.models.signature_field import FieldType
from app.schemas.signatures import ApplySignatureRequest, TypeSignatureRequest
from app.services.signature_service import SignatureService
from app.utils.image_utils import (
    normalise_to_rgba_png,
    remove_white_background,
    render_typed_signature,
    secure_filename,
    validate_image_bytes,
)


# ── Helpers ───────────────────────────────────────────────────────────────────

def _make_png_bytes(width: int = 100, height: int = 50, color=(255, 255, 255, 255)) -> bytes:
    """Create a minimal in-memory PNG for testing."""
    img = Image.new("RGBA", (width, height), color)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def _make_pdf_bytes(num_pages: int = 1, width: float = 612, height: float = 792) -> bytes:
    doc = fitz.open()
    for _ in range(num_pages):
        doc.new_page(width=width, height=height)
    data = doc.tobytes()
    doc.close()
    return data


def _make_signature(**overrides) -> MagicMock:
    s = MagicMock(spec=Signature)
    s.id = uuid.uuid4()
    s.signature_type = SignatureType.DRAWN.value
    s.image_path = "signatures/drawn/test.png"
    s.width = 200
    s.height = 60
    s.font_name = None
    s.signature_text = None
    for k, v in overrides.items():
        setattr(s, k, v)
    return s


def _make_document_signature(**overrides) -> MagicMock:
    ds = MagicMock(spec=DocumentSignature)
    ds.id = uuid.uuid4()
    ds.document_id = uuid.uuid4()
    ds.field_id = uuid.uuid4()
    ds.signature_id = uuid.uuid4()
    ds.page_number = 1
    ds.x = 100.0
    ds.y = 100.0
    ds.width = 180.0
    ds.height = 60.0
    ds.signature = _make_signature()
    for k, v in overrides.items():
        setattr(ds, k, v)
    return ds


@pytest.fixture
def service() -> SignatureService:
    return SignatureService()


@pytest.fixture
def db() -> AsyncMock:
    session = AsyncMock()
    session.commit = AsyncMock()
    session.refresh = AsyncMock()
    return session


# ── image_utils.validate_image_bytes ─────────────────────────────────────────

class TestValidateImageBytes:
    def test_valid_png_passes(self):
        data = _make_png_bytes()
        validate_image_bytes(data, max_bytes=10 * 1024 * 1024)

    def test_oversized_raises(self):
        data = _make_png_bytes()
        with pytest.raises(InvalidImageException, match="limit"):
            validate_image_bytes(data, max_bytes=10)  # absurdly small limit

    def test_corrupt_data_raises(self):
        with pytest.raises(InvalidImageException):
            validate_image_bytes(b"not an image at all", max_bytes=1024 * 1024)

    def test_empty_bytes_raises(self):
        with pytest.raises(InvalidImageException):
            validate_image_bytes(b"", max_bytes=1024 * 1024)


# ── image_utils.remove_white_background ──────────────────────────────────────

class TestRemoveWhiteBackground:
    def test_white_pixels_become_transparent(self):
        img = Image.new("RGBA", (10, 10), (255, 255, 255, 255))
        result = remove_white_background(img, threshold=WHITE_REMOVAL_THRESHOLD)
        pixels = list(result.getdata())
        assert all(a == 0 for _, _, _, a in pixels), "All white pixels should be transparent"

    def test_dark_pixels_are_preserved(self):
        img = Image.new("RGBA", (10, 10), (20, 20, 80, 255))
        result = remove_white_background(img, threshold=WHITE_REMOVAL_THRESHOLD)
        pixels = list(result.getdata())
        assert all(a == 255 for _, _, _, a in pixels), "Dark pixels should remain opaque"

    def test_mixed_image_preserves_dark_removes_white(self):
        img = Image.new("RGBA", (2, 1), (0, 0, 0, 0))
        img.putpixel((0, 0), (255, 255, 255, 255))  # white
        img.putpixel((1, 0), (30, 30, 80, 255))      # dark ink
        result = remove_white_background(img, threshold=WHITE_REMOVAL_THRESHOLD)
        _, _, _, a0 = result.getpixel((0, 0))
        _, _, _, a1 = result.getpixel((1, 0))
        assert a0 == 0, "White pixel should be transparent"
        assert a1 == 255, "Dark pixel should be opaque"

    def test_returns_rgba_image(self):
        img = Image.new("RGB", (5, 5), (200, 200, 200))
        result = remove_white_background(img)
        assert result.mode == "RGBA"


# ── image_utils.render_typed_signature ───────────────────────────────────────

class TestRenderTypedSignature:
    def test_returns_png_bytes(self):
        png = render_typed_signature("John Smith", "Pacifico")
        # Should be valid PNG
        img = Image.open(io.BytesIO(png))
        assert img.format == "PNG"

    def test_image_has_transparent_background(self):
        png = render_typed_signature("Test", "Pacifico")
        img = Image.open(io.BytesIO(png)).convert("RGBA")
        # Corner pixels should be transparent (no ink there)
        _, _, _, a = img.getpixel((0, 0))
        assert a == 0, "Background should be transparent"

    def test_image_is_non_empty(self):
        png = render_typed_signature("Hello", "Pacifico")
        img = Image.open(io.BytesIO(png))
        assert img.width > 0
        assert img.height > 0

    def test_different_text_produces_different_images(self):
        png1 = render_typed_signature("Alice", "Pacifico")
        png2 = render_typed_signature("Bob", "Pacifico")
        assert png1 != png2

    def test_empty_text_raises(self):
        # Pydantic guards this at the API boundary; but let's verify render handles it
        # An empty string renders nothing → getbbox() returns None → InvalidImageException
        with pytest.raises(InvalidImageException):
            render_typed_signature("", "Pacifico")


# ── image_utils.normalise_to_rgba_png ────────────────────────────────────────

class TestNormaliseToRgbaPng:
    def test_png_returns_png_bytes_and_dimensions(self):
        raw = _make_png_bytes(80, 40)
        png, w, h = normalise_to_rgba_png(raw, remove_background=False)
        assert w == 80
        assert h == 40
        img = Image.open(io.BytesIO(png))
        assert img.format == "PNG"
        assert img.mode == "RGBA"

    def test_jpeg_is_converted_to_png(self):
        img = Image.new("RGB", (50, 30), (100, 150, 200))
        buf = io.BytesIO()
        img.save(buf, format="JPEG")
        png, w, h = normalise_to_rgba_png(buf.getvalue(), remove_background=False)
        result = Image.open(io.BytesIO(png))
        assert result.format == "PNG"

    def test_with_background_removal(self):
        raw = _make_png_bytes(20, 20, color=(255, 255, 255, 255))
        png, w, h = normalise_to_rgba_png(raw, remove_background=True)
        result = Image.open(io.BytesIO(png)).convert("RGBA")
        pixels = list(result.getdata())
        assert all(a == 0 for _, _, _, a in pixels), "White pixels should be removed"

    def test_corrupt_bytes_raise(self):
        with pytest.raises(InvalidImageException):
            normalise_to_rgba_png(b"garbage data", remove_background=False)


# ── image_utils.secure_filename ───────────────────────────────────────────────

class TestSecureFilename:
    def test_returns_relative_path_with_uuid(self):
        path = secure_filename("signatures/drawn")
        assert path.startswith("signatures/drawn/")
        assert path.endswith(".png")

    def test_every_call_returns_unique_name(self):
        paths = {secure_filename("signatures/drawn") for _ in range(20)}
        assert len(paths) == 20, "All filenames should be unique"

    def test_no_path_traversal_characters(self):
        path = secure_filename("signatures/typed")
        assert ".." not in path
        assert "\\" not in path


# ── SignatureEngine.pdf_rect_to_fitz ─────────────────────────────────────────

class TestPdfRectToFitz:
    def test_bottom_left_field_on_letter_page(self):
        # Field at (0, 0, 180, 60) on a 612×792 page
        rect = SignatureEngine.pdf_rect_to_fitz(
            x=0, y=0, width=180, height=60, page_height=792
        )
        assert rect.x0 == 0.0
        assert rect.y0 == pytest.approx(732.0)   # 792 - 0 - 60
        assert rect.x1 == 180.0
        assert rect.y1 == pytest.approx(792.0)   # 792 - 0

    def test_top_right_corner_field(self):
        # Field at (432, 732, 180, 60) — near top-right of a 612×792 page
        rect = SignatureEngine.pdf_rect_to_fitz(
            x=432, y=732, width=180, height=60, page_height=792
        )
        assert rect.x0 == pytest.approx(432.0)
        assert rect.y0 == pytest.approx(0.0)      # 792 - 732 - 60
        assert rect.x1 == pytest.approx(612.0)
        assert rect.y1 == pytest.approx(60.0)     # 792 - 732

    def test_centre_of_page(self):
        rect = SignatureEngine.pdf_rect_to_fitz(
            x=216, y=366, width=180, height=60, page_height=792
        )
        assert rect.y0 == pytest.approx(366.0)   # 792 - 366 - 60
        assert rect.y1 == pytest.approx(426.0)   # 792 - 366

    def test_rect_dimensions_preserved(self):
        rect = SignatureEngine.pdf_rect_to_fitz(
            x=50, y=100, width=200, height=80, page_height=842
        )
        assert rect.width == pytest.approx(200.0)
        assert rect.height == pytest.approx(80.0)

    def test_non_zero_y_origin(self):
        # Sanity check: y in PDF space is distance from bottom.
        # For a 100pt-tall page, a field at y=40 with h=20 should occupy fitz y=[40,60].
        rect = SignatureEngine.pdf_rect_to_fitz(
            x=0, y=40, width=100, height=20, page_height=100
        )
        assert rect.y0 == pytest.approx(40.0)   # 100 - 40 - 20
        assert rect.y1 == pytest.approx(60.0)   # 100 - 40


# ── SignatureEngine.stamp_page ────────────────────────────────────────────────

class TestStampPage:
    def test_stamp_does_not_raise_for_valid_inputs(self):
        pdf_bytes = _make_pdf_bytes(width=612, height=792)
        doc = fitz.open(stream=pdf_bytes, filetype="pdf")
        page = doc[0]
        sig_png = _make_png_bytes(180, 60)

        # Should not raise
        SignatureEngine.stamp_page(
            page=page, x=100, y=100, width=180, height=60, image_bytes=sig_png
        )
        doc.close()

    def test_stamp_preserves_page_count(self):
        pdf_bytes = _make_pdf_bytes(num_pages=3)
        doc = fitz.open(stream=pdf_bytes, filetype="pdf")
        sig_png = _make_png_bytes()
        SignatureEngine.stamp_page(doc[0], 0, 0, 100, 50, sig_png)
        assert doc.page_count == 3
        doc.close()

    def test_stamp_invalid_image_raises(self):
        pdf_bytes = _make_pdf_bytes()
        doc = fitz.open(stream=pdf_bytes, filetype="pdf")
        with pytest.raises(SignatureStampingException):
            SignatureEngine.stamp_page(doc[0], 0, 0, 100, 50, b"not an image")
        doc.close()


# ── SignatureEngine.stamp_all ─────────────────────────────────────────────────

class TestStampAll:
    def test_stamp_all_returns_new_document(self, tmp_path):
        pdf_bytes = _make_pdf_bytes()
        original = fitz.open(stream=pdf_bytes, filetype="pdf")

        # Write a real PNG to tmp_path
        sig_path = tmp_path / "signatures" / "drawn" / "test.png"
        sig_path.parent.mkdir(parents=True)
        sig_path.write_bytes(_make_png_bytes(180, 60))

        ds = _make_document_signature(page_number=1, x=50, y=50, width=180, height=60)
        ds.signature.image_path = "signatures/drawn/test.png"

        signed = SignatureEngine.stamp_all(original, [ds], storage_root=tmp_path)

        assert signed is not original
        assert signed.page_count == 1
        original.close()
        signed.close()

    def test_stamp_all_does_not_mutate_original(self, tmp_path):
        pdf_bytes = _make_pdf_bytes(num_pages=2)
        original = fitz.open(stream=pdf_bytes, filetype="pdf")

        sig_path = tmp_path / "signatures" / "drawn" / "test.png"
        sig_path.parent.mkdir(parents=True)
        sig_path.write_bytes(_make_png_bytes())

        ds = _make_document_signature(page_number=1, x=0, y=0, width=100, height=50)
        ds.signature.image_path = "signatures/drawn/test.png"

        signed = SignatureEngine.stamp_all(original, [ds], storage_root=tmp_path)
        signed.close()

        # Structural integrity: original still has correct page count and dimensions
        assert original.page_count == 2
        assert original[0].rect.width == pytest.approx(612.0)
        assert original[0].rect.height == pytest.approx(792.0)
        original.close()

    def test_stamp_all_missing_image_raises(self, tmp_path):
        pdf_bytes = _make_pdf_bytes()
        original = fitz.open(stream=pdf_bytes, filetype="pdf")

        ds = _make_document_signature()
        ds.signature.image_path = "signatures/drawn/nonexistent.png"

        with pytest.raises(Exception):   # StorageFailureException
            SignatureEngine.stamp_all(original, [ds], storage_root=tmp_path)
        original.close()


# ── SignatureService business rules ───────────────────────────────────────────

class TestApplySignature:
    async def test_rejects_wrong_field_type(self, service, db):
        doc_id = uuid.uuid4()
        field_id = uuid.uuid4()
        sig_id = uuid.uuid4()

        field = MagicMock()
        field.field_type = FieldType.TEXT.value   # TEXT cannot be signed with image
        field.locked = False
        field.page_number = 1
        field.x, field.y, field.width, field.height = 0, 0, 100, 30

        with (
            patch.object(service, "_require_document", new=AsyncMock(return_value=MagicMock())),
            patch.object(service, "_require_field", new=AsyncMock(return_value=field)),
            patch.object(service, "_require_signature", new=AsyncMock(return_value=MagicMock())),
        ):
            with pytest.raises(HTTPException) as exc:
                await service.apply_signature(
                    db, doc_id, field_id, ApplySignatureRequest(signature_id=sig_id)
                )
            assert exc.value.status_code == 422

    async def test_rejects_already_signed_field(self, service, db):
        doc_id = uuid.uuid4()
        field_id = uuid.uuid4()
        sig_id = uuid.uuid4()

        field = MagicMock()
        field.field_type = FieldType.SIGNATURE.value
        field.locked = False

        existing_ds = MagicMock(spec=DocumentSignature)

        with (
            patch.object(service, "_require_document", new=AsyncMock(return_value=MagicMock())),
            patch.object(service, "_require_field", new=AsyncMock(return_value=field)),
            patch.object(service, "_require_signature", new=AsyncMock(return_value=MagicMock())),
            patch(
                "app.services.signature_service._sig_repo.get_document_signature_by_field",
                new=AsyncMock(return_value=existing_ds),
            ),
        ):
            with pytest.raises(HTTPException) as exc:
                await service.apply_signature(
                    db, doc_id, field_id, ApplySignatureRequest(signature_id=sig_id)
                )
            assert exc.value.status_code == 409

    async def test_accepts_signature_for_signature_field(self, service, db):
        doc_id = uuid.uuid4()
        field_id = uuid.uuid4()
        sig_id = uuid.uuid4()

        field = MagicMock()
        field.field_type = FieldType.SIGNATURE.value
        field.locked = False
        field.page_number = 1
        field.x, field.y, field.width, field.height = 100.0, 200.0, 180.0, 60.0

        created_ds = _make_document_signature()

        with (
            patch.object(service, "_require_document", new=AsyncMock(return_value=MagicMock())),
            patch.object(service, "_require_field", new=AsyncMock(return_value=field)),
            patch.object(service, "_require_signature", new=AsyncMock(return_value=MagicMock())),
            patch(
                "app.services.signature_service._sig_repo.get_document_signature_by_field",
                new=AsyncMock(return_value=None),
            ),
            patch(
                "app.services.signature_service._sig_repo.create_document_signature",
                new=AsyncMock(return_value=created_ds),
            ),
        ):
            result = await service.apply_signature(
                db, doc_id, field_id, ApplySignatureRequest(signature_id=sig_id)
            )
            assert result is created_ds

    async def test_accepts_signature_for_initial_field(self, service, db):
        doc_id = uuid.uuid4()
        field_id = uuid.uuid4()

        field = MagicMock()
        field.field_type = FieldType.INITIAL.value
        field.locked = False
        field.page_number = 2
        field.x, field.y, field.width, field.height = 50.0, 50.0, 80.0, 40.0

        created_ds = _make_document_signature()

        with (
            patch.object(service, "_require_document", new=AsyncMock(return_value=MagicMock())),
            patch.object(service, "_require_field", new=AsyncMock(return_value=field)),
            patch.object(service, "_require_signature", new=AsyncMock(return_value=MagicMock())),
            patch(
                "app.services.signature_service._sig_repo.get_document_signature_by_field",
                new=AsyncMock(return_value=None),
            ),
            patch(
                "app.services.signature_service._sig_repo.create_document_signature",
                new=AsyncMock(return_value=created_ds),
            ),
        ):
            result = await service.apply_signature(
                db, doc_id, field_id, ApplySignatureRequest(signature_id=uuid.uuid4())
            )
            assert result is created_ds


# ── SignatureService.generate_signed_document ─────────────────────────────────

class TestGenerateSignedDocument:
    async def test_raises_when_no_signatures_applied(self, service, db):
        with (
            patch.object(service, "_require_document", new=AsyncMock(return_value=MagicMock())),
            patch(
                "app.services.signature_service._sig_repo.get_applied_for_document",
                new=AsyncMock(return_value=[]),
            ),
        ):
            with pytest.raises(HTTPException) as exc:
                await service.generate_signed_document(db, uuid.uuid4())
            assert exc.value.status_code == 422
            assert "No signatures" in exc.value.detail

    async def test_generates_signed_pdf_and_persists_record(self, service, db, tmp_path):
        doc_id = uuid.uuid4()

        document = MagicMock()
        document.stored_name = "original.pdf"

        # Write a real PDF to tmp storage
        pdf_path = tmp_path / "documents" / "original.pdf"
        pdf_path.parent.mkdir(parents=True)
        pdf_path.write_bytes(_make_pdf_bytes())

        # Write a real PNG for the signature
        sig_image_path = tmp_path / "signatures" / "drawn" / "sig.png"
        sig_image_path.parent.mkdir(parents=True)
        sig_image_path.write_bytes(_make_png_bytes(180, 60))

        ds = _make_document_signature(page_number=1, x=100, y=100, width=180, height=60)
        ds.signature.image_path = "signatures/drawn/sig.png"

        created_sd = MagicMock(spec=SignedDocument)
        created_sd.id = uuid.uuid4()

        with (
            patch.object(service, "_require_document", new=AsyncMock(return_value=document)),
            patch(
                "app.services.signature_service._sig_repo.get_applied_for_document",
                new=AsyncMock(return_value=[ds]),
            ),
            patch(
                "app.services.signature_service._sig_repo.create_signed_document",
                new=AsyncMock(return_value=created_sd),
            ),
            patch("app.services.signature_service.settings") as mock_settings,
        ):
            mock_settings.STORAGE_ROOT = tmp_path

            result = await service.generate_signed_document(db, doc_id)
            assert result is created_sd
            db.commit.assert_called_once()
