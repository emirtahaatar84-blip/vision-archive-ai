"""
VisionArchive AI — Image Optimizer (Token Efficiency Layer)

Reduces Gemini API token consumption by locally preprocessing images
before sending them to the AI. Strategy:
  1. Resize: Cap longest dimension at IMAGE_MAX_DIMENSION (default 1024px)
  2. Convert: Output as WEBP (avg 30% smaller than JPEG at same quality)
  3. Strip EXIF: Remove camera metadata from AI payload (not needed for vision)

Expected savings: 40-75% fewer tokens vs sending raw high-res JPEGs.
"""
import io
import logging
from pathlib import Path

from PIL import Image, ImageOps

from app.core.config import get_settings

logger = logging.getLogger(__name__)
settings = get_settings()


def optimize_image_for_ai(
    image_bytes: bytes,
    *,
    max_dimension: int | None = None,
    quality: int | None = None,
    output_format: str | None = None,
) -> tuple[bytes, dict]:
    """
    Optimize an image for Gemini AI inference.

    Returns:
        - optimized_bytes: compressed image bytes ready for API call
        - stats: dict with original/optimized sizes for monitoring

    Args:
        image_bytes: Raw image data (any PIL-supported format)
        max_dimension: Override settings.IMAGE_MAX_DIMENSION
        quality: Override settings.IMAGE_QUALITY
        output_format: Override settings.IMAGE_FORMAT (e.g., "WEBP", "JPEG")
    """
    max_dim = max_dimension or settings.image_max_dimension
    qual = quality or settings.image_quality
    fmt = (output_format or settings.image_format).upper()

    original_size = len(image_bytes)

    with Image.open(io.BytesIO(image_bytes)) as img:
        # Normalize orientation from EXIF before any operations
        img = ImageOps.exif_transpose(img)

        # Convert to RGB — WEBP/JPEG don't support RGBA or palette modes
        if img.mode not in ("RGB", "L"):
            img = img.convert("RGB")

        # Resize: preserve aspect ratio, only downscale (never upscale)
        original_w, original_h = img.size
        if max(original_w, original_h) > max_dim:
            img.thumbnail((max_dim, max_dim), Image.LANCZOS)

        resized_w, resized_h = img.size

        # Encode to target format
        output_buffer = io.BytesIO()
        save_kwargs: dict = {"format": fmt, "quality": qual}
        if fmt == "WEBP":
            save_kwargs["method"] = 6      # Slowest compression, best ratio (OK for offline pre-processing)
            save_kwargs["lossless"] = False
        img.save(output_buffer, **save_kwargs)

        optimized_bytes = output_buffer.getvalue()
        optimized_size = len(optimized_bytes)

        stats = {
            "original_size_bytes": original_size,
            "optimized_size_bytes": optimized_size,
            "compression_ratio": round(1 - (optimized_size / original_size), 3) if original_size > 0 else 0,
            "original_dimensions": f"{original_w}x{original_h}",
            "optimized_dimensions": f"{resized_w}x{resized_h}",
            "output_format": fmt,
        }

        logger.debug(
            "Image optimized",
            extra={
                "original_kb": round(original_size / 1024, 1),
                "optimized_kb": round(optimized_size / 1024, 1),
                "ratio": stats["compression_ratio"],
            },
        )

        return optimized_bytes, stats


def optimize_image_file(
    source_path: Path,
    output_path: Path,
    **kwargs,
) -> dict:
    """
    Convenience wrapper: reads from disk, writes optimized file, returns stats.
    Used by the Celery worker before queuing AI analysis jobs.
    """
    image_bytes = source_path.read_bytes()
    optimized_bytes, stats = optimize_image_for_ai(image_bytes, **kwargs)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_bytes(optimized_bytes)
    stats["output_path"] = str(output_path)
    return stats
