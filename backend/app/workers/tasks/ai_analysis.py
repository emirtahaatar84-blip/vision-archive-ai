"""
VisionArchive AI — AI Analysis Celery Task

Handles the async Gemini 1.5 Flash photo analysis pipeline:
  1. Load photo from storage
  2. Optimize image (resize + WEBP) for token efficiency
  3. Call Gemini API with structured prompt
  4. Persist results to database
  5. Update photo.ai_processed = True

All operations are scoped to user_id for multi-tenancy safety.
"""
import logging
import uuid
from pathlib import Path

import google.generativeai as genai
from celery import Task
from sqlalchemy import select, update

from app.core.config import get_settings
from app.core.database import AsyncSessionFactory
from app.db.models.photo import Photo
from app.services.image_optimizer import optimize_image_for_ai
from app.workers.celery_app import celery_app

logger = logging.getLogger(__name__)
settings = get_settings()

# Configure Gemini SDK (reads from GEMINI_API_KEY env var)
genai.configure(api_key=settings.gemini_api_key)

# Structured prompt — explicit JSON schema reduces hallucinations and token waste
ANALYSIS_PROMPT = """Analyze this photo and respond ONLY with a valid JSON object.
No markdown, no explanation — just JSON.

Schema:
{
  "tags": ["string"],        // 5-15 descriptive tags (objects, scene, mood, colors)
  "caption": "string",       // 1-2 sentence natural language caption
  "scene_type": "string",    // landscape | portrait | macro | street | architecture | abstract | other
  "dominant_colors": ["string"],  // top 3 color names
  "has_people": boolean,
  "quality_score": number    // 1-10, overall aesthetic quality
}"""


class BaseTask(Task):
    """Abstract base task with shared error handling."""
    abstract = True

    def on_failure(self, exc, task_id, args, kwargs, einfo):
        logger.error(
            "Task failed",
            extra={"task_id": task_id, "error": str(exc), "kwargs": kwargs},
        )


@celery_app.task(
    bind=True,
    base=BaseTask,
    name="app.workers.tasks.ai_analysis.analyze_photo",
    max_retries=3,
    default_retry_delay=60,
    time_limit=120,    # Kill task if Gemini takes > 2 minutes
    soft_time_limit=90,
)
def analyze_photo(
    self,
    *,
    photo_id: str,
    user_id: str,
) -> dict:
    """
    Analyze a single photo with Gemini AI.

    Args:
        photo_id: UUID of the Photo record
        user_id: UUID of the owning User — enforces tenant isolation

    Returns:
        dict with AI analysis results (also persisted to DB)
    """
    import asyncio

    # Run async DB operations in a new event loop (Celery is sync)
    return asyncio.run(_analyze_photo_async(
        photo_id=uuid.UUID(photo_id),
        user_id=uuid.UUID(user_id),
        task=self,
    ))


async def _analyze_photo_async(
    photo_id: uuid.UUID,
    user_id: uuid.UUID,
    task: Task,
) -> dict:
    async with AsyncSessionFactory() as session:
        # --- 1. Load photo (user_id filter = tenant isolation) ---
        result = await session.execute(
            select(Photo).where(
                Photo.id == photo_id,
                Photo.user_id == user_id,    # CRITICAL: tenant check
                Photo.deleted_at.is_(None),
            )
        )
        photo = result.scalar_one_or_none()
        if not photo:
            logger.warning(f"Photo {photo_id} not found for user {user_id} — skipping")
            return {"status": "skipped", "reason": "not_found"}

        # --- 2. Load & optimize image ---
        image_path = Path(settings.local_storage_path) / photo.storage_path
        if not image_path.exists():
            raise FileNotFoundError(f"Image file not found: {image_path}")

        image_bytes = image_path.read_bytes()
        optimized_bytes, opt_stats = optimize_image_for_ai(image_bytes)

        logger.info(
            "Image optimized for AI",
            extra={"photo_id": str(photo_id), **opt_stats},
        )

        # --- 3. Call Gemini API ---
        model = genai.GenerativeModel(settings.gemini_model)
        image_part = {"mime_type": "image/webp", "data": optimized_bytes}

        try:
            response = model.generate_content(
                contents=[image_part, ANALYSIS_PROMPT],
                generation_config=genai.GenerationConfig(
                    max_output_tokens=settings.gemini_max_tokens,
                    temperature=0.2,   # Low temp for consistent structured output
                ),
            )
        except Exception as exc:
            logger.warning(f"Gemini API error for photo {photo_id}: {exc}")
            raise task.retry(exc=exc)

        # --- 4. Parse response ---
        import json
        try:
            ai_data = json.loads(response.text.strip())
        except json.JSONDecodeError:
            logger.error(f"Failed to parse Gemini JSON for photo {photo_id}: {response.text[:200]}")
            ai_data = {"raw_response": response.text, "parse_error": True}

        tokens_used = getattr(response.usage_metadata, "total_token_count", None)

        # --- 5. Persist results ---
        await session.execute(
            update(Photo)
            .where(Photo.id == photo_id, Photo.user_id == user_id)
            .values(
                ai_processed=True,
                ai_tags=ai_data.get("tags", []),
                ai_caption=ai_data.get("caption"),
                ai_analysis=ai_data,
                ai_tokens_used=tokens_used,
                optimized_path=str(image_path),  # Record optimized version path
            )
        )
        await session.commit()

        logger.info(
            "Photo AI analysis complete",
            extra={
                "photo_id": str(photo_id),
                "user_id": str(user_id),
                "tokens_used": tokens_used,
                "tags_count": len(ai_data.get("tags", [])),
            },
        )

        return {
            "status": "success",
            "photo_id": str(photo_id),
            "tokens_used": tokens_used,
            "optimization_stats": opt_stats,
            "ai_result": ai_data,
        }
