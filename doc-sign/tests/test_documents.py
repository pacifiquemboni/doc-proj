"""
Unit tests for the Document Management module.

Install test dependencies first:
    pip install pytest pytest-asyncio httpx

Run with:
    pytest tests/test_documents.py -v
"""
import io
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

import pytest

from app.models.document import Document, DocumentStatus
from app.utils.file_utils import calculate_checksum, count_pdf_pages, generate_stored_name


# ---------------------------------------------------------------------------
# file_utils — pure / synchronous helpers
# ---------------------------------------------------------------------------

def _build_minimal_pdf() -> bytes:
    import fitz
    doc = fitz.open()
    doc.new_page(width=612, height=792)
    data = doc.tobytes()
    doc.close()
    return data


MINIMAL_PDF = _build_minimal_pdf()


def test_calculate_checksum_is_deterministic():
    a = calculate_checksum(b"hello")
    b = calculate_checksum(b"hello")
    assert a == b
    assert len(a) == 64


def test_calculate_checksum_differs_for_different_content():
    assert calculate_checksum(b"foo") != calculate_checksum(b"bar")


def test_generate_stored_name_preserves_extension():
    name = generate_stored_name("report.pdf")
    assert name.endswith(".pdf")
    assert len(name) > 4  # more than just the extension


def test_generate_stored_name_is_unique():
    assert generate_stored_name("a.pdf") != generate_stored_name("a.pdf")


def test_count_pdf_pages_single_page():
    count = count_pdf_pages(MINIMAL_PDF)
    assert count == 1


# ---------------------------------------------------------------------------
# file_utils — validation helpers
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_read_and_validate_pdf_rejects_non_pdf_mime():
    from fastapi import HTTPException

    from app.utils.file_utils import read_and_validate_pdf

    mock_file = MagicMock()
    mock_file.content_type = "image/png"
    mock_file.read = AsyncMock(return_value=b"not a pdf")

    with pytest.raises(HTTPException) as exc_info:
        await read_and_validate_pdf(mock_file)

    assert exc_info.value.status_code == 415


@pytest.mark.asyncio
async def test_read_and_validate_pdf_rejects_bad_magic_bytes():
    from fastapi import HTTPException

    from app.utils.file_utils import read_and_validate_pdf

    mock_file = MagicMock()
    mock_file.content_type = "application/pdf"
    mock_file.read = AsyncMock(return_value=b"not really a pdf")

    with pytest.raises(HTTPException) as exc_info:
        await read_and_validate_pdf(mock_file)

    assert exc_info.value.status_code == 422


def test_enforce_size_limit_passes_within_limit():
    from app.utils.file_utils import enforce_size_limit

    enforce_size_limit(b"x" * 100, max_bytes=200)  # should not raise


def test_enforce_size_limit_raises_over_limit():
    from fastapi import HTTPException

    from app.utils.file_utils import enforce_size_limit

    with pytest.raises(HTTPException) as exc_info:
        enforce_size_limit(b"x" * 201, max_bytes=200)

    assert exc_info.value.status_code == 413


# ---------------------------------------------------------------------------
# DocumentService — upload logic
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_upload_rejects_duplicate_checksum():
    """Service must raise 409 when the same file content already exists."""
    from fastapi import HTTPException

    from app.services.document_service import DocumentService

    service = DocumentService()
    mock_db = AsyncMock()

    existing_doc = Document(id=uuid4(), checksum="abc123")

    mock_file = MagicMock()
    mock_file.content_type = "application/pdf"
    mock_file.filename = "test.pdf"
    mock_file.read = AsyncMock(return_value=MINIMAL_PDF)

    with (
        patch("app.services.document_service.read_and_validate_pdf", AsyncMock(return_value=MINIMAL_PDF)),
        patch("app.services.document_service.enforce_size_limit"),
        patch("app.services.document_service.calculate_checksum", return_value="abc123"),
        patch(
            "app.services.document_service._repository.get_by_checksum",
            AsyncMock(return_value=existing_doc),
        ),
    ):
        with pytest.raises(HTTPException) as exc_info:
            await service.upload(mock_db, mock_file)

        assert exc_info.value.status_code == 409


@pytest.mark.asyncio
async def test_get_raises_404_for_missing_document():
    from fastapi import HTTPException

    from app.services.document_service import DocumentService

    service = DocumentService()
    mock_db = AsyncMock()

    with patch(
        "app.services.document_service._repository.get_by_id",
        AsyncMock(return_value=None),
    ):
        with pytest.raises(HTTPException) as exc_info:
            await service.get(mock_db, uuid4())

        assert exc_info.value.status_code == 404


@pytest.mark.asyncio
async def test_delete_raises_404_for_missing_document():
    from fastapi import HTTPException

    from app.services.document_service import DocumentService

    service = DocumentService()
    mock_db = AsyncMock()

    with patch(
        "app.services.document_service._repository.soft_delete",
        AsyncMock(return_value=None),
    ):
        with pytest.raises(HTTPException) as exc_info:
            await service.delete(mock_db, uuid4())

        assert exc_info.value.status_code == 404


# ---------------------------------------------------------------------------
# DocumentRepository — query shape
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_repository_soft_delete_returns_none_when_not_found():
    from app.repositories.document_repository import DocumentRepository

    repo = DocumentRepository()
    mock_db = AsyncMock()

    with patch.object(repo, "get_by_id", AsyncMock(return_value=None)):
        result = await repo.soft_delete(mock_db, uuid4())

    assert result is None
