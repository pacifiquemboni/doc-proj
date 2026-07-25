"""
PageEngine — in-memory PDF page manipulation.

All methods receive an *open* fitz.Document and return a *new* fitz.Document
(never mutating the input). This keeps the original document reusable across
multiple operations in the same request cycle.

What it does NOT do:
  - Read from or write to disk
  - Touch the database
  - Generate thumbnails
"""

import logging
from typing import List

import fitz  # PyMuPDF

from app.core.exceptions import InvalidPageNumberException, InvalidRotationException
from app.core.constants import VALID_ROTATIONS

logger = logging.getLogger(__name__)


class PageEngine:
    """Stateless engine for in-memory page manipulations."""

    @staticmethod
    def _copy(source: fitz.Document) -> fitz.Document:
        """Return a deep copy of a PyMuPDF document via bytes round-trip."""
        return fitz.open(stream=source.tobytes(), filetype="pdf")

    @staticmethod
    def rotate_page(doc: fitz.Document, page_index: int, degrees: int) -> fitz.Document:
        """
        Apply an *additional* clockwise rotation to a page.

        The rotation is cumulative: rotating a page that is already at 90° by
        90° more produces 180°.  The result is normalised to [0, 90, 180, 270].

        Args:
            doc:        Open PyMuPDF document (not mutated).
            page_index: 0-based page index.
            degrees:    Additional clockwise rotation (must be in VALID_ROTATIONS).

        Returns:
            A new fitz.Document with the rotation applied.
        """
        if degrees not in VALID_ROTATIONS:
            raise InvalidRotationException(
                f"Rotation must be one of {sorted(VALID_ROTATIONS)}, got {degrees}"
            )
        if page_index < 0 or page_index >= doc.page_count:
            raise InvalidPageNumberException(
                f"Page index {page_index} is out of range for a {doc.page_count}-page document"
            )

        result = PageEngine._copy(doc)
        page = result[page_index]
        current = page.rotation
        new_rotation = (current + degrees) % 360
        page.set_rotation(new_rotation)
        logger.debug(
            "rotate_page: index=%d  %d° + %d° => %d°",
            page_index, current, degrees, new_rotation,
        )
        return result

    @staticmethod
    def delete_page(doc: fitz.Document, page_index: int) -> fitz.Document:
        """
        Remove the page at `page_index` from the document.

        Args:
            doc:        Open PyMuPDF document (not mutated).
            page_index: 0-based page index to remove.

        Returns:
            A new fitz.Document with the page removed.

        Raises:
            InvalidPageNumberException: if the index is out of range or deleting
                the page would leave an empty document.
        """
        if page_index < 0 or page_index >= doc.page_count:
            raise InvalidPageNumberException(
                f"Page index {page_index} is out of range for a {doc.page_count}-page document"
            )
        if doc.page_count == 1:
            raise InvalidPageNumberException(
                "Cannot delete the only remaining page in a document."
            )

        result = PageEngine._copy(doc)
        result.delete_page(page_index)
        logger.debug("delete_page: removed index %d", page_index)
        return result

    @staticmethod
    def reorder_pages(doc: fitz.Document, new_order: List[int]) -> fitz.Document:
        """
        Reorder pages according to `new_order`.

        Args:
            doc:       Open PyMuPDF document (not mutated).
            new_order: List of 0-based page indices in the desired output order.
                       Must contain every current page index exactly once.

        Returns:
            A new fitz.Document with pages in the requested order.

        Raises:
            InvalidPageNumberException: if new_order is not a valid permutation.
        """
        expected = set(range(doc.page_count))
        provided = set(new_order)
        if provided != expected:
            raise InvalidPageNumberException(
                f"new_order must be a permutation of {sorted(expected)}, got {sorted(provided)}"
            )

        result = PageEngine._copy(doc)
        result.select(new_order)
        logger.debug("reorder_pages: new_order=%s", new_order)
        return result

    @staticmethod
    def create_blank_page(width: float, height: float) -> fitz.Document:
        """
        Create a new single-page blank PDF document with the given dimensions.

        Args:
            width:  Page width in PDF points.
            height: Page height in PDF points.

        Returns:
            A new fitz.Document containing exactly one blank white page.
        """
        doc = fitz.open()
        doc.new_page(width=width, height=height)
        logger.debug("create_blank_page: %.2fpt × %.2fpt", width, height)
        return doc

    @staticmethod
    def build_from_original(
        original_doc: fitz.Document,
        original_indices: List[int],
        rotations: List[int],
    ) -> fitz.Document:
        """
        Reconstruct a PDF from a subset of pages of the original document,
        applying per-page rotations.  Used by the save operation.

        Args:
            original_doc:    The unmodified uploaded PDF.
            original_indices: 0-based indices into original_doc (in desired output order).
            rotations:       Rotation (in degrees) to apply to each selected page.
        """
        if len(original_indices) != len(rotations):
            raise ValueError("original_indices and rotations must have the same length")

        # Start with an ordered subset of the original
        result = PageEngine._copy(original_doc)
        result.select(original_indices)

        # Apply rotations to the reordered pages
        for new_idx, rotation in enumerate(rotations):
            if rotation not in VALID_ROTATIONS:
                raise InvalidRotationException(
                    f"Invalid rotation {rotation} for page at position {new_idx}"
                )
            if rotation != 0:
                result[new_idx].set_rotation(rotation)

        return result
