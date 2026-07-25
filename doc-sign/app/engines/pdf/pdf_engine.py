"""
PdfEngine — owns all PDF file I/O and structural validation.

Responsibilities (this module only):
  - Open a PDF from bytes or a file path
  - Save an in-memory PDF document to bytes
  - Validate that a PDF is not encrypted or corrupt
  - Read basic metadata (page count, page dimensions)

What it does NOT do:
  - Touch the database
  - Write to disk (callers do that)
  - Perform page mutations (PageEngine handles those)
"""

import logging
from pathlib import Path
from typing import List, Tuple

import fitz  # PyMuPDF

from app.core.exceptions import CorruptedPDFException, EncryptedPDFException

logger = logging.getLogger(__name__)


class PdfEngine:
    """Stateless engine for PDF open/save/validation operations."""

    @staticmethod
    def open_from_bytes(data: bytes) -> fitz.Document:
        """
        Open a PDF from raw bytes and validate it is usable.

        Raises:
            EncryptedPDFException: if the document requires a password.
            CorruptedPDFException: if the document cannot be parsed.
        """
        try:
            doc = fitz.open(stream=data, filetype="pdf")
        except Exception as exc:
            raise CorruptedPDFException(
                f"PyMuPDF could not open the document: {exc}"
            ) from exc

        if doc.is_encrypted:
            doc.close()
            raise EncryptedPDFException(
                "Encrypted PDFs are not supported. Please remove the password first."
            )

        if doc.page_count == 0:
            doc.close()
            raise CorruptedPDFException("PDF contains zero pages.")

        return doc

    @staticmethod
    def open_from_path(path: Path) -> fitz.Document:
        """
        Open a PDF from a file path.

        Raises:
            StorageFailureException: if the file cannot be read.
            CorruptedPDFException: if the content is not a valid PDF.
            EncryptedPDFException: if the PDF is password-protected.
        """
        from app.core.exceptions import StorageFailureException

        if not path.exists():
            raise StorageFailureException(f"PDF file not found on disk: {path}")

        try:
            data = path.read_bytes()
        except OSError as exc:
            raise StorageFailureException(f"Could not read file {path}: {exc}") from exc

        return PdfEngine.open_from_bytes(data)

    @staticmethod
    def to_bytes(doc: fitz.Document) -> bytes:
        """Serialise an open PyMuPDF document to bytes (garbage-collected PDF)."""
        return doc.tobytes(garbage=4, deflate=True, clean=True)

    @staticmethod
    def get_page_dimensions(doc: fitz.Document) -> List[Tuple[float, float]]:
        """
        Return a list of (width, height) tuples for every page in the document.
        Dimensions are in PDF points (1 pt = 1/72 inch).
        """
        return [
            (page.rect.width, page.rect.height)
            for page in doc
        ]

    @staticmethod
    def get_page_rotation(doc: fitz.Document, page_index: int) -> int:
        """Return the current rotation angle (0, 90, 180, 270) of a page."""
        return doc[page_index].rotation
