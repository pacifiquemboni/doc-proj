"""
Image processing utilities for the Signature Engine.

Responsibilities:
  - Validate and sanitise uploaded images
  - Remove white backgrounds from uploaded signatures
  - Render typed signatures as transparent PNGs using Pillow
  - Normalise all signature images to RGBA PNG
  - Font discovery for typed signatures

All functions are synchronous — callers run them in asyncio.to_thread().
"""

import io
import logging
import uuid
from pathlib import Path
from typing import Optional

from PIL import Image, ImageDraw, ImageFont

from app.core.constants import (
    TYPED_SIG_CANVAS_H,
    TYPED_SIG_CANVAS_W,
    TYPED_SIG_FONT_SIZE,
    TYPED_SIG_PADDING,
    WHITE_REMOVAL_THRESHOLD,
)
from app.core.exceptions import FontNotFoundException, InvalidImageException

logger = logging.getLogger(__name__)

# Pillow decompression bomb guard (default 89 MP; lower for signature images)
Image.MAX_IMAGE_PIXELS = 20_000_000  # 20 megapixels


# ── Font discovery ────────────────────────────────────────────────────────────

# Map lowercase font identifiers → typical filenames (TTF/OTF).
# Place font files in   <project_root>/fonts/   to make them available.
_FONT_FILENAME_MAP: dict[str, list[str]] = {
    "pacifico":        ["Pacifico-Regular.ttf"],
    "dancing script":  ["DancingScript-Regular.ttf", "DancingScript.ttf"],
    "dancing_script":  ["DancingScript-Regular.ttf", "DancingScript.ttf"],
    "caveat":          ["Caveat-Regular.ttf"],
    "satisfy":         ["Satisfy-Regular.ttf"],
    "sacramento":      ["Sacramento-Regular.ttf"],
    "great vibes":     ["GreatVibes-Regular.ttf"],
    "great_vibes":     ["GreatVibes-Regular.ttf"],
    "allura":          ["Allura-Regular.ttf"],
    "pinyon script":   ["PinyonScript-Regular.ttf"],
    "pinyon_script":   ["PinyonScript-Regular.ttf"],
    "segoe script":    ["SEGOESL.TTF", "segoesc.ttf"],
    "comic sans":      ["comic.ttf", "comicbd.ttf"],
}

# Absolute candidate directories searched in order
_FONT_SEARCH_DIRS: list[Path] = [
    Path(__file__).resolve().parent.parent.parent / "fonts",  # <project>/fonts/
    Path("C:/Windows/Fonts"),                                  # Windows system fonts
    Path("/usr/share/fonts"),                                  # Linux system fonts
    Path("/System/Library/Fonts"),                             # macOS system fonts
]


def find_font(font_name: str) -> Optional[Path]:
    """
    Locate a TTF/OTF file for `font_name`.

    Returns the first matching path found across the search directories,
    or None if no match is found.
    """
    candidates = _FONT_FILENAME_MAP.get(font_name.lower(), [f"{font_name}.ttf", f"{font_name}.otf"])

    for dir_ in _FONT_SEARCH_DIRS:
        if not dir_.exists():
            continue
        for candidate in candidates:
            path = dir_ / candidate
            if path.is_file():
                logger.debug("Font found: %s → %s", font_name, path)
                return path
            # Case-insensitive search on filesystems that need it
            for found in dir_.glob("*.ttf"):
                if found.name.lower() == candidate.lower():
                    logger.debug("Font found (case-insensitive): %s → %s", font_name, found)
                    return found

    logger.warning("Font not found: %s  searched=%s", font_name, [str(d) for d in _FONT_SEARCH_DIRS])
    return None


def _load_font(font_name: str, size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    """Load the requested font, falling back to PIL's default if unavailable."""
    path = find_font(font_name)
    if path:
        try:
            return ImageFont.truetype(str(path), size=size)
        except Exception as exc:
            logger.warning("Failed to load font %s from %s: %s", font_name, path, exc)

    # Last resort: PIL's built-in bitmap font (no size control, small)
    logger.warning("Using PIL default font for '%s' — consider adding a TTF to fonts/", font_name)
    try:
        return ImageFont.load_default(size=size)
    except TypeError:
        return ImageFont.load_default()


# ── Image validation ──────────────────────────────────────────────────────────

def validate_image_bytes(data: bytes, max_bytes: int) -> None:
    """
    Validate raw image bytes before processing.

    Raises InvalidImageException on:
      - oversized payload
      - unrecognisable image format
      - decompression bomb threshold exceeded
    """
    if len(data) > max_bytes:
        raise InvalidImageException(
            f"Image size {len(data) // 1024} KB exceeds the {max_bytes // (1024 * 1024)} MB limit."
        )
    try:
        with Image.open(io.BytesIO(data)) as img:
            img.verify()  # detects corrupt headers
    except Exception as exc:
        raise InvalidImageException(f"Cannot parse image data: {exc}") from exc


# ── Background removal ────────────────────────────────────────────────────────

def remove_white_background(image: Image.Image, threshold: int = WHITE_REMOVAL_THRESHOLD) -> Image.Image:
    """
    Convert near-white pixels to transparent.

    Pixels with all three RGB channels >= `threshold` are made fully transparent.
    Pixels with at least one channel below threshold are preserved with full opacity.

    This approach handles scanned signatures on white paper but is intentionally
    conservative — it does not use flood-fill so thin pen strokes near white are kept.
    """
    rgba = image.convert("RGBA")
    data = list(rgba.getdata())  # noqa: PIL14 — getdata() deprecated in Pillow 14 (2027)
    new_pixels = [
        (r, g, b, 0) if (r >= threshold and g >= threshold and b >= threshold) else (r, g, b, a)
        for r, g, b, a in data
    ]
    rgba.putdata(new_pixels)
    logger.debug("remove_white_background: processed %d pixels", len(new_pixels))
    return rgba


# ── Typed signature rendering ─────────────────────────────────────────────────

def render_typed_signature(text: str, font_name: str) -> bytes:
    """
    Render `text` in `font_name` as a transparent RGBA PNG.

    Returns raw PNG bytes. Raises FontNotFoundException if no usable font is found
    AND PIL's default font also fails.

    The algorithm:
      1. Draw on an oversized canvas with a transparent background.
      2. Get the tight bounding box of the rendered text.
      3. Crop to the bounding box + padding.
      4. Return as PNG bytes.
    """
    font = _load_font(font_name, TYPED_SIG_FONT_SIZE)

    # Oversized canvas — text is never clipped
    canvas = Image.new("RGBA", (TYPED_SIG_CANVAS_W, TYPED_SIG_CANVAS_H), (0, 0, 0, 0))
    draw = ImageDraw.Draw(canvas)

    # Dark navy ink — visually similar to a real pen
    ink = (20, 20, 80, 255)
    origin = (TYPED_SIG_PADDING, TYPED_SIG_PADDING)
    draw.text(origin, text, fill=ink, font=font)

    # Crop to text bounding box
    bbox = canvas.getbbox()  # returns None if image is fully transparent
    if bbox is None:
        raise InvalidImageException(f"Typed signature for '{text}' rendered as empty image.")

    x0, y0, x1, y1 = bbox
    # Add padding around the tight crop
    x0 = max(0, x0 - TYPED_SIG_PADDING)
    y0 = max(0, y0 - TYPED_SIG_PADDING)
    x1 = min(canvas.width, x1 + TYPED_SIG_PADDING)
    y1 = min(canvas.height, y1 + TYPED_SIG_PADDING)
    canvas = canvas.crop((x0, y0, x1, y1))

    buffer = io.BytesIO()
    canvas.save(buffer, format="PNG")
    logger.debug(
        "render_typed_signature: text='%s'  font='%s'  size=%dx%d",
        text, font_name, canvas.width, canvas.height,
    )
    return buffer.getvalue()


# ── General normalisation ─────────────────────────────────────────────────────

def normalise_to_rgba_png(raw_bytes: bytes, remove_background: bool = False) -> tuple[bytes, int, int]:
    """
    Convert any supported image format to RGBA PNG.

    Args:
        raw_bytes:         Raw image file bytes.
        remove_background: If True, apply white background removal.

    Returns:
        (png_bytes, width, height)

    Raises:
        InvalidImageException on processing errors.
    """
    try:
        img = Image.open(io.BytesIO(raw_bytes))
        img.load()  # force full decode (catches truncated images)
    except Exception as exc:
        raise InvalidImageException(f"Cannot decode image: {exc}") from exc

    try:
        img = img.convert("RGBA")

        if remove_background:
            img = remove_white_background(img)

        buffer = io.BytesIO()
        img.save(buffer, format="PNG", optimize=True)
        png_bytes = buffer.getvalue()
        return png_bytes, img.width, img.height

    except InvalidImageException:
        raise
    except Exception as exc:
        raise InvalidImageException(f"Image normalisation failed: {exc}") from exc


def secure_filename(sub_dir: str) -> str:
    """
    Generate a cryptographically secure filename.

    Returns a relative path like 'signatures/drawn/<uuid>.png'
    that can be stored in the database and safely joined with STORAGE_ROOT.
    """
    return f"{sub_dir}/{uuid.uuid4()}.png"
