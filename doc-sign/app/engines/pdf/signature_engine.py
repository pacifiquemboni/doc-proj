"""
SignatureEngine — stamps signature images onto PDF pages.

Responsibilities:
  - Convert stored PDF coordinates (bottom-left origin) to fitz coordinates (top-left origin)
  - Load signature images from storage
  - Insert images onto PDF pages with correct position and scale
  - Preserve existing page content, annotations, and metadata

What it does NOT do:
  - Touch the database
  - Process images (normalisation lives in image_utils)
  - Handle signing business rules (those are in SignatureService)

Coordinate systems:
  PDF spec (ISO 32000): origin at bottom-left; y increases upward.
  PyMuPDF (fitz):       origin at top-left;    y increases downward.

  Conversion for a field (x, y, w, h) on a page of height H:
      fitz_rect = Rect(x, H - y - h, x + w, H - y)
"""

import logging
from pathlib import Path

import fitz

from app.core.exceptions import SignatureStampingException, StorageFailureException

logger = logging.getLogger(__name__)


class SignatureEngine:
    """Stateless engine that stamps signature images into PDF documents."""

    @staticmethod
    def pdf_rect_to_fitz(
        x: float,
        y: float,
        width: float,
        height: float,
        page_height: float,
    ) -> fitz.Rect:
        """
        Convert a field rectangle from PDF coordinate space to fitz coordinate space.

        PDF space  : (x, y) is the BOTTOM-LEFT corner of the field.
        fitz space : (x0, y0) is the TOP-LEFT corner, (x1, y1) is BOTTOM-RIGHT.

        Args:
            x, y         : Field position in PDF points (bottom-left origin).
            width, height: Field dimensions in PDF points.
            page_height  : Total page height in PDF points (fitz page.rect.height).
        """
        fitz_x0 = x
        fitz_y0 = page_height - y - height   # top of field in fitz space
        fitz_x1 = x + width
        fitz_y1 = page_height - y            # bottom of field in fitz space
        return fitz.Rect(fitz_x0, fitz_y0, fitz_x1, fitz_y1)

    @staticmethod
    def _load_image(image_path: str, storage_root: Path) -> bytes:
        """
        Load a signature image from storage.

        Args:
            image_path  : Path relative to storage_root (e.g. "signatures/drawn/uuid.png").
            storage_root: Absolute root of the storage directory.

        Raises:
            StorageFailureException: if the file does not exist or cannot be read.
        """
        abs_path = storage_root / image_path
        if not abs_path.exists():
            raise StorageFailureException(
                f"Signature image not found on disk: {abs_path}"
            )
        try:
            return abs_path.read_bytes()
        except OSError as exc:
            raise StorageFailureException(
                f"Could not read signature image {abs_path}: {exc}"
            ) from exc

    @staticmethod
    def stamp_page(
        page: fitz.Page,
        x: float,
        y: float,
        width: float,
        height: float,
        image_bytes: bytes,
    ) -> None:
        """
        Stamp a single signature image onto a fitz page at PDF coordinates.

        The image is scaled to fit the field rectangle while preserving aspect ratio.
        It is rendered on top of existing page content (overlay=True).

        Args:
            page        : The fitz page to stamp onto (mutated in place).
            x, y        : Field position in PDF points (bottom-left origin).
            width, height: Field dimensions in PDF points.
            image_bytes : Raw PNG bytes of the signature image.
        """
        page_h = page.rect.height
        rect = SignatureEngine.pdf_rect_to_fitz(x, y, width, height, page_h)

        try:
            page.insert_image(
                rect,
                stream=image_bytes,
                overlay=True,      # draw above existing content
                keep_proportion=True,
            )
        except Exception as exc:
            raise SignatureStampingException(
                f"Failed to stamp signature onto page {page.number + 1}: {exc}"
            ) from exc

        logger.debug(
            "stamp_page: page=%d  field=(%.1f, %.1f, %.1f, %.1f)  fitz_rect=%s",
            page.number + 1, x, y, width, height, rect,
        )

    @staticmethod
    def stamp_all(
        original_doc: fitz.Document,
        applied_signatures: list,   # list[DocumentSignature] — avoid model import cycle
        storage_root: Path,
    ) -> fitz.Document:
        """
        Produce a new signed fitz.Document with all applied signatures stamped in.

        The original document is never mutated.

        Args:
            original_doc      : The source PDF opened by PdfEngine.
            applied_signatures: All DocumentSignature records for this document,
                                ordered by page_number (from SignatureRepository).
            storage_root      : Absolute STORAGE_ROOT for resolving image paths.

        Returns:
            A new fitz.Document with signatures stamped. Caller must close it.
        """
        # Deep copy via bytes round-trip — original_doc is never mutated
        signed_doc = fitz.open(stream=original_doc.tobytes(), filetype="pdf")

        for ds in applied_signatures:
            sig_image = SignatureEngine._load_image(ds.signature.image_path, storage_root)
            page = signed_doc[ds.page_number - 1]   # fitz is 0-indexed
            SignatureEngine.stamp_page(
                page=page,
                x=ds.x,
                y=ds.y,
                width=ds.width,
                height=ds.height,
                image_bytes=sig_image,
            )
            logger.info(
                "Stamped signature: doc=%s  field=%s  sig=%s  page=%d",
                ds.document_id, ds.field_id, ds.signature_id, ds.page_number,
            )

        return signed_doc
