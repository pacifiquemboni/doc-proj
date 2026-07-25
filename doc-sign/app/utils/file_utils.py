import asyncio
import hashlib
import uuid
from pathlib import Path

from fastapi import HTTPException, UploadFile, status

ALLOWED_MIME_TYPES = {"application/pdf"}
PDF_MAGIC_BYTES = b"%PDF"


async def read_and_validate_pdf(file: UploadFile) -> bytes:
    """Read upload, enforce MIME type, and verify PDF magic bytes."""
    if file.content_type not in ALLOWED_MIME_TYPES:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail="Only PDF files are accepted.",
        )

    content = await file.read()

    if not content.startswith(PDF_MAGIC_BYTES):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="File does not appear to be a valid PDF.",
        )

    return content


def enforce_size_limit(content: bytes, max_bytes: int) -> None:
    """Raise 413 if content exceeds the configured size limit."""
    if len(content) > max_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"File exceeds the {max_bytes // (1024 * 1024)} MB upload limit.",
        )


def generate_stored_name(original_name: str) -> str:
    """Return a UUID-based filename preserving the original extension."""
    suffix = Path(original_name).suffix or ".pdf"
    return f"{uuid.uuid4()}{suffix}"


def calculate_checksum(content: bytes) -> str:
    """Return the SHA-256 hex digest of file content."""
    return hashlib.sha256(content).hexdigest()


def count_pdf_pages(content: bytes) -> int:
    """Return the number of pages in a PDF byte string."""
    try:
        import fitz

        with fitz.open(stream=content, filetype="pdf") as doc:
            return doc.page_count
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Could not parse PDF to count pages.",
        ) from exc


async def write_file(content: bytes, path: Path) -> None:
    """Write bytes to disk without blocking the event loop."""
    path.parent.mkdir(parents=True, exist_ok=True)
    await asyncio.to_thread(path.write_bytes, content)


def document_path(stored_name: str, storage_root: Path) -> Path:
    """Return the absolute path for a stored document file."""
    return storage_root / "documents" / stored_name


def temp_document_path(stored_name: str, storage_root: Path) -> Path:
    """Return the absolute path for a temporary source PDF (used for page insertion)."""
    return storage_root / "temp" / stored_name


def source_path_from_relative(relative: str, storage_root: Path) -> Path:
    """
    Resolve a source_doc_stored_name (relative to STORAGE_ROOT) to an absolute path.
    Values are stored as e.g. 'documents/uuid.pdf' or 'temp/uuid.pdf'.
    """
    return storage_root / relative
