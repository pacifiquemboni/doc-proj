"""
Unit tests for Sprint 2 — PDF page management.

Run with:
    pytest tests/test_pages.py -v

Covers:
  - PdfEngine   (open, validate, dimensions, to_bytes)
  - PageEngine  (rotate, delete, reorder, build_from_original)
  - ThumbnailEngine (path helpers, generate_sync, delete)
  - PageService (initialize_pages, list, rotate, delete, reorder, save)
"""

from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import UUID, uuid4

import fitz
import pytest

from app.core.exceptions import (
    CorruptedPDFException,
    EncryptedPDFException,
    InvalidPageNumberException,
    InvalidRotationException,
    ThumbnailGenerationFailureException,
)
from app.engines.pdf.page_engine import PageEngine
from app.engines.pdf.pdf_engine import PdfEngine
from app.engines.pdf.thumbnail_engine import ThumbnailEngine
from app.models.document import Document, DocumentStatus
from app.models.document_page import DocumentPage


# ─────────────────────────────────────────────────────────────────────────────
# Helpers shared across tests
# ─────────────────────────────────────────────────────────────────────────────

def _make_pdf_bytes(num_pages: int = 2) -> bytes:
    """Produce valid in-memory PDF bytes via PyMuPDF."""
    doc = fitz.open()
    for _ in range(num_pages):
        doc.new_page(width=612, height=792)
    data = doc.tobytes()
    doc.close()
    return data


def _open_doc(num_pages: int = 2) -> fitz.Document:
    return PdfEngine.open_from_bytes(_make_pdf_bytes(num_pages))


def _make_document(page_count: int = 2) -> Document:
    return Document(
        id=uuid4(),
        original_name="test.pdf",
        stored_name="stored.pdf",
        mime_type="application/pdf",
        file_size=1024,
        page_count=page_count,
        checksum="deadbeef" * 8,
        status=DocumentStatus.READY,
    )


def _make_page(
    document_id: UUID,
    page_number: int,
    original_index: int,
    rotation: int = 0,
    thumbnail_path: str | None = None,
) -> DocumentPage:
    return DocumentPage(
        id=uuid4(),
        document_id=document_id,
        original_page_index=original_index,
        page_number=page_number,
        page_width=612.0,
        page_height=792.0,
        rotation=rotation,
        is_deleted=False,
        thumbnail_path=thumbnail_path,
    )


# ─────────────────────────────────────────────────────────────────────────────
# PdfEngine
# ─────────────────────────────────────────────────────────────────────────────

class TestPdfEngine:

    def test_open_from_bytes_returns_document(self):
        doc = PdfEngine.open_from_bytes(_make_pdf_bytes(1))
        assert doc.page_count == 1
        doc.close()

    def test_open_from_bytes_multipage(self):
        doc = PdfEngine.open_from_bytes(_make_pdf_bytes(5))
        assert doc.page_count == 5
        doc.close()

    def test_open_from_bytes_raises_on_garbage(self):
        with pytest.raises(CorruptedPDFException):
            PdfEngine.open_from_bytes(b"not a pdf at all")

    def test_open_from_bytes_raises_on_empty_bytes(self):
        with pytest.raises(CorruptedPDFException):
            PdfEngine.open_from_bytes(b"")

    def test_get_page_dimensions_returns_correct_count(self):
        doc = _open_doc(3)
        dims = PdfEngine.get_page_dimensions(doc)
        doc.close()
        assert len(dims) == 3

    def test_get_page_dimensions_letter_size(self):
        doc = _open_doc(1)
        dims = PdfEngine.get_page_dimensions(doc)
        doc.close()
        w, h = dims[0]
        assert w == pytest.approx(612.0)
        assert h == pytest.approx(792.0)

    def test_get_page_rotation_default_is_zero(self):
        doc = _open_doc(1)
        rotation = PdfEngine.get_page_rotation(doc, 0)
        doc.close()
        assert rotation == 0

    def test_get_page_rotation_after_set(self):
        doc = _open_doc(1)
        doc[0].set_rotation(180)
        rotation = PdfEngine.get_page_rotation(doc, 0)
        doc.close()
        assert rotation == 180

    def test_to_bytes_produces_valid_pdf(self):
        doc = _open_doc(1)
        data = PdfEngine.to_bytes(doc)
        doc.close()
        assert data[:4] == b"%PDF"
        verify = fitz.open(stream=data, filetype="pdf")
        assert verify.page_count == 1
        verify.close()

    def test_open_from_path_reads_valid_pdf(self, tmp_path):
        pdf_file = tmp_path / "valid.pdf"
        pdf_file.write_bytes(_make_pdf_bytes(2))
        doc = PdfEngine.open_from_path(pdf_file)
        assert doc.page_count == 2
        doc.close()

    def test_open_from_path_raises_when_file_missing(self, tmp_path):
        from app.core.exceptions import StorageFailureException
        with pytest.raises(StorageFailureException):
            PdfEngine.open_from_path(tmp_path / "nope.pdf")

    def test_open_from_path_raises_on_non_pdf_file(self, tmp_path):
        bad_file = tmp_path / "bad.pdf"
        bad_file.write_bytes(b"not a pdf")
        with pytest.raises(CorruptedPDFException):
            PdfEngine.open_from_path(bad_file)


# ─────────────────────────────────────────────────────────────────────────────
# PageEngine
# ─────────────────────────────────────────────────────────────────────────────

class TestPageEngineRotate:

    def test_rotate_90_degrees(self):
        doc = _open_doc(1)
        result = PageEngine.rotate_page(doc, 0, 90)
        assert result[0].rotation == 90
        result.close()
        doc.close()

    def test_rotate_is_cumulative(self):
        doc = _open_doc(1)
        doc[0].set_rotation(90)
        result = PageEngine.rotate_page(doc, 0, 90)
        assert result[0].rotation == 180
        result.close()
        doc.close()

    def test_rotate_wraps_past_360(self):
        doc = _open_doc(1)
        doc[0].set_rotation(270)
        result = PageEngine.rotate_page(doc, 0, 90)
        assert result[0].rotation == 0
        result.close()
        doc.close()

    def test_rotate_only_affects_target_page(self):
        doc = _open_doc(3)
        result = PageEngine.rotate_page(doc, 1, 90)
        assert result[0].rotation == 0
        assert result[1].rotation == 90
        assert result[2].rotation == 0
        result.close()
        doc.close()

    def test_rotate_does_not_mutate_original(self):
        doc = _open_doc(1)
        original_rotation = doc[0].rotation
        result = PageEngine.rotate_page(doc, 0, 90)
        assert doc[0].rotation == original_rotation
        result.close()
        doc.close()

    def test_rotate_rejects_invalid_degrees(self):
        doc = _open_doc(1)
        with pytest.raises(InvalidRotationException):
            PageEngine.rotate_page(doc, 0, 45)
        doc.close()

    def test_rotate_rejects_negative_index(self):
        doc = _open_doc(2)
        with pytest.raises(InvalidPageNumberException):
            PageEngine.rotate_page(doc, -1, 90)
        doc.close()

    def test_rotate_rejects_out_of_range_index(self):
        doc = _open_doc(2)
        with pytest.raises(InvalidPageNumberException):
            PageEngine.rotate_page(doc, 99, 90)
        doc.close()


class TestPageEngineDelete:

    def test_delete_reduces_page_count(self):
        doc = _open_doc(3)
        result = PageEngine.delete_page(doc, 1)
        assert result.page_count == 2
        result.close()
        doc.close()

    def test_delete_first_page(self):
        doc = _open_doc(3)
        result = PageEngine.delete_page(doc, 0)
        assert result.page_count == 2
        result.close()
        doc.close()

    def test_delete_last_page_index(self):
        doc = _open_doc(3)
        result = PageEngine.delete_page(doc, 2)
        assert result.page_count == 2
        result.close()
        doc.close()

    def test_delete_refuses_single_page_doc(self):
        doc = _open_doc(1)
        with pytest.raises(InvalidPageNumberException):
            PageEngine.delete_page(doc, 0)
        doc.close()

    def test_delete_rejects_out_of_range_index(self):
        doc = _open_doc(2)
        with pytest.raises(InvalidPageNumberException):
            PageEngine.delete_page(doc, 10)
        doc.close()

    def test_delete_does_not_mutate_original(self):
        doc = _open_doc(3)
        PageEngine.delete_page(doc, 0)
        assert doc.page_count == 3
        doc.close()


class TestPageEngineReorder:

    def test_reorder_reverses_pages(self):
        doc = _open_doc(3)
        # Label pages by distinct widths so we can identify them after reorder
        for i in range(3):
            doc[i].set_mediabox(fitz.Rect(0, 0, 100 + i * 50, 200))

        result = PageEngine.reorder_pages(doc, [2, 1, 0])
        # Original page 2 (width=200) should now be first
        assert result[0].rect.width == pytest.approx(200.0)
        assert result[1].rect.width == pytest.approx(150.0)
        assert result[2].rect.width == pytest.approx(100.0)
        result.close()
        doc.close()

    def test_reorder_preserves_page_count(self):
        doc = _open_doc(4)
        result = PageEngine.reorder_pages(doc, [3, 2, 1, 0])
        assert result.page_count == 4
        result.close()
        doc.close()

    def test_reorder_rejects_missing_page(self):
        doc = _open_doc(3)
        with pytest.raises(InvalidPageNumberException):
            PageEngine.reorder_pages(doc, [0, 1, 5])
        doc.close()

    def test_reorder_rejects_duplicate_indices(self):
        doc = _open_doc(3)
        with pytest.raises(InvalidPageNumberException):
            PageEngine.reorder_pages(doc, [0, 0, 1])
        doc.close()

    def test_reorder_does_not_mutate_original(self):
        doc = _open_doc(3)
        PageEngine.reorder_pages(doc, [2, 1, 0])
        assert doc.page_count == 3
        doc.close()


class TestPageEngineBuildFromOriginal:

    def test_selects_subset_of_pages(self):
        doc = _open_doc(5)
        result = PageEngine.build_from_original(doc, [0, 2, 4], [0, 0, 0])
        assert result.page_count == 3
        result.close()
        doc.close()

    def test_applies_rotations(self):
        doc = _open_doc(3)
        result = PageEngine.build_from_original(doc, [0, 1, 2], [90, 180, 270])
        assert result[0].rotation == 90
        assert result[1].rotation == 180
        assert result[2].rotation == 270
        result.close()
        doc.close()

    def test_zero_rotation_pages_unaffected(self):
        doc = _open_doc(2)
        result = PageEngine.build_from_original(doc, [0, 1], [0, 0])
        assert result[0].rotation == 0
        assert result[1].rotation == 0
        result.close()
        doc.close()

    def test_raises_on_length_mismatch(self):
        doc = _open_doc(2)
        with pytest.raises(ValueError):
            PageEngine.build_from_original(doc, [0, 1], [90])
        doc.close()

    def test_raises_on_invalid_rotation(self):
        doc = _open_doc(2)
        with pytest.raises(InvalidRotationException):
            PageEngine.build_from_original(doc, [0, 1], [45, 90])
        doc.close()


# ─────────────────────────────────────────────────────────────────────────────
# ThumbnailEngine
# ─────────────────────────────────────────────────────────────────────────────

class TestThumbnailEngine:

    def test_thumbnail_dir_uses_first_8_chars_of_uuid(self, tmp_path):
        doc_id = UUID("12345678-abcd-0000-0000-000000000000")
        path = ThumbnailEngine.thumbnail_dir(tmp_path, doc_id)
        assert path.name == "12345678"
        assert path.exists()

    def test_thumbnail_dir_strips_hyphens(self, tmp_path):
        # UUID "abcdef01-..." becomes directory "abcdef01" (no hyphens)
        doc_id = UUID("abcdef01-0000-0000-0000-000000000000")
        path = ThumbnailEngine.thumbnail_dir(tmp_path, doc_id)
        assert path.name == "abcdef01"
        assert "-" not in path.name

    def test_thumbnail_path_has_png_extension(self, tmp_path):
        doc_id = UUID("12345678-abcd-0000-0000-000000000000")
        page_id = uuid4()
        path = ThumbnailEngine.thumbnail_path(tmp_path, doc_id, page_id)
        assert path.suffix == ".png"
        assert path.stem == str(page_id)

    def test_generate_sync_writes_file(self, tmp_path):
        doc = _open_doc(1)
        doc_id = uuid4()
        page_id = uuid4()
        out = ThumbnailEngine.generate_sync(
            doc=doc,
            page_index=0,
            storage_root=tmp_path,
            document_id=doc_id,
            page_uuid=page_id,
        )
        doc.close()
        assert out.exists()
        assert out.stat().st_size > 0

    def test_generate_sync_produces_png(self, tmp_path):
        doc = _open_doc(1)
        out = ThumbnailEngine.generate_sync(
            doc=doc,
            page_index=0,
            storage_root=tmp_path,
            document_id=uuid4(),
            page_uuid=uuid4(),
        )
        doc.close()
        # PNG magic bytes
        assert out.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"

    def test_generate_sync_raises_on_bad_index(self, tmp_path):
        doc = _open_doc(1)
        with pytest.raises(ThumbnailGenerationFailureException):
            ThumbnailEngine.generate_sync(
                doc=doc,
                page_index=99,
                storage_root=tmp_path,
                document_id=uuid4(),
                page_uuid=uuid4(),
            )
        doc.close()

    def test_generate_sync_respects_max_width(self, tmp_path):
        from app.core.constants import THUMBNAIL_MAX_WIDTH
        # Create a very wide page (landscape)
        doc = fitz.open()
        doc.new_page(width=2000, height=400)
        pdf_bytes = doc.tobytes()
        doc.close()

        wide_doc = PdfEngine.open_from_bytes(pdf_bytes)
        out = ThumbnailEngine.generate_sync(
            doc=wide_doc,
            page_index=0,
            storage_root=tmp_path,
            document_id=uuid4(),
            page_uuid=uuid4(),
        )
        wide_doc.close()

        pixmap = fitz.Pixmap(str(out))
        assert pixmap.width <= THUMBNAIL_MAX_WIDTH

    def test_delete_thumbnail_removes_file(self, tmp_path):
        f = tmp_path / "thumb.png"
        f.write_bytes(b"fake png data")
        ThumbnailEngine.delete_thumbnail(f)
        assert not f.exists()

    def test_delete_thumbnail_silent_on_missing_file(self, tmp_path):
        missing = tmp_path / "gone.png"
        ThumbnailEngine.delete_thumbnail(missing)  # must not raise

    @pytest.mark.asyncio
    async def test_generate_async_returns_path(self, tmp_path):
        doc = _open_doc(1)
        out = await ThumbnailEngine.generate(
            doc=doc,
            page_index=0,
            storage_root=tmp_path,
            document_id=uuid4(),
            page_uuid=uuid4(),
        )
        doc.close()
        assert out.exists()


# ─────────────────────────────────────────────────────────────────────────────
# PageService — unit tests with mocked DB and engines
# ─────────────────────────────────────────────────────────────────────────────

class TestPageServiceInitializePages:

    @pytest.mark.asyncio
    async def test_creates_one_record_per_page(self, tmp_path):
        from app.services.page_service import PageService

        service = PageService()
        mock_db = AsyncMock()
        doc = _make_document(2)
        pdf_bytes = _make_pdf_bytes(2)

        created: list[DocumentPage] = []

        async def fake_bulk_create(db, pages):
            for p in pages:
                p.id = uuid4()
            created.extend(pages)
            return pages

        with (
            patch("app.services.page_service._page_repo.bulk_create", side_effect=fake_bulk_create),
            patch("app.services.page_service._page_repo.update_thumbnail_path", AsyncMock()),
            patch(
                "app.services.page_service.ThumbnailEngine.generate",
                AsyncMock(return_value=tmp_path / "thumb.png"),
            ),
        ):
            await service.initialize_pages(mock_db, doc, pdf_bytes)

        assert len(created) == 2
        assert created[0].original_page_index == 0
        assert created[1].original_page_index == 1
        assert created[0].page_number == 1
        assert created[1].page_number == 2

    @pytest.mark.asyncio
    async def test_thumbnail_failure_is_non_fatal(self):
        from app.services.page_service import PageService

        service = PageService()
        mock_db = AsyncMock()
        doc = _make_document(1)
        pdf_bytes = _make_pdf_bytes(1)

        async def fake_bulk_create(db, pages):
            for p in pages:
                p.id = uuid4()
            return pages

        with (
            patch("app.services.page_service._page_repo.bulk_create", side_effect=fake_bulk_create),
            patch(
                "app.services.page_service.ThumbnailEngine.generate",
                AsyncMock(side_effect=ThumbnailGenerationFailureException("render failed")),
            ),
        ):
            await service.initialize_pages(mock_db, doc, pdf_bytes)  # must not raise

    @pytest.mark.asyncio
    async def test_raises_422_for_encrypted_pdf(self):
        from fastapi import HTTPException
        from app.services.page_service import PageService

        service = PageService()
        mock_db = AsyncMock()
        doc = _make_document(1)
        fake_bytes = b"fake"

        with patch(
            "app.services.page_service.PdfEngine.open_from_bytes",
            side_effect=EncryptedPDFException("encrypted"),
        ):
            with pytest.raises(HTTPException) as exc_info:
                await service.initialize_pages(mock_db, doc, fake_bytes)
            assert exc_info.value.status_code == 422


class TestPageServiceListPages:

    @pytest.mark.asyncio
    async def test_raises_404_for_unknown_document(self):
        from fastapi import HTTPException
        from app.services.page_service import PageService

        service = PageService()
        mock_db = AsyncMock()

        with patch("app.services.page_service._doc_repo.get_by_id", AsyncMock(return_value=None)):
            with pytest.raises(HTTPException) as exc_info:
                await service.list_pages(mock_db, uuid4())
            assert exc_info.value.status_code == 404

    @pytest.mark.asyncio
    async def test_returns_active_pages(self):
        from app.services.page_service import PageService

        service = PageService()
        mock_db = AsyncMock()
        doc_id = uuid4()
        doc = _make_document(2)
        pages = [_make_page(doc_id, 1, 0), _make_page(doc_id, 2, 1)]

        with (
            patch("app.services.page_service._doc_repo.get_by_id", AsyncMock(return_value=doc)),
            patch("app.services.page_service._page_repo.get_active_pages", AsyncMock(return_value=pages)),
        ):
            result = await service.list_pages(mock_db, doc_id)

        assert result == pages


class TestPageServiceRotatePage:

    @pytest.mark.asyncio
    async def test_raises_404_for_unknown_page(self):
        from fastapi import HTTPException
        from app.services.page_service import PageService

        service = PageService()
        mock_db = AsyncMock()
        doc = _make_document()

        with (
            patch("app.services.page_service._doc_repo.get_by_id", AsyncMock(return_value=doc)),
            patch("app.services.page_service._page_repo.get_by_page_number", AsyncMock(return_value=None)),
        ):
            with pytest.raises(HTTPException) as exc_info:
                await service.rotate_page(mock_db, uuid4(), 1, 90)
            assert exc_info.value.status_code == 404

    @pytest.mark.asyncio
    async def test_updates_rotation_in_db(self, tmp_path):
        from app.services.page_service import PageService

        service = PageService()
        mock_db = AsyncMock()
        doc_id = uuid4()
        doc = _make_document(2)
        page = _make_page(doc_id, 1, 0, rotation=0)
        pdf_data = _make_pdf_bytes(2)
        fake_thumb = tmp_path / "thumb.png"
        fake_thumb.write_bytes(b"fake")
        fake_pdf_path = tmp_path / "doc.pdf"
        fake_pdf_path.write_bytes(pdf_data)

        with (
            patch("app.services.page_service._doc_repo.get_by_id", AsyncMock(return_value=doc)),
            patch("app.services.page_service._page_repo.get_by_page_number", AsyncMock(return_value=page)),
            patch("app.services.page_service.document_path", return_value=fake_pdf_path),
            patch(
                "app.services.page_service.ThumbnailEngine.generate",
                AsyncMock(return_value=fake_thumb),
            ),
            patch("app.services.page_service._page_repo.update_rotation", AsyncMock()) as mock_update_rot,
            patch("app.services.page_service._page_repo.update_thumbnail_path", AsyncMock()),
        ):
            await service.rotate_page(mock_db, doc_id, 1, 90)

        mock_update_rot.assert_awaited_once_with(mock_db, page.id, 90)

    @pytest.mark.asyncio
    async def test_cumulative_rotation_stored_correctly(self, tmp_path):
        from app.services.page_service import PageService

        service = PageService()
        mock_db = AsyncMock()
        doc_id = uuid4()
        doc = _make_document(2)
        page = _make_page(doc_id, 1, 0, rotation=180)  # already at 180°
        pdf_data = _make_pdf_bytes(2)
        fake_pdf_path = tmp_path / "doc.pdf"
        fake_pdf_path.write_bytes(pdf_data)
        fake_thumb = tmp_path / "thumb.png"
        fake_thumb.write_bytes(b"fake")

        with (
            patch("app.services.page_service._doc_repo.get_by_id", AsyncMock(return_value=doc)),
            patch("app.services.page_service._page_repo.get_by_page_number", AsyncMock(return_value=page)),
            patch("app.services.page_service.document_path", return_value=fake_pdf_path),
            patch(
                "app.services.page_service.ThumbnailEngine.generate",
                AsyncMock(return_value=fake_thumb),
            ),
            patch("app.services.page_service._page_repo.update_rotation", AsyncMock()) as mock_update_rot,
            patch("app.services.page_service._page_repo.update_thumbnail_path", AsyncMock()),
        ):
            await service.rotate_page(mock_db, doc_id, 1, 90)

        # 180 + 90 = 270
        mock_update_rot.assert_awaited_once_with(mock_db, page.id, 270)


class TestPageServiceDeletePage:

    @pytest.mark.asyncio
    async def test_refuses_to_delete_last_page(self):
        from fastapi import HTTPException
        from app.services.page_service import PageService

        service = PageService()
        mock_db = AsyncMock()
        doc_id = uuid4()
        single_page = [_make_page(doc_id, 1, 0)]

        with patch(
            "app.services.page_service._page_repo.get_active_pages",
            AsyncMock(return_value=single_page),
        ):
            with pytest.raises(HTTPException) as exc_info:
                await service.delete_page(mock_db, doc_id, 1)
            assert exc_info.value.status_code == 422

    @pytest.mark.asyncio
    async def test_raises_404_for_unknown_page(self):
        from fastapi import HTTPException
        from app.services.page_service import PageService

        service = PageService()
        mock_db = AsyncMock()
        doc_id = uuid4()
        doc = _make_document(3)
        pages = [_make_page(doc_id, i + 1, i) for i in range(3)]

        with (
            patch("app.services.page_service._page_repo.get_active_pages", AsyncMock(return_value=pages)),
            patch("app.services.page_service._doc_repo.get_by_id", AsyncMock(return_value=doc)),
            patch("app.services.page_service._page_repo.get_by_page_number", AsyncMock(return_value=None)),
        ):
            with pytest.raises(HTTPException) as exc_info:
                await service.delete_page(mock_db, doc_id, 99)
            assert exc_info.value.status_code == 404

    @pytest.mark.asyncio
    async def test_soft_deletes_page_and_renumbers_remainder(self):
        from app.services.page_service import PageService

        service = PageService()
        mock_db = AsyncMock()
        doc_id = uuid4()
        doc = _make_document(3)
        pages = [_make_page(doc_id, i + 1, i) for i in range(3)]
        deleted_page = pages[1]  # page_number=2
        deleted_page.thumbnail_path = None

        with (
            patch("app.services.page_service._page_repo.get_active_pages", AsyncMock(return_value=pages)),
            patch("app.services.page_service._doc_repo.get_by_id", AsyncMock(return_value=doc)),
            patch("app.services.page_service._page_repo.get_by_page_number", AsyncMock(return_value=deleted_page)),
            patch("app.services.page_service._page_repo.soft_delete_page", AsyncMock()) as mock_soft_delete,
            patch("app.services.page_service._page_repo.renumber_pages", AsyncMock()) as mock_renumber,
        ):
            await service.delete_page(mock_db, doc_id, 2)

        mock_soft_delete.assert_awaited_once_with(mock_db, deleted_page.id)
        expected_remaining_ids = [pages[0].id, pages[2].id]
        mock_renumber.assert_awaited_once_with(mock_db, doc_id, expected_remaining_ids)

    @pytest.mark.asyncio
    async def test_deletes_thumbnail_file_if_present(self, tmp_path):
        from app.services.page_service import PageService

        service = PageService()
        mock_db = AsyncMock()
        doc_id = uuid4()
        doc = _make_document(2)

        thumb_file = tmp_path / "page.png"
        thumb_file.write_bytes(b"fake png")

        pages = [_make_page(doc_id, 1, 0), _make_page(doc_id, 2, 1)]
        page_to_delete = pages[0]
        page_to_delete.thumbnail_path = str(thumb_file)

        with (
            patch("app.services.page_service._page_repo.get_active_pages", AsyncMock(return_value=pages)),
            patch("app.services.page_service._doc_repo.get_by_id", AsyncMock(return_value=doc)),
            patch("app.services.page_service._page_repo.get_by_page_number", AsyncMock(return_value=page_to_delete)),
            patch("app.services.page_service._page_repo.soft_delete_page", AsyncMock()),
            patch("app.services.page_service._page_repo.renumber_pages", AsyncMock()),
        ):
            await service.delete_page(mock_db, doc_id, 1)

        assert not thumb_file.exists()


class TestPageServiceReorderPages:

    @pytest.mark.asyncio
    async def test_raises_422_for_invalid_permutation(self):
        from fastapi import HTTPException
        from app.services.page_service import PageService

        service = PageService()
        mock_db = AsyncMock()
        doc_id = uuid4()
        pages = [_make_page(doc_id, i + 1, i) for i in range(3)]

        with patch("app.services.page_service._page_repo.get_active_pages", AsyncMock(return_value=pages)):
            with pytest.raises(HTTPException) as exc_info:
                await service.reorder_pages(mock_db, doc_id, [1, 2, 99])
            assert exc_info.value.status_code == 422

    @pytest.mark.asyncio
    async def test_raises_422_for_duplicate_in_order(self):
        from fastapi import HTTPException
        from app.services.page_service import PageService

        service = PageService()
        mock_db = AsyncMock()
        doc_id = uuid4()
        pages = [_make_page(doc_id, i + 1, i) for i in range(3)]

        with patch("app.services.page_service._page_repo.get_active_pages", AsyncMock(return_value=pages)):
            with pytest.raises(HTTPException) as exc_info:
                await service.reorder_pages(mock_db, doc_id, [1, 1, 2])
            assert exc_info.value.status_code == 422

    @pytest.mark.asyncio
    async def test_renumbers_pages_in_new_order(self):
        from app.services.page_service import PageService

        service = PageService()
        mock_db = AsyncMock()
        doc_id = uuid4()
        # page_number 1,2,3 with original_page_index 0,1,2
        pages = [_make_page(doc_id, i + 1, i) for i in range(3)]

        with (
            patch(
                "app.services.page_service._page_repo.get_active_pages",
                AsyncMock(return_value=pages),
            ),
            patch("app.services.page_service._page_repo.renumber_pages", AsyncMock()) as mock_renumber,
        ):
            await service.reorder_pages(mock_db, doc_id, [3, 1, 2])

        # new_order=[3,1,2]: first→pages[2], second→pages[0], third→pages[1]
        expected_ids = [pages[2].id, pages[0].id, pages[1].id]
        mock_renumber.assert_awaited_once_with(mock_db, doc_id, expected_ids)


class TestPageServiceSaveDocument:

    @pytest.mark.asyncio
    async def test_raises_404_when_document_missing(self):
        from fastapi import HTTPException
        from app.services.page_service import PageService

        service = PageService()
        mock_db = AsyncMock()

        with patch("app.services.page_service._doc_repo.get_by_id", AsyncMock(return_value=None)):
            with pytest.raises(HTTPException) as exc_info:
                await service.save_document(mock_db, uuid4())
            assert exc_info.value.status_code == 404

    @pytest.mark.asyncio
    async def test_raises_422_when_no_active_pages(self):
        from fastapi import HTTPException
        from app.services.page_service import PageService

        service = PageService()
        mock_db = AsyncMock()
        doc = _make_document()

        with (
            patch("app.services.page_service._doc_repo.get_by_id", AsyncMock(return_value=doc)),
            patch("app.services.page_service._page_repo.get_active_pages", AsyncMock(return_value=[])),
        ):
            with pytest.raises(HTTPException) as exc_info:
                await service.save_document(mock_db, uuid4())
            assert exc_info.value.status_code == 422

    @pytest.mark.asyncio
    async def test_overwrites_pdf_and_rebuilds_pages(self, tmp_path):
        from app.services.page_service import PageService

        service = PageService()
        mock_db = AsyncMock()
        doc_id = uuid4()

        # Set up a real PDF on disk
        pdf_file = tmp_path / "stored.pdf"
        pdf_file.write_bytes(_make_pdf_bytes(3))

        doc = _make_document(3)
        doc.id = doc_id
        doc.stored_name = "stored.pdf"
        pages = [_make_page(doc_id, i + 1, i) for i in range(3)]

        with (
            patch("app.services.page_service._doc_repo.get_by_id", AsyncMock(return_value=doc)),
            patch("app.services.page_service._page_repo.get_active_pages", AsyncMock(return_value=pages)),
            patch("app.services.page_service.document_path", return_value=pdf_file),
            patch("app.services.page_service._page_repo.delete_all_for_document", AsyncMock()) as mock_delete_all,
            patch.object(service, "initialize_pages", AsyncMock()) as mock_init,
        ):
            await service.save_document(mock_db, doc_id)

        # PDF file must have been rewritten
        assert pdf_file.exists()
        assert pdf_file.stat().st_size > 0

        # Page records must be torn down and rebuilt
        mock_delete_all.assert_awaited_once_with(mock_db, doc_id)
        mock_init.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_updates_document_metadata_after_save(self, tmp_path):
        from app.services.page_service import PageService

        service = PageService()
        mock_db = AsyncMock()
        doc_id = uuid4()

        pdf_file = tmp_path / "stored.pdf"
        pdf_file.write_bytes(_make_pdf_bytes(2))

        doc = _make_document(3)  # page_count will be updated to 2
        doc.id = doc_id
        doc.stored_name = "stored.pdf"
        pages = [_make_page(doc_id, i + 1, i) for i in range(2)]

        with (
            patch("app.services.page_service._doc_repo.get_by_id", AsyncMock(return_value=doc)),
            patch("app.services.page_service._page_repo.get_active_pages", AsyncMock(return_value=pages)),
            patch("app.services.page_service.document_path", return_value=pdf_file),
            patch("app.services.page_service._page_repo.delete_all_for_document", AsyncMock()),
            patch.object(service, "initialize_pages", AsyncMock()),
        ):
            await service.save_document(mock_db, doc_id)

        assert doc.page_count == 2
        assert doc.file_size > 0
        assert doc.checksum != "deadbeef" * 8  # checksum must change
