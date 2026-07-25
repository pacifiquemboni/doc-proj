"""Application-wide constants. Never hard-code these values elsewhere."""

from typing import FrozenSet

# ── PDF validation ────────────────────────────────────────────────────────────
PDF_MAGIC_BYTES: bytes = b"%PDF"
ALLOWED_MIME_TYPES: FrozenSet[str] = frozenset({"application/pdf"})
VALID_ROTATIONS: FrozenSet[int] = frozenset({0, 90, 180, 270})

# ── Thumbnail rendering ───────────────────────────────────────────────────────
THUMBNAIL_DPI: int = 96          # dots per inch for rendering
THUMBNAIL_MAX_WIDTH: int = 240   # pixels — portrait thumbnails cap at this width
THUMBNAIL_FORMAT: str = "png"

# ── Storage sub-directories (relative to STORAGE_ROOT) ───────────────────────
DOCUMENTS_DIR: str = "documents"
THUMBNAILS_DIR: str = "thumbnails"
SIGNATURES_DIR: str = "signatures"
SIGNED_DIR: str = "signed"
TEMP_DIR: str = "temp"

# ── Signature storage sub-directories ────────────────────────────────────────
SIG_DRAWN_DIR: str = "signatures/drawn"
SIG_UPLOADED_DIR: str = "signatures/uploaded"
SIG_TYPED_DIR: str = "signatures/typed"

# ── Image processing ──────────────────────────────────────────────────────────
MAX_SIGNATURE_IMAGE_BYTES: int = 10 * 1024 * 1024   # 10 MB
ALLOWED_IMAGE_MIME_TYPES: FrozenSet[str] = frozenset({"image/png", "image/jpeg", "image/jpg"})
WHITE_REMOVAL_THRESHOLD: int = 240   # RGB components >= this value → transparent
TYPED_SIG_CANVAS_W: int = 1200       # pixels
TYPED_SIG_CANVAS_H: int = 300        # pixels
TYPED_SIG_FONT_SIZE: int = 96        # points
TYPED_SIG_PADDING: int = 20          # pixels of padding around text bounding box

# ── Pagination defaults ───────────────────────────────────────────────────────
DEFAULT_PAGE_SIZE: int = 20
MAX_PAGE_SIZE: int = 100

# ── Blank page sizes (PDF points: 1 pt = 1/72 inch) ─────────────────────────
PAGE_SIZES: dict[str, tuple[float, float]] = {
    "A4":     (595.28, 841.89),   # 210 mm × 297 mm portrait
    "LETTER": (612.0,  792.0),    # 8.5 in × 11 in portrait
}
