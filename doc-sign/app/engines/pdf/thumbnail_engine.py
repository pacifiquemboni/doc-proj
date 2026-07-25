"""
ThumbnailEngine — renders PDF pages to PNG thumbnails.

Each thumbnail is stored at:
    storage/thumbnails/{doc_id_prefix}/{page_uuid}.png

where `doc_id_prefix` is the first 8 hex characters of the document UUID,
matching the layout specified in the project brief.

This engine is purely I/O — it does not touch the database.
"""

import asyncio
import logging
from pathlib import Path
from uuid import UUID

import fitz  # PyMuPDF

from app.core.constants import THUMBNAIL_DPI, THUMBNAIL_FORMAT, THUMBNAIL_MAX_WIDTH, THUMBNAILS_DIR
from app.core.exceptions import ThumbnailGenerationFailureException

logger = logging.getLogger(__name__)

# Scale factor: 1 pt = 1/72 inch, so at THUMBNAIL_DPI dpi, scale = dpi/72
_SCALE = THUMBNAIL_DPI / 72.0


class ThumbnailEngine:
    """Stateless engine that renders PDF page thumbnails."""

    @staticmethod
    def thumbnail_dir(storage_root: Path, document_id: UUID) -> Path:
        """Return (and ensure) the thumbnail directory for a document."""
        prefix = str(document_id).replace("-", "")[:8]
        path = storage_root / THUMBNAILS_DIR / prefix
        path.mkdir(parents=True, exist_ok=True)
        return path

    @staticmethod
    def thumbnail_path(storage_root: Path, document_id: UUID, page_uuid: UUID) -> Path:
        """Return the expected filesystem path for a single page thumbnail."""
        dir_ = ThumbnailEngine.thumbnail_dir(storage_root, document_id)
        return dir_ / f"{page_uuid}.{THUMBNAIL_FORMAT}"

    @staticmethod
    def _render_page(page: fitz.Page) -> bytes:
        """
        Render a single page to PNG bytes.

        Scales to THUMBNAIL_DPI. If the rendered width exceeds THUMBNAIL_MAX_WIDTH
        (e.g. landscape pages), the scale factor is reduced proportionally.
        """
        matrix = fitz.Matrix(_SCALE, _SCALE)
        # Check if we'd exceed the max width and downscale if needed
        rect = page.rect
        projected_width = rect.width * _SCALE
        if projected_width > THUMBNAIL_MAX_WIDTH:
            factor = THUMBNAIL_MAX_WIDTH / rect.width
            matrix = fitz.Matrix(factor, factor)

        pixmap = page.get_pixmap(matrix=matrix, alpha=False)
        return pixmap.tobytes(output=THUMBNAIL_FORMAT)

    @staticmethod
    def generate_sync(
        doc: fitz.Document,
        page_index: int,
        storage_root: Path,
        document_id: UUID,
        page_uuid: UUID,
    ) -> Path:
        """
        Render a single page and write the PNG to disk synchronously.

        Returns the path where the thumbnail was written.
        Raises ThumbnailGenerationFailureException on any error.
        """
        try:
            page = doc[page_index]
            png_bytes = ThumbnailEngine._render_page(page)
            out_path = ThumbnailEngine.thumbnail_path(storage_root, document_id, page_uuid)
            out_path.write_bytes(png_bytes)
            logger.debug("Thumbnail written: %s", out_path)
            return out_path
        except Exception as exc:
            raise ThumbnailGenerationFailureException(
                f"Failed to generate thumbnail for page index {page_index}: {exc}"
            ) from exc

    @staticmethod
    async def generate(
        doc: fitz.Document,
        page_index: int,
        storage_root: Path,
        document_id: UUID,
        page_uuid: UUID,
    ) -> Path:
        """Async wrapper — runs the sync renderer in a thread pool."""
        return await asyncio.to_thread(
            ThumbnailEngine.generate_sync,
            doc,
            page_index,
            storage_root,
            document_id,
            page_uuid,
        )

    @staticmethod
    def delete_thumbnail(path: Path) -> None:
        """Remove a thumbnail file if it exists. Silent on missing files."""
        try:
            if path.exists():
                path.unlink()
                logger.debug("Thumbnail deleted: %s", path)
        except OSError as exc:
            logger.warning("Could not delete thumbnail %s: %s", path, exc)
